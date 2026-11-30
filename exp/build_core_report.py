"""把 core_groups.json 渲染成一页说明图（HTML → 截图用）。"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "core_groups.json")
OUT = os.path.join(ROOT, "docs", "research", "core-groups.html")

WEAK = {"core_11": "课程章节内容，不是可迁移动作", "core_12": "单一操作，换场景不成立",
        "core_09": "三条里两条是泛泛表述，证据弱"}


def main() -> None:
    d = json.load(open(DATA, encoding="utf-8"))
    items = []
    for g in d["items"]:
        items.append({
            "id": g["core_id"], "action": g["action"], "effect": g["effect"],
            "n": len(g["claims"]), "scenes": g["scenes"],
            "params": [{"lever": p.get("lever"), "values": p.get("values") or []}
                       for p in g["params"]],
            "weak": WEAK.get(g["core_id"], ""),
            "claims": [c["statement"] for c in g["claims"][:3]],
        })
    snow = [c for g in d["items"] for c in g["claims"] if "雪山" in c["statement"]]
    html = TEMPLATE.replace("__DATA__", json.dumps(
        {"groups": items, "covered": d["covered_claims"], "total": d["claims"],
         "counter": d["counterexamples"], "snow": snow}, ensure_ascii=False))
    open(OUT, "w", encoding="utf-8").write(html)
    print(OUT, os.path.getsize(OUT) // 1024, "KB")


TEMPLATE = r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>可迁移核 v1（15 组）</title>
<style>
:root{--bg:#0b0d10;--card:#14181d;--line:#232a31;--ink:#e9eef3;--dim:#8b97a3;--acc:#6fe3c4;--warn:#f5b455;--rose:#ff8fa3}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:28px 24px 60px}
h1{font-size:21px;margin:0 0 6px}.sub{color:var(--dim);font-size:13px;margin-bottom:20px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:22px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.kpi b{display:block;font-size:22px;color:var(--acc)}.kpi span{color:var(--dim);font-size:12px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.card h3{margin:0 0 4px;font-size:14px}
.card .eff{color:var(--acc);font-size:12.5px}
.card .m{color:var(--dim);font-size:12px;margin:4px 0 6px}
.card ul{margin:4px 0 0;padding-left:16px;color:#c6d0da;font-size:12.5px}
.card li{margin:2px 0}
.badge{display:inline-block;padding:0 7px;border-radius:99px;font-size:11px;border:1px solid var(--line);margin-left:6px}
.warn{color:var(--warn);border-color:#5a4322}.rose{color:var(--rose);border-color:#5c2a33}
h2{font-size:15px;margin:26px 0 10px;padding-left:9px;border-left:3px solid var(--acc)}
.note{color:var(--dim);font-size:12.5px;margin-top:8px}
.snow{background:#171213;border:1px solid #3a2a2c;border-radius:12px;padding:12px 14px}
.snow p{margin:6px 0;font-size:13px}
</style></head><body><div class="wrap">
<h1>可迁移核 v1：15 组，覆盖 59 / 103 条摄影 claim</h1>
<div class="sub">生成方式：逐条抽「动作·效果·参数·条件」→ 一次模型归并 → 人工复核。只落 JSON，不改库。</div>
<div class="kpis" id="kpis"></div>
<h2>① 15 个候选核</h2>
<div class="grid" id="grid"></div>
<h2>② 雪山那条链：不是参数网格，是三个目标</h2>
<div class="snow" id="snow"></div>
<h2>③ 模型自己给出的反例（不许并的证据）</h2>
<div class="snow" id="counter"></div>
<div class="note">复核标记：<span class="badge warn">弱</span> 表示我认为这组不该进盲测；其余组进入 M1 组合实验。</div>
</div>
<script>
const D=__DATA__;
document.getElementById('kpis').innerHTML=[
 ['候选核',D.groups.length,'组'],['覆盖 claim',D.covered,'/ '+D.total],
 ['参数网格',D.groups.filter(g=>g.params.some(p=>p.lever!=='动作'&&(p.values||[]).length>1)).length,'组'],
 ['反例',D.counter.length,'条']].map(([k,v,s])=>`<div class="kpi"><b>${v}</b><span>${k} · ${s}</span></div>`).join('');
document.getElementById('grid').innerHTML=D.groups.map(g=>`
 <div class="card"><h3>${g.id} · ${g.action}${g.weak?'<span class="badge warn">弱</span>':''}</h3>
  <div class="eff">→ ${g.effect}</div>
  <div class="m">${g.n} 条 · 场景：${(g.scenes||[]).join(' / ')||'—'}${g.params.length?(' · 参数：'+g.params.map(p=>p.lever+'='+(p.values||[]).join('|')).join('，')):''}</div>
  <ul>${g.claims.map(c=>`<li>${c.slice(0,42)}</li>`).join('')}</ul></div>`).join('');
document.getElementById('snow').innerHTML=
 `<p>「拍雪山」那条视频的 3 条断言，只有 1 条进了核（前景→层次），另外 2 条各自成组：</p>`+
 (D.snow||[]).map(c=>`<p>· ${c.statement}</p>`).join('')+
 `<p class="note">3x 让山显近、2x 兼顾人景、蹲下+前景增层次——是三个不同目标，不是同一个核的三个参数。复杂任务要的是把它们<b>组合</b>起来，这也解释了为什么下一步是组合而不是参数网格。</p>`;
document.getElementById('counter').innerHTML=(D.counter||[]).map(c=>`<p>· ${c.why}</p>`).join('');
</script></body></html>"""


if __name__ == "__main__":
    main()
