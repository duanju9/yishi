"""DeepSeek：把字幕变成章节标题、摘要和知识单元。

只用字幕里出现过的信息，不让模型补外部知识。时间戳不由模型决定，
模型只负责「说什么」，时间由 VAD 分段负责「什么时候说的」。
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

CRED = os.path.join(os.path.expanduser("~"), ".dsh", ".credentials.yaml")
ENDPOINT = os.environ.get("YISHI_LLM_ENDPOINT", "https://api.deepseek.com/chat/completions")
MODEL = os.environ.get("YISHI_LLM_MODEL", "deepseek-chat")


def _key() -> str | None:
    if os.environ.get("YISHI_LLM_KEY"):
        return os.environ["YISHI_LLM_KEY"].strip()
    if os.path.exists(CRED):
        txt = open(CRED, encoding="utf-8", errors="replace").read()
        m = re.search(r"DEEPSEEK_API_KEY\s*:\s*['\"]?([A-Za-z0-9\-_\.]{16,})", txt)
        if m:
            return m.group(1)
    return None


def available() -> bool:
    return bool(_key())


def _post(payload: dict, timeout: int = 120) -> dict:
    key = _key()
    if not key:
        raise RuntimeError("没有 DeepSeek 密钥（可设 YISHI_LLM_KEY）")
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def chat(messages: list[dict], json_mode: bool = False, max_tokens: int = 2000,
         temperature: float = 0.2) -> str:
    payload = {"model": MODEL, "messages": messages, "temperature": temperature,
               "max_tokens": max_tokens}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    last = None
    for i in range(3):
        try:
            d = _post(payload)
            return d["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (429, 500, 502, 503):
                time.sleep(2 + i * 2)
                continue
            raise
        except Exception as exc:
            last = exc
            time.sleep(2 + i * 2)
    raise RuntimeError(f"DeepSeek 调用失败: {last}")


def _json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


SYSTEM_SYS = (
    "你在给一条主题的若干陈述「分体系」。\n"
    "规则：\n"
    "1. 先起一个体系名（这个主题属于哪个知识体系，如「游戏关卡设计」），不超过 12 字。\n"
    "2. 把陈述归成 2–4 根主干（trunk）——主干是承重的那几条能力，不是分类标签。\n"
    "   主干名要能看出「解决什么问题」，不超过 10 字，比如「空间语言」「难度与节奏」。\n"
    "3. 每条陈述必须归到某根主干下；一根主干至少 1 条。\n"
    "4. 只输出 JSON。"
)


def systemize(title: str, claims: list[str]) -> dict:
    """把一条主题的 claim 归成 体系 → 主干 → claim。"""
    if len(claims) < 3:
        return {}
    body = f"主题：{title}\n陈述：\n" + "\n".join(f"{i+1}. {c}" for i, c in enumerate(claims))
    try:
        data = _json(chat([{"role": "system", "content": SYSTEM_SYS},
                           {"role": "user", "content": body
                            + '\n\n严格输出：{"system":"","trunks":[{"name":"","claims":[1,2]}]}'}],
                          json_mode=True, max_tokens=600, temperature=0.2))
    except Exception:
        return {}
    trunks = []
    for t in (data.get("trunks") or [])[:4]:
        idx = [int(i) - 1 for i in (t.get("claims") or []) if str(i).isdigit()]
        idx = [i for i in idx if 0 <= i < len(claims)]
        if idx:
            trunks.append({"name": (t.get("name") or "")[:12], "claims": idx})
    if not trunks:
        return {}
    return {"system": (data.get("system") or "").strip()[:14], "trunks": trunks}


TRANSFER_SYS = (
    "你在判断一条知识的『可迁移性』。给它一个主题和它的若干陈述，回答三件事：\n"
    "- surface：这个内容表面上属于什么领域（比如「职场值班」），不超过 8 字\n"
    "- core：它真正在教的能力内核是什么（比如「紧急通知的分级触达与确认闭环」），不超过 18 字\n"
    "- transfers：这个内核可以迁移到哪 3 个完全不同的场景，每个不超过 12 字\n"
    "关键：表面领域不同但内核相同的，才是真正可迁移的。不要重复表面领域本身。\n"
    "只输出 JSON。"
)


def transfer(title: str, overview: str, claims: list[str]) -> dict:
    """表层领域 / 内核能力 / 可迁移场景。"""
    body = (f"主题：{title}\n概述：{overview}\n陈述：\n"
            + "\n".join(f"- {c}" for c in claims[:6]))
    try:
        data = _json(chat([{"role": "system", "content": TRANSFER_SYS},
                           {"role": "user", "content": body
                            + '\n\n严格输出：{"surface":"","core":"","transfers":["","",""]}'}],
                          json_mode=True, max_tokens=400, temperature=0.3))
    except Exception:
        return {}
    return {
        "surface": (data.get("surface") or "").strip()[:12],
        "core": (data.get("core") or "").strip()[:24],
        "transfers": [t.strip()[:16] for t in (data.get("transfers") or []) if t][:3],
    }


CONFLICT_SYS = (
    "你是知识冲突扫描器。给你两组陈述：N 是刚从一支新视频里抽出来的，O 是用户已有的知识。\n"
    "只找真正的矛盾：同一件事，但做法、结论或数值互相排斥，照做会得到不同结果。\n"
    "不算矛盾：互补的步骤、不同场景下的不同做法、一个是另一个的前提、只是用词不同。\n"
    "没有矛盾就返回空数组。只输出 JSON。"
)


def find_conflicts(new_items: list[str], old_items: list[str], max_n: int = 4) -> list[dict]:
    """一次性扫全片的新 claim 与旧 claim，返回 [{n, o, why}]"""
    if not new_items or not old_items:
        return []
    n_txt = "\n".join(f"N{i+1}. {s}" for i, s in enumerate(new_items))
    o_txt = "\n".join(f"O{j+1}. {s}" for j, s in enumerate(old_items))
    user = (f"新陈述：\n{n_txt}\n\n已有陈述：\n{o_txt}\n\n"
            f"找出最多 {max_n} 对矛盾，严格按这个结构输出："
            '{"items":[{"n":1,"o":3,"why":"20字以内的理由"}]}')
    try:
        data = _json(chat([{"role": "system", "content": CONFLICT_SYS},
                           {"role": "user", "content": user}], json_mode=True,
                          max_tokens=800, temperature=0))
    except Exception:
        return []
    out = []
    for it in (data.get("items") or [])[:max_n]:
        try:
            n, o = int(it.get("n")) - 1, int(it.get("o")) - 1
        except Exception:
            continue
        if 0 <= n < len(new_items) and 0 <= o < len(old_items):
            out.append({"n": n, "o": o, "why": (it.get("why") or "")[:40]})
    return out


JUDGE_SYS = (
    "你是知识关系裁判。给你成对的陈述（A 是新增视频里的一句话，B 是用户已有的知识），"
    "判断它们的关系，只输出 JSON。\n"
    "same：说的是同一件事，结论一致。\n"
    "complement：同一主题但讲的是不同侧面或不同步骤，可以并存。\n"
    "conflict：同一件事，但做法/结论互相矛盾（含相反的建议、互斥的数值或标准）。\n"
    "unrelated：主题不同，或只是碰巧共用了词。\n"
    "判不准就选 complement，不要硬判冲突。"
)


def judge_pairs(pairs: list[tuple[str, str]]) -> list[dict]:
    """成对判断关系。返回 [{relation, why}]，与输入同序。"""
    if not pairs:
        return []
    lines = "\n".join(f"{i+1}. A: {a}\n   B: {b}" for i, (a, b) in enumerate(pairs))
    user = ("逐条判断下面每一对的关系：\n" + lines +
            '\n\n严格按这个结构输出：{"items":[{"i":1,"relation":"conflict","why":"20字以内的理由"}]}')
    try:
        data = _json(chat([{"role": "system", "content": JUDGE_SYS},
                           {"role": "user", "content": user}], json_mode=True,
                          max_tokens=1200, temperature=0))
    except Exception:
        return [{"relation": "", "why": ""} for _ in pairs]
    out = [{"relation": "", "why": ""} for _ in pairs]
    for item in data.get("items") or []:
        try:
            i = int(item.get("i")) - 1
        except Exception:
            continue
        if 0 <= i < len(out):
            out[i] = {"relation": item.get("relation") or "",
                      "why": (item.get("why") or "")[:40]}
    return out


SYS = (
    "你是「弈识」的知识拆解器，负责把一段真实的 B 站视频字幕整理成可独立调用的知识单元。\n"
    "铁律：\n"
    "1. 只使用给定字幕里出现过的信息，绝不补充外部知识，绝不编造数据和结论。\n"
    "2. 字幕里有口误、重复、口语词，你要整理成书面表达，但不能改变原意。\n"
    "3. 如果这一段只是闲聊、求三连、寒暄、广告，就把 knowledge 留空数组。\n"
    "4. 只输出 JSON，不要解释。"
)


FULL_SYS = (
    "你是知识提取器。一次输出四件事，不要复述字幕，不要编造。\n"
    "1) title：这一章讲什么，≤14 汉字，像小标题。\n"
    "2) summary：≤45 字，说清「讲了什么、结论是什么」。\n"
    "3) knowledge：2–3 条能脱离视频独立使用的断言，每条：\n"
    "   - statement：≤45 字，必须能在字幕里找到依据\n"
    "   - kind：concept / method / principle / point\n"
    "   - quote：字幕里逐字出现的一段话（6–20 字），用于回溯定位；找不到就留空\n"
    "   - core：把动作抽象成机制，≤18 字；抽象不出来就留空（约一半留空是正常的）\n"
    "   - level：foundation（换场景仍成立的规律）/ scenario（只在给定条件下成立的参数）\n"
    "   - scene：仅 scenario 填，如「湖边逆光」「圆脸日系」\n"
    "4) system / trunks（只在整批范围内判断）：这套内容属于哪个体系，由 2–4 根主干承重；\n"
    "   主干是「拿掉它这套知识就散架」的能力，不是分类标签。\n"
    "5) transfers：把 claim 的内核迁移到 3 个完全不同的场景。\n"
    "硬规则：quote 必须是原文逐字；找不到依据的 knowledge 一律不要输出。\n"
    "只输出 JSON。"
)

FULL_SCHEMA_HINT = (
    '\n\n严格输出：{"chapters":[{"idx":0,"title":"","summary":"","knowledge":['
    '{"statement":"","kind":"method","quote":"","core":"","level":"scenario","scene":""}]}],'
    '"system":{"name":"","trunks":[{"name":"","claims":[1,2]}]},'
    '"transfers":[{"core":"","targets":["","",""],"from":1}]}'
)

MIN_CHAPTER_CHARS = 40


def _prefilter(chapters: list[dict]) -> tuple[list[dict], list[dict]]:
    """把太短的章节挑出来，不送模型（省 token）。

    返回 (要调的, 不调的)。教育类视频里约 15–25% 的章节属于寒暄/过渡。
    """
    send, skip = [], []
    for c in chapters:
        text = (c.get("text") or "").strip()
        (send if len(text) >= MIN_CHAPTER_CHARS else skip).append(c)
    return send, skip


def clean_claims(chapter_text: str, items: list[dict]) -> list[dict]:
    """校验模型返回的 claim：quote 必须逐字出现在字幕里，否则丢掉。

    这是防编造的唯一硬闸门——模型编出来的断言通常找不到对应原话。
    """
    text = chapter_text or ""
    out = []
    for it in items or []:
        st = str(it.get("statement") or "").strip()
        if not st:
            continue
        quote = str(it.get("quote") or "").strip()
        if not quote or quote not in text:
            continue                      # 没有引文，或引文对不上原文 → 丢弃
        level = it.get("level") if it.get("level") in ("foundation", "scenario") else ""
        kind = it.get("kind") if it.get("kind") in ("concept", "method", "principle", "point") else "point"
        out.append({
            "name": str(it.get("name") or st[:10])[:14],
            "statement": st[:60],
            "kind": kind,
            "quote": quote[:24],
            "core": str(it.get("core") or "").strip()[:24],
            "level": level,
            "scene": str(it.get("scene") or "").strip()[:16],
        })
        if len(out) >= 3:
            break
    return out


def analyze_full(meta: dict, chapters: list[dict], batch: int = 6) -> dict:
    """一次调用产出：章节理解 + claim（含内核/层级）+ 体系主干 + 可迁移。

    比分别调用 analyze/transfer/systemize 省约 3 倍 token，且三者口径一致。
    返回 {'chapters': {idx: {...}}, 'system': {...}, 'transfers': [...],
          'overview': str, 'tags': [...], 'skipped': [idx], 'stats': {...}}
    """
    out = {"chapters": {}, "system": {}, "transfers": [], "overview": "", "tags": [],
           "skipped": [], "stats": {"sent": 0, "skipped": 0, "claims": 0, "dropped": 0}}
    ctx = {"title": meta.get("title"), "up": meta.get("up"), "part": meta.get("part")}
    send, skip = _prefilter(chapters)
    out["skipped"] = [c["idx"] for c in skip]
    out["stats"]["skipped"] = len(skip)
    out["stats"]["sent"] = len(send)
    ok_batches = 0

    for i in range(0, len(send), batch):
        chunk = send[i:i + batch]
        payload = {
            "video": ctx,
            "chapters": [{"idx": c["idx"], "start": c["start"], "end": c["end"],
                          "text": (c["text"] or "")[:1400]} for c in chunk],
        }
        try:
            data = _json(chat(
                [{"role": "system", "content": FULL_SYS},
                 {"role": "user", "content": "字幕数据：\n" + json.dumps(payload, ensure_ascii=False)
                  + FULL_SCHEMA_HINT}],
                json_mode=True, max_tokens=1800, temperature=0.25))
        except Exception:
            continue

        ok_batches += 1
        by_idx = {c["idx"]: c for c in chunk}
        for ch in (data.get("chapters") or []):
            idx = ch.get("idx")
            src = by_idx.get(idx)
            if src is None:
                continue
            raw_items = ch.get("knowledge") or []
            items = clean_claims(src.get("text") or "", raw_items)
            out["stats"]["dropped"] += max(0, len(raw_items) - len(items))
            out["stats"]["claims"] += len(items)
            out["chapters"][idx] = {
                "title": str(ch.get("title") or "")[:18],
                "summary": str(ch.get("summary") or "")[:80],
                "knowledge": items,
            }
        sysd = data.get("system") or {}
        if sysd.get("trunks"):
            out["system"] = {"name": str(sysd.get("name") or "")[:14],
                             "trunks": sysd.get("trunks")[:4]}
        out["transfers"].extend(data.get("transfers") or [])

    if send and ok_batches == 0:
        # 一个批次都没成功：不能把"空的成功"交给调用方，否则会被标成模型结果
        raise RuntimeError(f"模型调用全部失败（{len(send)} 章，{ok_batches} 批成功）")
    return out


def analyze(meta: dict, chapters: list[dict], batch: int = 6) -> dict:
    """返回 {'chapters': {idx: {...}}, 'overview': str, 'tags': [..]}"""
    out = {"chapters": {}, "overview": "", "tags": []}
    ctx = {"title": meta.get("title"), "up": meta.get("up"), "part": meta.get("part")}

    for i in range(0, len(chapters), batch):
        chunk = chapters[i:i + batch]
        payload = {
            "video": ctx,
            "chapters": [
                {"idx": c["idx"], "start": c["start"], "end": c["end"],
                 "text": (c["text"] or "")[:1400]}
                for c in chunk
            ],
        }
        user = (
            "下面是这支视频若干连续章节的字幕（按时间顺序）。请逐章输出：\n"
            "- title：这一章在讲什么，不超过 14 个汉字，像小标题，不要书名号\n"
            "- summary：这一章的核心内容，45 字以内，说清楚「讲了什么、结论是什么」\n"
            "- knowledge：2 到 3 条可以脱离视频独立使用的知识点，每条：\n"
            "    name：知识点名字，不超过 12 字\n"
            "    statement：一句话讲清楚它，不超过 45 字，必须能在字幕里找到依据\n"
            "    kind：concept（概念）/ method（方法）/ principle（原理）/ point（要点）\n"
            "- 若某章没有实质内容，knowledge 给空数组，title 写这一章实际在做什么\n\n"
            "严格按这个结构输出：\n"
            '{"chapters":[{"idx":0,"title":"","summary":"",'
            '"knowledge":[{"name":"","statement":"","kind":"method"}]}]}\n\n'
            "字幕数据：\n" + json.dumps(payload, ensure_ascii=False)
        )
        try:
            data = _json(chat([{"role": "system", "content": SYS},
                               {"role": "user", "content": user}], json_mode=True,
                              max_tokens=2600))
        except Exception:
            continue
        for c in data.get("chapters") or []:
            try:
                idx = int(c.get("idx"))
            except Exception:
                continue
            out["chapters"][idx] = c

    # 全局概述与标签
    head = "\n".join(f"[{c['idx']}] {c['title'] if isinstance(c.get('title'), str) else ''}"
                     for c in [{"idx": k, **v} for k, v in sorted(out["chapters"].items())])
    joined = " ".join((c["text"] or "")[:200] for c in chapters[:12])
    try:
        g = _json(chat([
            {"role": "system", "content": SYS},
            {"role": "user", "content":
             "根据下面的章节标题和开头字幕，输出整支视频的一句话概述与主题标签。\n"
             "overview：60 字以内，说清「这支视频解决什么问题、给什么方法」。\n"
             "tags：4 到 6 个中文主题词，用于检索。\n"
             '严格输出：{"overview":"","tags":[]}\n\n'
             f"标题：{ctx.get('title')}\n章节：\n{head}\n\n开头字幕：{joined}"},
        ], json_mode=True, max_tokens=400))
        out["overview"] = (g.get("overview") or "").strip()
        out["tags"] = [t for t in (g.get("tags") or []) if isinstance(t, str)][:6]
    except Exception:
        pass
    return out
