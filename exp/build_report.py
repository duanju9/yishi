"""生成意图召回的效果报告（HTML + 真实帧），供截图/阅读。

数据全部来自真实库：audit 统计、变体对、意图召回结果、证据帧。
"""
from __future__ import annotations

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import engine  # noqa: E402
import intent  # noqa: E402
import store  # noqa: E402

OUT = os.path.join(ROOT, "docs", "research")
IMG = os.path.join(OUT, "img")
FAV = json.load(open(os.path.join(ROOT, "exp", "fav_rids.json")))

QUERIES = [
    "明天下午去咖啡店，想给朋友拍几张松弛自然的人像",
    "周末去雪山玩，想拍出有氛围的照片",
    "照片里腿总显得很短",
]


def copy_frame(rid: str, rel: str, tag: str, t: float | None = None) -> str:
    """优先按秒现抽一帧（证据帧通常比章节封面准），失败再退回章节帧。"""
    from pipeline import media
    os.makedirs(IMG, exist_ok=True)
    dst = os.path.join(IMG, f"{tag}.jpg")
    clip = os.path.join(ROOT, "data", "resources", rid, "clip.mp4")
    if t is not None and os.path.exists(clip):
        media.frame_at(clip, float(t), dst, width=720)
        if os.path.exists(dst):
            return f"img/{tag}.jpg"
    src = os.path.join(ROOT, "data", "resources", rid, rel)
    if not os.path.exists(src):
        return ""
    shutil.copyfile(src, dst)
    return f"img/{tag}.jpg"


def main() -> None:
    state = engine.load_state()
    rows = store.knowledge_all()
    fav_all = json.load(open(os.path.join(ROOT, "exp", "favlist.json"), encoding="utf-8"))
    audit = {
        "resources": len(store.list_resources()),
        "claims": len(rows),
        "foundation": sum(1 for r in rows if r["level"] == "foundation"),
        "scenario": sum(1 for r in rows if r["level"] == "scenario"),
        "noise": sum(1 for r in rows if r["level"] == "noise"),
        "variants": len(store.variants_all(1000)),
        "fav": len(FAV),
        "fav_total": len(fav_all),
    }
    fav_claims = [r for r in rows if r["resource_id"] in FAV]
    audit["fav_claims"] = len(fav_claims)

    # 变体对：优先收藏夹内部（摄影），只给最终展示的那一对抽帧
    by_id = {r["id"]: r for r in rows}
    cands = []
    for v in store.variants_all(80):
        a, b = by_id.get(v["a"]), by_id.get(v["b"])
        if not a or not b:
            continue
        cands.append({"kind": v["kind"], "score": v["score"], "why": v["why"],
                      "fav": a["resource_id"] in FAV and b["resource_id"] in FAV,
                      "a": a, "b": b})
    cands.sort(key=lambda c: (not c["fav"], -c["score"]))
    sel = ([c for c in cands if c["fav"]] or cands)[:1]
    variants = []
    for c in sel:
        a, b = c["a"], c["b"]
        fa = copy_frame(a["resource_id"], a.get("frame") or "", "var_a", a.get("t"))
        fb = copy_frame(b["resource_id"], b.get("frame") or "", "var_b", b.get("t"))
        if not fa or not fb:
            continue
        variants.append({"kind": c["kind"], "score": c["score"], "why": c["why"],
                         "a": {"s": a["statement"], "t": a["t"], "fa": fa,
                               "title": a.get("res_title"), "up": a.get("res_up")},
                         "b": {"s": b["statement"], "t": b["t"], "fb": fb,
                               "title": b.get("res_title"), "up": b.get("res_up")}})

    def pick(level, n=3):
        pool = [r for r in rows if r["level"] == level and len(r["statement"]) > 12]
        pool.sort(key=lambda r: (-(r["resource_id"] in FAV), len(r["statement"])))
        return [{"s": r["statement"], "tags": r["scene_tags"] or [],
                 "t": r["t"], "title": r.get("res_title")} for r in pool[:n]]
    strata = {"foundation": pick("foundation"), "scenario": pick("scenario")}

    demos = []
    for i, q in enumerate(QUERIES):
        out = intent.recall_intent(state, q, rows)
        steps = []
        keep = [s for s in out["steps"] if s["score"] >= 0.18][:4] or out["steps"][:3]
        for j, s in enumerate(keep):
            img = copy_frame(s["evidence"]["rid"], s["evidence"]["frame"].split("/media/")[-1].split("/", 1)[1]
                             if "/media/" in s["evidence"]["frame"] else "",
                             f"q{i}_s{j}", s["evidence"]["t"])
            steps.append({"kind": s["kind"], "statement": s["statement"], "why": s["why"],
                          "t": s["evidence"]["t"], "title": s["evidence"]["title"],
                          "up": s["evidence"]["up"], "img": img, "score": s["score"]})
        demos.append({"query": q, "intent": out["intent"], "steps": steps,
                      "gaps": out["gaps"]})

    ev = json.load(open(os.path.join(ROOT, "exp", "intent_eval.json"), encoding="utf-8"))
    data = {"audit": audit, "variants": variants, "demos": demos, "eval": ev,
            "strata": strata}
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    path = os.path.join(OUT, "intent-recall.html")
    open(path, "w", encoding="utf-8").write(html)
    print(path, os.path.getsize(path) // 1024, "KB",
          "| variants", len(variants), "| demos", len(demos))


