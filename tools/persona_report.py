"""从库里真实数据生成「两个博主的树对比」页面。

样本是真实的（豚哥爱养鱼 vs 马达养了走地鱼，同一话题两派做法），
但只有各 1 支视频，所以标注为「样本量：各 1 支」。
"""

import html
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "persona-demo.html")
BRANCH_NAME = "养鱼"

CONCLUSION = ("是", "就是", "不是", "并非", "没有", "等于")
STRONG = ("最", "必须", "一定", "千万", "根本", "绝对", "其实", "只能")


def fetch(url):
    return json.loads(urllib.request.urlopen(url, timeout=20).read().decode())


def hit(text: str, keys) -> bool:
    return any(k in (text or "") for k in keys)


def has_number(text: str) -> bool:
    return bool(re.search(r"\d", text or ""))


def main():
    state = fetch("http://127.0.0.1:8902/api/state")
    branch = next((b for b in state["branches"] if b["name"] == BRANCH_NAME), None)
    if not branch:
        print("no branch", BRANCH_NAME)
        return
    people = {}
    for n in state["nodes"]:
        if n.get("branch") != branch["id"]:
            continue
        for m in n.get("moves") or []:
            up = m.get("from")
            if not up:
                continue
            p = people.setdefault(up, {"topics": {}, "claims": [], "q": []})
            p["topics"].setdefault(n["title"], []).append(m)
            p["claims"].append((n["title"], m))
            if m.get("q"):
                p["q"].append(m["q"])

    conflicts = []
    for n in state["nodes"]:
        for c in n.get("conflicts") or []:
            conflicts.append((n["title"], c))

    ranked = sorted(people.items(), key=lambda kv: -len(kv[1]["claims"]))
    if len(ranked) < 2:
        print("需要至少两个博主")
        return
    (a_name, A), (b_name, B) = ranked[0], ranked[1]

    def summary(p):
        cl = p["claims"]
        conc = sum(1 for _, m in cl if hit(m.get("t"), CONCLUSION))
        strong = sum(1 for _, m in cl if hit(m.get("t"), STRONG))
        nums = sum(1 for _, m in cl if has_number(m.get("t") or ""))
        return {
            "claims": len(cl), "topics": len(p["topics"]),
            "q": round(sum(p["q"]) / len(p["q"]), 2) if p["q"] else 0,
            "conc": conc, "strong": strong, "nums": nums,
        }

    sa, sb = summary(A), summary(B)
    a_topics = set(A["topics"]), set(B["topics"])

    def card(name, p, s, other_topics):
        rows = []
        for t, ms in p["topics"].items():
            lis = "".join(
                f"<li>{html.escape(m.get('t') or '')}"
                f"<i>{('%.2f' % (m.get('q') or 0)) if m.get('q') else ''}</i></li>"
                for m in ms)
            rows.append(f"<div class='tp'><h4>{html.escape(t)}</h4><ul>{lis}</ul></div>")
        blind = other_topics - set(p["topics"])
        blind_html = ("<div class='blind'><b>他的盲区</b>" +
                      "".join(f"<span>{html.escape(x)}</span>" for x in blind) +
                      "</div>") if blind else ""
        stance_txt = f"平均每条 {s['claims'] / max(1, s['topics']):.1f} 条 claim 挂在同一个主题下"
        return f"""
        <section class="col">
          <header>
            <div class="up">{html.escape(name)}</div>
            <div class="meta">{s['claims']} 条 claim · {s['topics']} 个主题 · 来源质量 {s['q']}</div>
            <div class="bars">
              <div><span>结论句</span><i style="width:{(s['conc'] / max(1, s['claims']) * 100):.0f}%"></i><b>{(s['conc'] / max(1, s['claims']) * 100):.0f}%</b></div>
              <div><span>强判断</span><i class="neg" style="width:{(s['strong'] / max(1, s['claims']) * 100):.0f}%"></i><b>{(s['strong'] / max(1, s['claims']) * 100):.0f}%</b></div>
              <div><span>带参数</span><i class="num" style="width:{(s['nums'] / max(1, s['claims']) * 100):.0f}%"></i><b>{(s['nums'] / max(1, s['claims']) * 100):.0f}%</b></div>
            </div>
            <div class="stance">{stance_txt}</div>
          </header>
          {''.join(rows)}
          {blind_html}
        </section>"""

    conf_html = ""
    for topic, c in conflicts[:3]:
        conf_html += f"""
        <div class="conf">
          <div class="cf-topic">{html.escape(topic)}</div>
          <div class="cf-side a"><b>{html.escape(c.get('aFrom') or '')}</b><span>{html.escape(c.get('a') or '')}</span>
            <em>质量 {c.get('aQuality') or 0}</em></div>
          <div class="cf-vs">vs</div>
          <div class="cf-side b"><b>{html.escape(c.get('bFrom') or '')}</b><span>{html.escape(c.get('b') or '')}</span>
            <em>质量 {c.get('bQuality') or 0}</em></div>
          <div class="cf-why">{html.escape(c.get('why') or '')}</div>
        </div>"""

    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>两个人的树 · {BRANCH_NAME}</title>
