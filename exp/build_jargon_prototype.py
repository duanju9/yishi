"""生成 `docs/research/jargon-prototype.html`：渐进披露的静态原型（D10）。

用真实库数据跑一遍 `app/jargon.py`：
- 首屏**只**渲染 `for_video`（这条视频真实命中的 3–5 条）；
- 其余词按领域折叠、置灰；置灰项展开后列出关联视频标题（"知道去哪儿学"）。

    python exp/build_jargon_prototype.py            # 写默认路径
    python exp/build_jargon_prototype.py --rid res_x --out /tmp/p.html

不联网、不调模型、不写库；页面是纯静态 HTML + 少量内联样式。
"""

from __future__ import annotations

import html
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import jargon  # noqa: E402
import store  # noqa: E402

OUT = os.path.join(ROOT, "docs", "research", "jargon-prototype.html")


def _title(rid: str) -> str:
    res = store.get_resource(rid)
    return (res or {}).get("title") or rid


def _pick_video() -> str:
    """选命中最多的一条真实视频当首屏（命中条数 → 命中次数 → 资源顺序）。"""
    best_rid, best_score = "", (0, 0)
    for res in store.list_resources():
        hits = jargon.for_video(res["id"])
        score = (len(hits), sum(h["count"] for h in hits))
        if score > best_score:
            best_rid, best_score = res["id"], score
    if best_rid:
        return best_rid
    rows = store.list_resources()
    return rows[0]["id"] if rows else ""


def _example(rid: str, entry: dict) -> str:
    """这条词在原文里的一句例子（找不到就返回空串）。"""
    words = [entry["term"], *(entry.get("aliases") or [])]
    for claim in store.knowledge_of(rid):
        text = claim.get("statement") or ""
        if any(w in text for w in words):
            return text if len(text) <= 90 else text[:90] + "…"
    return ""


def _hit_card(entry: dict, rid: str) -> str:
    example = _example(rid, entry)
    eg = (f'<div class="eg">原话：「{html.escape(example)}」</div>' if example else "")
    return (
        f'<article class="hit" data-term="{html.escape(entry["term"])}" '
        f'data-domain="{html.escape(entry["domain"])}">'
        f'<div class="t">{html.escape(entry["term"])}'
        f'<span class="badge">{html.escape(entry["domain_name"])} · {html.escape(entry["category"])}</span>'
        f'<span class="cnt">命中 {entry["count"]} 次</span></div>'
        f'<div class="plain">{html.escape(entry["plain"])}</div>'
        f'<div class="check"><b>判据</b>{html.escape(entry["check"])}</div>'
        f'{eg}</article>')


def _grey_term(entry: dict) -> str:
    key = f'{entry["domain"]}|{entry["term"]}'
    if entry["videos"]:
        items = "".join(f'<li data-rid="{html.escape(rid)}">《{html.escape(_title(rid))}》</li>'
                        for rid in entry["videos"])
        videos = f'<ul class="vlist">{items}</ul>'
        badge = f'已讲 {len(entry["videos"])} 条视频'
    else:
        videos = '<div class="none">暂无关联视频（这个词还没在任何视频里出现过）</div>'
        badge = "未出现"
    aliases = ("、".join(entry["aliases"])) if entry.get("aliases") else "无"
    return (
        f'<details class="term grey" data-term="{html.escape(key)}" '
        f'data-known="{1 if entry["known"] else 0}">'
        f'<summary><span class="name">{html.escape(entry["term"])}</span>'
        f'<span class="meta">{html.escape(entry["category"])} / {html.escape(entry["element"])}</span>'
        f'<span class="badge">{html.escape(badge)}</span></summary>'
        f'<div class="body">'
        f'<div class="line"><b>人话</b>{html.escape(entry["plain"])}</div>'
        f'<div class="line"><b>判据</b>{html.escape(entry["check"])}</div>'
        f'<div class="line"><b>叫法</b>{html.escape(aliases)}</div>'
        f'<div class="line"><b>关联视频</b></div>{videos}'
        f'</div></details>')


def _domain_block(code: str, name: str, entries: list[dict]) -> str:
    terms = "".join(_grey_term(e) for e in entries)
    known = sum(1 for e in entries if e["known"])
    return (
        f'<details class="dom" data-domain="{html.escape(code)}">'
        f'<summary>{html.escape(name)}<span class="meta">{len(entries)} 词 · 已讲 {known}</span>'
        f'<span class="hint">展开看全部（置灰 = 还没在视频里讲过）</span></summary>'
        f'<div class="terms">{terms}</div></details>')


def render(rid: str | None = None) -> str:
    data = jargon.load()
    rid = rid or _pick_video()
    hits = jargon.for_video(rid) if rid else []
    res = store.get_resource(rid) if rid else None
    title = (res or {}).get("title") or rid or "（库里还没有资源）"
    part = (res or {}).get("part") or ""
    part_txt = (f'<span class="meta"> · {html.escape(part)}</span>'
                if part.strip() and part.strip() != title.strip() else "")
    stats = jargon.stats()
    grouped = jargon.glossary()

    if hits:
        hit_cards = "".join(_hit_card(h, rid) for h in hits)
        lead = (f'首屏只有这条视频<b>真实用到</b>的 {len(hits)} 条黑话（按出现次数降序，最多 5 条）。'
                f'其余 {stats["terms"] - len(hits)} 条折叠在下面并按领域置灰——'
                f'没在情境里出现的词，先不占注意力。')
    else:
        hit_cards = '<div class="empty">这条视频里没有命中任何词表里的黑话（for_video 返回空数组）。</div>'
        lead = '这条视频没有命中词表里的黑话；下面是全部词表（按领域折叠、置灰）。'

    blocks = "".join(_domain_block(code, data["domains"][code].get("name") or code,
                                   [e for e in grouped if e["domain"] == code])
                     for code in data["domains"])

    return TEMPLATE.format(
        title=html.escape(title), part=part_txt, rid=html.escape(rid or ""),
        lead=lead, hits=hit_cards, domains=blocks,
        total=stats["terms"], known=stats["known"],
        total_unknown=stats["unknown"], domain_count=stats["domains"],
        hit_count=len(hits))


