"""渲染「三层标注 + 黑话 + 一个真实拆解」一页图。"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "research", "vibe-jargon.html")


def main() -> None:
    jar = json.load(open(os.path.join(ROOT, "data", "jargon.json"), encoding="utf-8"))
    # v0.7 起 jargon.json 按 domain 分组（version 2）：这里只取摄影域
    photo_terms = (jar.get("domains") or {}).get("photo", {}).get("terms") or jar.get("terms") or []
    vib = json.load(open(os.path.join(ROOT, "data", "vibe_decompose.json"), encoding="utf-8"))
    items = vib["items"]
    ex = next((i for i in items if "抱枕" in i["statement"]), items[0])
    ok = sum(1 for i in items if i.get("pass"))
    terms = [t for t in photo_terms if t["category"] in ("手段", "效果")][:10]
    data = {"ok": ok, "total": len(items), "terms": terms,
            "rejected": jar["rejected"], "ex": {
                "s": ex["statement"], "vibe": ex.get("vibe_hint"),
                "meaning": ex.get("vibe_meaning"), "features": ex.get("features"),
                "cores": ex.get("cores"), "test": ex.get("test")}}
    open(OUT, "w", encoding="utf-8").write(TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False)))
    print(OUT, os.path.getsize(OUT) // 1024, "KB")


TEMPLATE = r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>三层标注：手段 → 效果 → 感受</title>
<style>
:root{--bg:#0b0d10;--card:#14181d;--line:#232a31;--ink:#e9eef3;--dim:#8b97a3;--acc:#6fe3c4;--warn:#f5b455;--blue:#8fb7ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1140px;margin:0 auto;padding:26px 24px 50px}
h1{font-size:21px;margin:0 0 6px}.sub{color:var(--dim);font-size:13px;margin-bottom:20px}
h2{font-size:15px;margin:24px 0 10px;padding-left:9px;border-left:3px solid var(--acc)}
.layers{display:grid;grid-template-columns:1fr 40px 1fr 40px 1fr;align-items:center;gap:6px}
.layer{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;min-height:118px}
.layer h3{margin:0 0 6px;font-size:14px}
.layer .k{color:var(--dim);font-size:12.5px;line-height:1.7}
.arrow{color:var(--acc);font-size:22px;text-align:center}
.badge{display:inline-block;padding:0 7px;border-radius:99px;font-size:11px;border:1px solid var(--line);margin-left:6px;color:var(--dim)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.card .q{color:#c6d0da;font-size:13.5px;margin-bottom:8px}
.row{display:grid;grid-template-columns:70px 1fr;gap:10px;margin:6px 0;font-size:13px}
.row .l{color:var(--dim)}
table{width:100%;border-collapse:collapse;font-size:12.5px}
td,th{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--dim);font-weight:500}
.def{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.def div{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:13px}
.note{color:var(--dim);font-size:12.5px;margin-top:8px}
</style></head><body><div class="wrap">
<h1>三层标注：手段（六要素）→ 可观测效果 → 感受标签</h1>
<div class="sub">vibe 不是输入标签，是输出的一层；没有中间的可观测效果，就不许写感受。</div>

<div class="layers">
 <div class="layer"><h3>① 手段 · 六要素</h3><div class="k">光色 · 光学 · 构图<br>视点 · 表现 · 时刻清晰<br><span style="color:#6fe3c4">可操作</span></div></div>
 <div class="arrow">→</div>
 <div class="layer"><h3>② 可观测效果</h3><div class="k">亮边 / 阴影过渡宽度<br>留白面积 / 头部高度差<br>拖影方向 / 虚化边界<br><span style="color:#8fb7ff">能在画面上量</span></div></div>
 <div class="arrow">→</div>
 <div class="layer"><h3>③ 感受标签（vibe）</h3><div class="k">松弛感 / 氛围感 / 通透<br>故事感 / 高级感 / 生活感<br><span style="color:#f5b455">开放、必须绑帧</span></div></div>
</div>
<div class="note">风格是跨层配方（胶片感 = 颗粒 + 低饱和 + 高光柔），不是第三层的同义词。</div>

<h2>① 黑话 → 人话 → 判据（节选）</h2>
<table id="jar"><tr><th>黑话</th><th>类别/要素</th><th>人话</th><th>可验证判据</th></tr></table>
<div class="note" id="rej"></div>

<h2>② 一个真实拆解：<span id="exv"></span></h2>
<div class="card">
  <div class="q" id="exs"></div>
  <div class="row"><div class="l">人话</div><div id="exm"></div></div>
  <div class="row"><div class="l">可观测</div><div id="exf"></div></div>
  <div class="row"><div class="l">核</div><div id="exc"></div></div>
  <div class="row"><div class="l">验证</div><div id="ext"></div></div>
</div>

<h2>③ 四条防线</h2>
<div class="def">
 <div>无画面证据 → <b>pending</b></div>
 <div>技术特征不得直接推出情绪</div>
 <div>三元组不同必须拆，不许整齐</div>
 <div>风格名不得充当动作</div>
</div>
<div class="note" id="stat"></div>
</div>
<script>
const D=__DATA__;
document.getElementById('jar').innerHTML += D.terms.map(t=>`<tr><td>${t.term}</td><td>${t.category}/${t.element}</td><td>${t.plain}</td><td>${t.check}</td></tr>`).join('');
document.getElementById('rej').textContent='拒收：'+D.rejected.map(r=>r.term+'（'+r.why+'）').join('；');
document.getElementById('exv').textContent=D.ex.vibe||'';
document.getElementById('exs').textContent='原话：'+D.ex.s;
document.getElementById('exm').textContent=D.ex.meaning||'';
document.getElementById('exf').textContent=(D.ex.features||[]).join(' / ');
document.getElementById('exc').textContent=(D.ex.cores||[]).map(c=>`${c.action} → ${c.effect}`).join('；');
const t=D.ex.test||{};
document.getElementById('ext').textContent=`改「${t.variable||''}」，对照「${t.control||''}」，判定：${t.criterion||''}`;
document.getElementById('stat').textContent=`实测：含 vibe 词的摄影 claim ${D.total} 条，按五步拆解通过 ${D.ok} 条（程序校验：特征≥2 且无感受词、核≥2 三条齐全、有单变量判据）。`;
</script></body></html>"""


if __name__ == "__main__":
    main()