<style>
:root{{--bg:#08090d;--txt:#e9ebf2;--dim:#a3abbd;--faint:#767e90;--line:rgba(255,255,255,.09);
--jade:#6fe3c4;--amber:#f5b455;--rose:#ff8fa3;--blue:#7fd1ff}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--txt);font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;
line-height:1.65;-webkit-font-smoothing:antialiased}}
body::before{{content:"";position:fixed;inset:0;pointer-events:none;
background:radial-gradient(800px 500px at 10% -10%,rgba(111,227,196,.09),transparent 60%),
radial-gradient(800px 500px at 90% 0%,rgba(182,156,255,.09),transparent 60%)}}
.wrap{{position:relative;max-width:1180px;margin:0 auto;padding:52px 26px 80px}}
.kicker{{font-size:10.5px;letter-spacing:.3em;color:var(--faint);text-transform:uppercase}}
h1{{font-size:34px;margin:12px 0 8px;letter-spacing:-.02em}}
.sub{{font-size:13px;color:var(--dim);max-width:760px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:30px}}
.col{{border:1px solid var(--line);border-radius:16px;padding:20px 20px 16px;background:rgba(255,255,255,.025)}}
.up{{font-size:17px;font-weight:650}}
.meta{{font-size:11px;color:var(--faint);margin-top:4px}}
.bars{{margin-top:14px;display:grid;gap:6px}}
.bars div{{display:grid;grid-template-columns:44px 1fr 34px;align-items:center;gap:8px;font-size:10.5px;color:var(--faint)}}
.bars span{{width:44px;flex:0 0 44px}}
.bars i{{height:5px;border-radius:3px;background:var(--jade);display:block;min-width:2px}}\n.bars b{{font-family:monospace;font-size:9.5px;color:var(--faint);width:34px;text-align:right}}
.bars i.neg{{background:var(--rose)}} .bars i.num{{background:var(--blue)}}
.stance{{margin-top:10px;font-size:11px;color:var(--dim)}}
.tp{{margin-top:16px;padding-top:14px;border-top:1px solid rgba(255,255,255,.06)}}
.tp h4{{margin:0 0 8px;font-size:12.5px;color:var(--jade);font-weight:600}}
.tp ul{{margin:0;padding:0;list-style:none}}
.tp li{{font-size:12px;color:var(--dim);padding:5px 0 5px 12px;position:relative;line-height:1.6}}
.tp li::before{{content:"·";position:absolute;left:0;color:var(--faint)}}
.tp li i{{font-style:normal;font-size:9.5px;color:var(--faint);font-family:monospace;margin-left:6px}}
.blind{{margin-top:16px;border-top:1px dashed rgba(255,255,255,.12);padding-top:12px}}
.blind b{{font-size:10px;letter-spacing:.18em;color:var(--rose);display:block;margin-bottom:7px}}
.blind span{{display:inline-block;font-size:11px;color:var(--dim);border:1px solid rgba(255,143,163,.25);
border-radius:20px;padding:3px 10px;margin:0 6px 6px 0}}
h2{{font-size:11px;letter-spacing:.26em;text-transform:uppercase;color:var(--faint);margin:46px 0 16px}}
.conf{{border:1px solid rgba(245,180,85,.25);border-radius:14px;padding:16px 18px;background:rgba(245,180,85,.05);margin-bottom:12px}}
.cf-topic{{font-size:10px;letter-spacing:.16em;color:var(--faint);margin-bottom:10px}}
.cf-side{{font-size:12.5px;line-height:1.65}}
.cf-side b{{display:block;font-size:10px;color:var(--faint);font-weight:500;margin-bottom:3px}}
.cf-side em{{display:block;font-style:normal;font-size:9.5px;color:var(--faint);margin-top:4px}}
.cf-vs{{font-size:9px;color:var(--amber);letter-spacing:.24em;margin:9px 0}}
.cf-why{{margin-top:10px;font-size:10.5px;color:var(--faint)}}
.note{{margin-top:36px;font-size:11px;color:var(--faint);line-height:1.8;border-left:2px solid var(--line);padding-left:14px}}
@media(max-width:820px){{.grid{{grid-template-columns:1fr}}h1{{font-size:24px}}}}
</style></head><body><div class="wrap">
<div class="kicker">弈识 YISHI · 倒推一个人的知识树</div>
<h1>同一个话题，两个人的树长得不一样</h1>
<p class="sub">这些不是标签，是从他们各自视频里拆出来的 claim。看谁能看到哪一面、谁在回避什么、谁给了具体参数。</p>
<div class="grid">{card(a_name, A, sa, a_topics[1])}{card(b_name, B, sb, a_topics[0])}</div>
<h2>他们在哪一件事上直接对撞</h2>
{conf_html or '<p class="sub">这批数据里没有检测到冲突。</p>'}
<div class="note">
数据来自本机真实摄入：{html.escape(a_name)} {sa['claims']} 条 claim、{html.escape(b_name)} {sb['claims']} 条 claim。
<b>样本量各 1 支视频</b>，所以「盲区」只代表这两支视频的覆盖差，不代表这个人的全部。
要做成产品，需要订阅一个博主足够多的内容，才能画出稳定的树。
</div>
</div></body></html>"""
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print("written", OUT, len(doc), "bytes")
    print("A:", a_name, sa)
    print("B:", b_name, sb)


if __name__ == "__main__":
    main()