def build(out: str | None = None, rid: str | None = None) -> dict:
    """生成 HTML，返回这次用到的数据（测试和 delivery 文档都靠它核对）。"""
    out = out or OUT
    os.makedirs(os.path.dirname(out), exist_ok=True)
    chosen = rid or _pick_video()
    body = render(chosen)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)
    hits = jargon.for_video(chosen) if chosen else []
    return {"out": out, "rid": chosen, "title": _title(chosen) if chosen else "",
            "hits": hits, "total": jargon.stats()["terms"],
            "domains": jargon.domains(), "bytes": os.path.getsize(out)}


TEMPLATE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>黑话原型：先讲这条视频用到的，再给可展开的地图</title>
<style>
:root{{--bg:#0b0d10;--card:#14181d;--line:#232a31;--ink:#e9eef3;--dim:#8b97a3;--acc:#6fe3c4;--warn:#f5b455;--blue:#8fb7ff}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
.wrap{{max-width:980px;margin:0 auto;padding:26px 24px 60px}}
h1{{font-size:21px;margin:0 0 6px}}.sub{{color:var(--dim);font-size:13px;margin-bottom:18px}}
h2{{font-size:15px;margin:26px 0 10px;padding-left:9px;border-left:3px solid var(--acc)}}
.hits{{display:grid;gap:10px}}
.hit{{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--acc);border-radius:12px;padding:12px 14px}}
.hit .t{{font-size:15px;font-weight:600}}
.hit .badge,.term .badge,.dom .meta{{display:inline-block;margin-left:8px;padding:0 8px;border-radius:99px;font-size:11px;border:1px solid var(--line);color:var(--dim);font-weight:400;vertical-align:2px}}
.hit .cnt{{float:right;color:var(--acc);font-size:12px;font-weight:400}}
.hit .plain{{margin:6px 0 4px;color:#c6d0da}}
.hit .check,.hit .eg{{color:var(--dim);font-size:12.5px}}.hit .check b{{color:var(--blue);margin-right:6px}}
.hit .eg{{margin-top:4px;color:#9fb0bf;font-style:italic}}
.dom{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin:8px 0}}
.dom>summary{{cursor:pointer;font-weight:600}}.dom .hint{{color:var(--dim);font-size:11.5px;margin-left:8px;font-weight:400}}
.terms{{margin-top:8px;display:grid;gap:6px}}
.grey{{opacity:.5}}.grey[open]{{opacity:.85}}
.term{{border:1px solid var(--line);border-radius:9px;padding:7px 10px;font-size:13px;background:#101419}}
.term>summary{{cursor:pointer}}.term .name{{font-weight:600}}.term .meta{{color:var(--dim);font-size:11px}}
.term .body{{margin-top:6px;color:#b9c5d0;font-size:12.5px}}
.term .line b{{color:var(--blue);margin-right:6px;font-weight:500}}
.vlist{{margin:2px 0 0 18px;padding:0;color:#c6d0da}}.vlist li{{margin:1px 0}}
.none{{color:var(--dim);font-size:12px}}
.empty{{color:var(--warn)}}.note{{color:var(--dim);font-size:12px;margin-top:10px}}
</style></head><body><div class="wrap">
<h1>黑话：先讲这条视频用到的，再给一份可展开的全局地图</h1>
<div class="sub">数据来自真实库与 <code>data/jargon.json</code>（version 2，5 个领域、{total} 条词）；首屏只跑 <code>for_video</code>，其余按领域折叠并置灰。</div>

<section id="first-screen" data-rid="{rid}" data-count="{hit_count}">
  <h2>① 这条视频用到的黑话（{hit_count} 条）</h2>
  <div class="sub">《{title}》{part}<br>{lead}</div>
  <div class="hits">{hits}</div>
</section>

<section id="domains">
  <h2>② 全部黑话：{domain_count} 个领域 · {total} 条（置灰 = 还没在任何视频里讲过）</h2>
  <div class="sub">当前库里真实命中过 {known} 条，其余 {total_unknown} 条置灰。置灰项点开能看到「哪几条视频会讲它」——把「看不懂」变成「知道去哪儿学」。</div>
  {domains}
</section>

<div class="note">生成命令：<code>python exp/build_jargon_prototype.py</code>　·　口径：term/aliases 字面命中 claim 原文，按次数降序取 ≤5；跨域同名词分域存储（D11），不全局去重。</div>
</div></body></html>"""


def main() -> int:
    out, rid = OUT, None
    args = sys.argv[1:]
    if "--out" in args:
        out = args[args.index("--out") + 1]
    if "--rid" in args:
        rid = args[args.index("--rid") + 1]
    info = build(out, rid)
    print(f"{info['out']}  ({info['bytes'] // 1024} KB)")
    print(f"首屏：{info['rid']} 《{info['title']}》 → {len(info['hits'])} 条："
          + "、".join(h["term"] for h in info["hits"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
