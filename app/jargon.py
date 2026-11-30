"""多领域黑话词典：只读加载、校验、按视频命中、全量词表。

数据在 `data/jargon.json`（version 2，按 domain 分组，D11）；本模块**纯标准库**，
不写库、不调模型。设计依据见 `docs/decisions/KNOWLEDGE-SYSTEM-ADR.md` D9/D10/D11。

对外只有五个查询函数（外加给 `server.py` 用的 `api()`）：

    load(path=None)                读 JSON 并校验 version/字段，不合格抛 ValueError
    for_video(rid, claims=None)    这条视频用到的黑话（≤5 条，次数降序）
    glossary(domain=None)          词条 + 关联视频 rid + known 标记
    domains()                      领域列表（每域词数 / 已命中词数）
    stats()                        总数与按域分布

匹配口径是**字面命中**（term + aliases 子串），不做分词、不做同义词扩展：
这样每条结果都能在 claim 原文里用 grep 复现（D9：可判定的才收）。
"""

from __future__ import annotations

import json
import os

import store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "jargon.json")
VERSION = 2
FIELDS = ("term", "category", "element", "plain", "check")
MAX_VIDEO_TERMS = 5


# ---------------------------------------------------------------- 加载与校验
def _path(path: str | None = None) -> str:
    return path or PATH


def validate(data) -> dict:
    """校验 version 与每条词的必填字段；不合格抛 ValueError（缺字段即失败）。"""
    if not isinstance(data, dict):
        raise ValueError("jargon.json 顶层必须是对象")
    if data.get("version") != VERSION:
        raise ValueError(f"jargon.json 版本必须是 {VERSION}，实际是 {data.get('version')!r}")
    domains = data.get("domains")
    if not isinstance(domains, dict) or not domains:
        raise ValueError("jargon.json 缺 domains（对象，按领域分组）")
    for code, dom in domains.items():
        if not isinstance(code, str) or not code.strip():
            raise ValueError("domains 里有空领域名")
        if not isinstance(dom, dict):
            raise ValueError(f"领域 {code} 必须是对象")
        if not isinstance(dom.get("name"), str) or not dom["name"].strip():
            raise ValueError(f"领域 {code} 缺 name")
        terms = dom.get("terms")
        if not isinstance(terms, list) or not terms:
            raise ValueError(f"领域 {code} 缺 terms（非空数组）")
        for i, term in enumerate(terms):
            if not isinstance(term, dict):
                raise ValueError(f"领域 {code} 第 {i} 条不是对象")
            for field in FIELDS:
                value = term.get(field)
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"领域 {code} 第 {i} 条（{term.get('term')!r}）缺字段 {field}")
            aliases = term.get("aliases", [])
            if aliases is None:
                term["aliases"] = []
            elif not isinstance(aliases, list) or not all(
                    isinstance(a, str) and a.strip() for a in aliases):
                raise ValueError(f"领域 {code} 第 {i} 条（{term['term']}）的 aliases 必须是字符串数组")
    return data


def load(path: str | None = None) -> dict:
    """读词典并校验；JSON 坏了或字段缺了都抛 ValueError。"""
    with open(_path(path), encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"jargon.json 不是合法 JSON：{exc}") from exc
    return validate(data)


# ---------------------------------------------------------------- 命中
def _needles(term: dict) -> list[str]:
    """一条词参与匹配的所有字面量：term 本身 + aliases。"""
    return [term["term"], *(term.get("aliases") or [])]


def _count(text: str, needles: list[str]) -> int:
    return sum(text.count(n) for n in needles if n)


def _texts(rid: str, claims=None) -> list[str]:
    """取 claim 原文：claims 传了就用传的（字符串或 store 行），否则查库。"""
    if claims is None:
        return [k.get("statement") or "" for k in store.knowledge_of(rid)]
    out = []
    for item in claims:
        out.append(item if isinstance(item, str) else (item.get("statement") or ""))
    return out


def _all_texts() -> list[tuple[str, str]]:
    """全库 claim：(resource_id, 原文)，一次取全，避免逐词查库。"""
    return [(row.get("resource_id") or "", row.get("statement") or "")
            for row in store.knowledge_all()]


def _texts_by_rid() -> dict[str, list[str]]:
    """按资源分组的 claim 原文。"""
    out: dict[str, list[str]] = {}
    for rid, text in _all_texts():
        out.setdefault(rid, []).append(text)
    return out


def _video_domain(texts: list[str], data: dict) -> str | None:
    """这条视频属于哪个领域：按该域词表的总命中次数取最高，平手取靠前的领域。

    跨域同名（「节奏」）靠这一步分流：游戏视频只算 game 的「节奏」，
    不会被剪辑域的同一个词误认领（D11）。
    """
    best_code, best_total = None, 0
    for code, dom in data["domains"].items():
        total = 0
        for term in dom["terms"]:
            total += sum(_count(text, _needles(term)) for text in texts)
        if total > best_total:
            best_code, best_total = code, total
    return best_code