TEMPLATE = r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>弈识 · 意图召回与通用/特化分层（真实数据）</title>
<style>
:root{--bg:#0b0d10;--card:#14181d;--line:#232a31;--ink:#e9eef3;--dim:#8b97a3;--acc:#6fe3c4;--warn:#f5b455;--rose:#ff8fa3}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:30px 26px 70px}
h1{font-size:23px;margin:0 0 6px}
.sub{color:var(--dim);font-size:13px;margin-bottom:22px}
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-bottom:26px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.kpi b{display:block;font-size:24px;line-height:1.2;color:var(--acc)}
.kpi span{color:var(--dim);font-size:12px}
h2{font-size:16px;margin:30px 0 12px;padding-left:9px;border-left:3px solid var(--acc)}
.q{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin-bottom:16px}
.q .ask{font-size:15px;margin-bottom:4px}
.tags{color:var(--dim);font-size:12.5px;margin-bottom:12px}
.step{display:grid;grid-template-columns:128px 1fr;gap:14px;padding:12px 0;border-top:1px solid var(--line)}
.step img{width:128px;aspect-ratio:16/9;object-fit:cover;border-radius:8px;border:1px solid var(--line);background:#000}
.step h4{margin:0 0 4px;font-size:14px;font-weight:600}
.step .meta{color:var(--dim);font-size:12px}
.badge{display:inline-block;padding:0 7px;border-radius:99px;font-size:11px;border:1px solid var(--line);margin-right:6px}
.f{color:var(--warn);border-color:#5a4322}.s{color:var(--acc);border-color:#1f5a4c}
.var{display:grid;grid-template-columns:1fr 1fr;gap:14px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:14px}
.var img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:8px;border:1px solid var(--line)}
.var p{margin:8px 0 0;font-size:13.5px}
.var .m{color:var(--dim);font-size:12px;margin-top:6px}
.row{display:grid;grid-template-columns:200px 1fr;gap:14px}
.bar{height:9px;border-radius:6px;background:#1b232b;overflow:hidden;margin-top:6px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#6fe3c4,#8fb7ff)}
table{width:100%;border-collapse:collapse;font-size:13px}
td,th{padding:7px 8px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--dim);font-weight:500}
.note{color:var(--dim);font-size:12.5px;margin-top:10px}
</style></head><body><div class="wrap">
<h1>把「收藏过的拍摄视频」变成能按当下意图取回的知识</h1>
<div class="sub">真实数据：B 站收藏夹「拍摄的我」（60 条）→ 摄入 13 条 → 35 条 claim；通用层/特化场景自动分层；同一知识点变体保留；意图召回带真实帧与时间码。</div>
<div class="kpis" id="kpis"></div>

<h2>① 分层长什么样（规则判定，带理由）</h2>
<table id="strata"><tr><th style="width:70px">层级</th><th>claim 原文</th><th style="width:230px">场景标签</th></tr></table>
<div class="note">通用层 = 不绑定具体场地/姿态/主体；特化 = 绑定了场地/姿态/主体。标签会把章节标题/视频标题的上下文补进来（例：「趴下并看向镜头」本身没写咖啡店，但视频标题是咖啡店）。</div>

<h2>② 同一知识点的变体（保留，不合并）</h2>
<div id="vars"></div>
<div class="note">变体判定是文本 + 场景标签的规则（不调模型）；分数偏低是因为两条说法本身不同，但共享「咖啡店 / 生活感」这个知识点。</div>

<h2>③ 一句话意图 → 有顺序的行动路径</h2>
<div id="demos"></div>

<h2>④ 指标（真实库上跑，非人工判分）</h2>
<div class="row"><div>
  <div class="kpi" style="margin-bottom:10px"><b id="r1"></b><span>recall@1（12 条 query）</span></div>
  <div class="kpi"><b id="r3"></b><span>库里有对应内容时的 recall@3</span></div>
</div><div>
  <table id="tbl"></table>
  <div class="note" id="evnote"></div>
</div></div>

<div class="note">口径：期望关键词出现在返回步骤的 claim 原文或场景标签里即算命中。这是关键词级校验，不是人工判分；失败样例已在下方列出。</div>
<div id="fails" class="note"></div>
</div>
<script>
const D = __DATA__;
const a = D.audit;
document.getElementById('kpis').innerHTML = [
 ['收藏夹视频', a.fav_total, '条（公开接口读取）'],
 ['已摄入', a.fav, '条短片段'],
 ['claim 总数', a.claims, '全库'],
 ['通用层', a.foundation, 'foundation'],
 ['特化场景', a.scenario, 'scenario'],
 ['变体对', a.variants, '跨视频'],
].map(([k,v,s])=>`<div class="kpi"><b>${v}</b><span>${k} · ${s}</span></div>`).join('');

document.getElementById('vars').innerHTML = D.variants.map(v=>`
 <div class="var">
  <div><img src="${v.a.fa}"><p>${v.a.s}</p><div class="m">${v.a.title||''} · ${fmt(v.a.t)} · ${v.a.up||''}</div></div>
  <div><img src="${v.b.fb}"><p>${v.b.s}</p><div class="m">${v.b.title||''} · ${fmt(v.b.t)} · ${v.b.up||''}</div></div>
 </div>
 <div class="m" style="margin:-6px 0 18px;color:#8b97a3;font-size:12.5px">关系：${v.kind} · 相似度 ${v.score} · ${v.why}</div>`).join('');

document.getElementById('strata').innerHTML = '<tr><th style="width:70px">层级</th><th>claim 原文</th><th style="width:230px">场景标签</th></tr>' +
 [['通用层', D.strata.foundation], ['特化场景', D.strata.scenario]].map(([k, arr]) =>
   arr.map(r=>`<tr><td><span class="badge ${k==='通用层'?'f':'s'}">${k}</span></td>
     <td>${r.s}<div class="m" style="color:#8b97a3;font-size:12px">${r.title||''} · ${fmt(r.t)}</div></td>
     <td style="color:#8b97a3">${(r.tags||[]).join(' / ')||'（无）'}</td></tr>`).join('')
 ).join('');

document.getElementById('demos').innerHTML = D.demos.map(d=>`
 <div class="q">
  <div class="ask">「${d.query}」</div>
  <div class="tags">识别到的意图：${(d.intent.tags||[]).join(' / ')||'（无）'}${d.gaps.length?(' · 缺口：'+d.gaps.map(g=>g.why).join('；')):''}</div>
  ${d.steps.map(s=>`<div class="step">
    ${s.img?`<img src="${s.img}">`:'<div></div>'}
    <div><h4><span class="badge ${s.kind==='foundation'?'f':'s'}">${s.kind==='foundation'?'通用层':'特化场景'}</span>${s.statement}</h4>
    <div class="meta">${s.title||''} · ${fmt(s.t)} · 命中 ${s.score} · ${s.why}</div></div>
  </div>`).join('')}
 </div>`).join('');

const e = D.eval;
document.getElementById('r1').textContent = e.recall_at_1.toFixed(2);
document.getElementById('r3').textContent = e.covered_recall_at_3.toFixed(2);
document.getElementById('tbl').innerHTML = '<tr><th>指标</th><th>值</th><th>说明</th></tr>'+
 [['recall@1（全部）', e.recall_at_1.toFixed(2), `n=${e.n}`],
  ['recall@3（全部）', e.recall_at_3.toFixed(2), ''],
  ['recall@1（有源）', e.covered_recall_at_1.toFixed(2), `n=${e.covered}，排除库里确实没有的 query`],
  ['变体对', a.variants, '跨视频、每条最多 2 个最近邻'],
  ['噪声 claim', a.noise, 'ASR 口令/数拍子，已挡在知识层外'],
 ].map(([k,v,s])=>`<tr><td>${k}</td><td>${v}</td><td>${s}</td></tr>`).join('');
const fails = (e.items||[]).filter(r=>!r.hit3).map(r=>r.query);
document.getElementById('fails').textContent = fails.length ? '未命中：' + fails.join('；') : '';
function fmt(t){const m=Math.floor(t/60),s=Math.round(t%60);return `${m}:${String(s).padStart(2,'0')}`}
</script></body></html>"""


if __name__ == "__main__":
    main()
