"""把一支视频的所有 claim 归成「体系 → 主干 → claim」，并画出一张体系图。

    python tools/system_map.py <resource_id>
"""

import html
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
from pipeline import llm  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "system-demo.html")
BASE = "http://127.0.0.1:8902"

LATERAL_SYS = (
    "你在一张知识体系图里找「横向关联」：两根不同主干下的陈述，为什么应该放在一起看。\n"
    "输出 2–3 条，每条给：主干A的名字、主干B的名字、一句话说明它们共同在解决什么问题（不超过 24 字）。\n"
    "只输出 JSON：{\"links\":[{\"a\":\"\",\"b\":\"\",\"why\":\"\"}]}"
)


def get(url):
    return json.loads(urllib.request.urlopen(url, timeout=25).read().decode())


def main():
    rid = sys.argv[1] if len(sys.argv) > 1 else None
    if not rid:
        items = get(BASE + "/api/resources")["items"]
        rid = next(i["id"] for i in items if "关卡" in (i["title"] or ""))
    d = get(BASE + "/api/resources/" + rid)
    res = d["resource"]
    claims = d["knowledge"]
    texts = [c["statement"] for c in claims]

    sysmap = llm.systemize(res["title"], texts)
    if not sysmap:
        print("模型没返回")
        return
    print("体系:", sysmap["system"])
    for t in sysmap["trunks"]:
        print("  主干:", t["name"], "→", [texts[i][:16] for i in t["claims"]])

    trunk_names = [t["name"] for t in sysmap["trunks"]]
    lateral = []
    try:
        raw = llm.chat([{"role": "system", "content": LATERAL_SYS},
                        {"role": "user", "content":
                         "主干与陈述：\n" + "\n".join(
                             f"{t['name']}：" + "；".join(texts[i] for i in t["claims"])
                             for t in sysmap["trunks"])
                         + '\n\n只输出 JSON {"links":[{"a":"","b":"","why":""}]}'}],
                       json_mode=True, max_tokens=500, temperature=0.3)
        lateral = llm._json(raw).get("links") or []
    except Exception as exc:
        print("横向关联失败:", exc)

    cards = ""
    for k, t in enumerate(sysmap["trunks"]):
        lis = "".join(
            f"<li>{html.escape(texts[i])}<em>{claims[i].get('kind', '')}</em></li>"
            for i in t["claims"] if i < len(texts))
        cards += f"""
        <article class="trunk" data-k="{k}">
          <div class="tk-h"><span class="tk-n">主干 {k+1}</span><b>{html.escape(t['name'])}</b>
            <em>{len(t['claims'])} 条</em></div>
          <ul>{lis}</ul>
        </article>"""

    lk = ""
    for l in lateral[:3]:
        lk += (f"<div class='lat'><b>{html.escape(l.get('a',''))}</b>"
               f"<span class='lat-x'>↔</span><b>{html.escape(l.get('b',''))}</b>"
               f"<p>{html.escape(l.get('why',''))}</p></div>")

    doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>体系图 · {html.escape(res['title'][:20])}</title>
<style>
:root{{--bg:#08090d;--txt:#e9ebf2;--dim:#a3abbd;--faint:#767e90;--line:rgba(255,255,255,.09);
--jade:#6fe3c4;--amber:#f5b455;--violet:#b69cff;--rose:#ff8fa3;--blue:#7fd1ff}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--txt);line-height:1.65;
font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;-webkit-font-smoothing:antialiased}}
body::before{{content:"";position:fixed;inset:0;pointer-events:none;
background:radial-gradient(900px 600px at 12% -10%,rgba(111,227,196,.10),transparent 60%),
radial-gradient(900px 600px at 90% 2%,rgba(182,156,255,.09),transparent 60%)}}
.wrap{{position:relative;max-width:1180px;margin:0 auto;padding:56px 26px 90px}}
.kicker{{font-size:10.5px;letter-spacing:.3em;color:var(--faint);text-transform:uppercase}}
h1{{font-size:34px;margin:14px 0 10px;letter-spacing:-.02em}}
h1 em{{font-style:normal;color:var(--jade)}}
.sub{{font-size:13px;color:var(--dim);max-width:780px}}
.meta{{margin-top:18px;display:flex;gap:26px;font-size:11.5px;color:var(--faint);flex-wrap:wrap}}
.meta b{{color:var(--txt);font-family:monospace;font-size:13px}}
h2{{font-size:11px;letter-spacing:.26em;text-transform:uppercase;color:var(--faint);margin:46px 0 16px}}
.trunks{{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}}
.trunk{{border:1px solid var(--line);border-radius:16px;padding:18px 20px;background:rgba(255,255,255,.025)}}
.tk-h{{display:flex;align-items:baseline;gap:9px;margin-bottom:12px}}
.tk-n{{font-size:9px;letter-spacing:.14em;color:var(--faint);border:1px solid var(--line);
border-radius:20px;padding:2px 8px}}
.tk-h b{{font-size:15px;color:var(--jade);font-weight:650}}
.tk-h em{{margin-left:auto;font-style:normal;font-size:10px;color:var(--faint);font-family:monospace}}
.trunk ul{{margin:0;padding:0;list-style:none}}
.trunk li{{font-size:12.5px;color:var(--dim);padding:7px 0 7px 14px;position:relative;line-height:1.7;
border-bottom:1px solid rgba(255,255,255,.045)}}
.trunk li:last-child{{border-bottom:0}}
.trunk li::before{{content:"·";position:absolute;left:0;color:var(--faint)}}
.trunk li em{{font-style:normal;font-size:9px;color:var(--faint);border:1px solid var(--line);
border-radius:4px;padding:0 5px;margin-left:7px;vertical-align:1px}}
.lats{{display:grid;gap:10px}}
.lat{{border:1px solid rgba(245,180,85,.22);background:rgba(245,180,85,.05);border-radius:13px;padding:14px 16px}}
.lat b{{font-size:12.5px;color:var(--amber);font-weight:600}}
.lat-x{{margin:0 10px;color:var(--faint)}}
.lat p{{margin:7px 0 0;font-size:11.5px;color:var(--dim)}}
.note{{margin-top:40px;font-size:11.5px;color:var(--faint);line-height:1.8;border-left:2px solid var(--line);padding-left:14px}}
@media(max-width:820px){{.trunks{{grid-template-columns:1fr}}.wrap{{padding:34px 16px 70px}}h1{{font-size:24px}}}}
</style></head><body><div class="wrap">
<div class="kicker">弈识 YISHI · 知识体系图</div>
<h1>一支视频，拆成<em>{len(sysmap['trunks'])} 根主干</em></h1>
<p class="sub">{html.escape(res.get('overview') or '')}</p>
<div class="meta">
  <span>{html.escape(res['title'][:26])}</span>
  <span>UP · {html.escape(res.get('up') or '')}</span>
  <span>体系 · <b>{html.escape(sysmap['system'])}</b></span>
  <span>claim · <b>{len(texts)}</b></span>
</div>
<h2>主干与横向展开</h2>
<div class="trunks">{cards}</div>
<h2>横向关联：哪些主干该放在一起理解</h2>
<div class="lats">{lk or '<p class="sub">这次没生成出横向关联。</p>'}</div>
<div class="note">
「主干」不是分类标签，是承重能力：拿掉它，这套知识就散架。<br>
主干下的条目是横向展开——它们互相解释，读完一组才算真的懂那一根。
</div>
</div></body></html>"""
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(doc)
    print("written", OUT)


if __name__ == "__main__":
    main()