def _rid_domains(data: dict, texts: dict[str, list[str]] | None = None) -> dict[str, str]:
    """resource_id → 所属领域（只保留有命中的资源）。"""
    texts = texts if texts is not None else _texts_by_rid()
    out = {}
    for rid, lines in texts.items():
        code = _video_domain(lines, data)
        if code:
            out[rid] = code
    return out


def _entry(code: str, dom: dict, term: dict) -> dict:
    return {"domain": code, "domain_name": dom.get("name") or code,
            "term": term["term"], "category": term["category"],
            "element": term["element"], "plain": term["plain"],
            "check": term["check"], "aliases": list(term.get("aliases") or [])}


def for_video(rid: str, claims=None) -> list[dict]:
    """这条视频用到的黑话：命中次数降序，最多 5 条；没有命中返回 []。

    claims 可传已经取好的 claim 列表（省一次查库，测试也用这个入口）。
    跨领域同名词（「节奏」）只取命中最多的那个领域，避免串味（D11）；
    词表本身仍按领域各存一份，不全局去重。
    """
    data = load()
    texts = _texts(rid, claims)
    best_hits: list[dict] = []
    best_total = 0
    for code, dom in data["domains"].items():
        hits = []
        for order, term in enumerate(dom["terms"]):
            n = sum(_count(text, _needles(term)) for text in texts)
            if n:
                entry = _entry(code, dom, term)
                entry["count"] = n
                entry["_order"] = order
                hits.append(entry)
        total = sum(h["count"] for h in hits)
        if total > best_total:      # 平手时保留靠前的领域（photo → video → …）
            best_hits, best_total = hits, total
    best_hits.sort(key=lambda h: (-h["count"], h["_order"]))
    out = best_hits[:MAX_VIDEO_TERMS]
    for entry in out:
        entry.pop("_order", None)
    return out


def glossary(domain: str | None = None) -> list[dict]:
    """词条 + videos（命中过它的 resource_id 列表）+ known（videos 非空）。

    domain 不认识时**不报错**，回退成全部领域（页面/接口都不该因此 500）。
    每条视频只在自己所属领域的词表里认领词（D11），避免跨域同名互相污染。
    """
    data = load()
    codes = [domain] if domain in data["domains"] else list(data["domains"])
    texts = _texts_by_rid()
    rid_domain = _rid_domains(data, texts)
    out = []
    for code in codes:
        dom = data["domains"][code]
        for term in dom["terms"]:
            videos = []
            for rid, lines in texts.items():
                if rid_domain.get(rid) != code:
                    continue
                if any(_count(line, _needles(term)) for line in lines):
                    videos.append(rid)
            entry = _entry(code, dom, term)
            entry["videos"] = videos
            entry["known"] = bool(videos)
            out.append(entry)
    return out


def domains() -> list[dict]:
    """领域列表：code / 中文名 / 词数 / 已命中词数。"""
    data = load()
    texts = _texts_by_rid()
    rid_domain = _rid_domains(data, texts)
    out = []
    for code, dom in data["domains"].items():
        known = 0
        for term in dom["terms"]:
            if any(_count(line, _needles(term))
                   for rid, lines in texts.items() if rid_domain.get(rid) == code
                   for line in lines):
                known += 1
        out.append({"code": code, "name": dom.get("name") or code,
                    "terms": len(dom["terms"]), "known_terms": known})
    return out


def stats() -> dict:
    """总数与按域分布（测试和接口都用这个口径）。"""
    data = load()
    ds = domains()
    total = sum(d["terms"] for d in ds)
    known = sum(d["known_terms"] for d in ds)
    return {"version": data.get("version"), "domains": len(ds), "terms": total,
            "known": known, "unknown": total - known,
            "by_domain": {d["code"]: d["terms"] for d in ds}}


# ---------------------------------------------------------------- 只读接口载荷
def api(domain: str | None = None, rid: str | None = None) -> dict:
    """`GET /api/jargon` 的返回结构（server 只负责转发参数）。

    - 无参数：domains 列表 + 总数；
    - `?domain=`：该域词表（含 videos/known）；
    - `?rid=`：该视频的 for_video（≤5 条）；
    - 两个都给：两段都在。
    """
    data = load()
    ds = domains()
    out = {"version": data.get("version"), "total": sum(d["terms"] for d in ds),
           "domains": ds}
    if domain:
        known_code = domain in data["domains"]
        out["domain"] = {"code": domain if known_code else None,
                         "name": data["domains"][domain]["name"] if known_code else None,
                         "requested": domain, "fallback": not known_code}
        out["terms"] = glossary(domain if known_code else None)
    if rid:
        res = store.get_resource(rid)
        out["rid"] = rid
        out["video"] = ({"id": res["id"], "title": res.get("title"),
                         "part": res.get("part")} if res else None)
        out["video_terms"] = for_video(rid)
    return out


if __name__ == "__main__":  # 手动看一眼：python app/jargon.py
    print(json.dumps(stats(), ensure_ascii=False, indent=2))
