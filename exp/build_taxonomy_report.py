"""渲染「六要素分布 + 缺口 + 覆盖层」一页图。"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATS = os.path.join(ROOT, "exp", "element_stats.json")
OUT = os.path.join(ROOT, "docs", "research", "photo-taxonomy.html")

OVERRIDES = [
    {"style": "黑白", "base": "core_06 构图留白", "change": "色彩引导失效；改用明暗块面对比",
     "cond": "画面有强明暗结构", "params": "饱和 0 / 对比高"},
    {"style": "超广角", "base": "core_02 低机位显腿长", "change": "边缘畸变：主体别靠边，改靠中间/留边",
     "cond": "焦距 < 24mm 等效", "params": "焦距 16–24mm / 低角度"},
]


def main() -> None:
    s = json.load(open(STATS, encoding="utf-8"))
    data = {"primary": s["primary"], "any": s["any"], "unmapped": len(s["unmapped"]),
            "core_map": s["core_map"], "overrides": OVERRIDES}
    open(OUT, "w", encoding="utf-8").write(TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False)))
    print(OUT, os.path.getsize(OUT) // 1024, "KB")


TEMPLATE = r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>摄影六要素：分布、缺口、覆盖层</title>
<style>
:root{--bg:#0b0d10;--card:#14181d;--line:#232a31;--ink:#e9eef3;--dim:#8b97a3;--acc:#6fe3c4;--warn:#f5b455;--rose:#ff8fa3;--blue:#8fb7ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:28px 24px 56px}
h1{font-size:21px;margin:0 0 6px}.sub{color:var(--dim);font-size:13px;margin-bottom:22px}
h2{font-size:15px;margin:26px 0 12px;padding-left:9px;border-left:3px solid var(--acc)}
.bar{display:grid;grid-template-columns:90px 1fr 52px;gap:10px;align-items:center;margin:8px 0}
.bar .lab{color:var(--dim);font-size:13px}
.track{background:#1b232b;border-radius:6px;height:16px;overflow:hidden}
.fill{height:100%;background:linear-gradient(90deg,#6fe3c4,#8fb7ff)}
.bar .num{text-align:right;font-variant-numeric:tabular-nums;font-size:13px}
.gap{color:var(--warn);font-size:12px;margin-left:100px;margin-top:-6px}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.card h3{margin:0 0 6px;font-size:14px}
.card .m{color:var(--dim);font-size:12.5px}
.card .chg{color:var(--acc);font-size:13px;margin:6px 0}
table{width:100%;border-collapse:collapse;font-size:13px}
td,th{padding:7px 8px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--dim);font-weight:500}
.note{color:var(--dim);font-size:12.5px;margin-top:10px}
.kpi{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:8px}
.kpi div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.kpi b{display:block;font-size:20px;color:var(--acc)}
.kpi span{color:var(--dim);font-size:12px}
</style></head><body><div class="wrap">
<h1>摄影六要素：能覆盖 15 核，但「光色 / 时刻清晰」没内容</h1>
<div class="sub">106 条真实摄影 claim 的要素分布 · 极致分支用「覆盖层」而不是新核 · 量化分 P/N/G</div>

<div class="kpi" id="kpi"></div>

<h2>① 六要素分布（首要素，含未映射）</h2>
<div id="bars"></div>
<div class="note">未映射 28 条多为寒暄/ASR 残句，按规则进「待审」，不硬塞进任何要素。</div>

<h2>② 极致分支：覆盖层（不是新核）</h2>
<div class="cards" id="ov"></div>
<div class="note">规则：只有新动作或新效果才独立建核；把通用核推到极值/改条件用覆盖层。冲突时条件优先 → 实践证据多者优先 → 并列则两条都展示，永不覆盖原记录。</div>

<h2>③ 量化三式与现状</h2>
<table>
<tr><th>分</th><th>公式</th><th>现状</th></tr>
<tr><td>倾向 P</td><td>去重正反馈占比（观看≥80%/收藏/实践各 1，同视频同信号一次，90 天窗）</td><td>可算，但只反映收藏</td></tr>
<tr><td>新颖 N</td><td>未覆盖的〈动作,效果〉对 / 全部对</td><td><b>可算</b>（内容侧）</td></tr>
<tr><td>感悟 G</td><td>实践关联核的掌握度增量均值（无实践=缺失）</td><td><b>算不了</b>：5 条 evidence 全 manual，177/180 掌握度未知</td></tr>
</table>
<div class="note">所以现在只能展示「内容分布 + N」；P 要 ≥3 视频 + ≥1 次实践才配叫"偏好"，G 要带场景的实践证据才计分。</div>
</div>
<script>
const D=__DATA__;
const order=["光色","光学","构图","视点","表现","时刻清晰"];
const max=Math.max(...order.map(k=>D.primary[k]||0), D.unmapped);
document.getElementById('kpi').innerHTML=[
 ['15 核覆盖', '6/6', '要素全都能覆盖'],
 ['光色 claim', String(D.primary['光色']||0), '黑白/色彩无来源'],
 ['时刻清晰', String(D.primary['时刻清晰']||0), '长曝/抓拍无来源'],
].map(([k,v,s])=>`<div><b>${v}</b><span>${k} · ${s}</span></div>`).join('');
document.getElementById('bars').innerHTML=order.map(k=>{
 const v=D.primary[k]||0, w=Math.round(v/max*100);
 const gap=(k==='光色'||k==='时刻清晰')?'<div class="gap">← 明显缺口</div>':'';
 return `<div class="bar"><div class="lab">${k}</div><div class="track"><div class="fill" style="width:${w}%"></div></div><div class="num">${v}</div></div>${gap}`;
}).join('')+`<div class="bar"><div class="lab">未映射</div><div class="track"><div class="fill" style="width:${Math.round(D.unmapped/max*100)}%;background:#3a4650"></div></div><div class="num">${D.unmapped}</div></div>`;
document.getElementById('ov').innerHTML=D.overrides.map(o=>`
 <div class="card"><h3>${o.style}</h3>
  <div class="m">基核：${o.base}</div>
  <div class="chg">${o.change}</div>
  <div class="m">条件：${o.cond} · 参数：${o.params}</div></div>`).join('');
</script></body></html>"""


if __name__ == "__main__":
    main()
