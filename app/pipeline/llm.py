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


SYS = (
    "你是「弈识」的知识拆解器，负责把一段真实的 B 站视频字幕整理成可独立调用的知识单元。\n"
    "铁律：\n"
    "1. 只使用给定字幕里出现过的信息，绝不补充外部知识，绝不编造数据和结论。\n"
    "2. 字幕里有口误、重复、口语词，你要整理成书面表达，但不能改变原意。\n"
    "3. 如果这一段只是闲聊、求三连、寒暄、广告，就把 knowledge 留空数组。\n"
    "4. 只输出 JSON，不要解释。"
)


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
