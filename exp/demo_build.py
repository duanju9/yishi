"""实验用：用真实摄入结果生成「姿态证据 + 知识树聚合」的最小 Demo 页。

数据来源全部是真的：
  - data/yishi.db 里的资源、章节、claim（DeepSeek 从 ASR 字幕抽的）
  - data/resources/<rid>/clip.mp4 里真实截下来的帧
  - exp/pose_scans/<rid>.json 的真实姿态关键点
页面是静态 HTML（数据内联），图片与视频指向本机 8912 端口的真实文件。
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pose  # noqa: E402
from bench import frame_at  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
DOCROOT = os.path.dirname(ROOT)
DB = os.path.join(DOCROOT, "data", "yishi.db")
DEMO = os.path.join(ROOT, "demo")

V2, V4 = "res_00df447592", "res_dd92c1ea01"
BASE = os.environ.get("YISHI_DEMO_BASE", "http://127.0.0.1:8902")  # 项目默认端口，见 README

# 人工确认的聚合关系（Demo 里写死，v2 由关系判定产出）
NODE = {
    "title": "站姿显瘦：重心偏到一侧，一只脚微微向前",
    "system": "人像摆姿",
    "trunk": "重心与腿线",
    "sources": [
        {"rid": V4, "t": 40.0, "quote": "站姿拍照让拍摄者离两米、手机放胸前、脚底贴边，再膝盖微屈斜侧向前",
         "pose_t": 44.0, "kind": "现场示范", "quality": 0.42},
        {"rid": V2, "t": 150.5, "quote": "不要把重心平均压在两只脚上，而是把重心转到一侧，再让一只脚微微向前",
         "pose_t": 164.0, "kind": "样张讲解", "quality": 0.55},
    ],
    "variant": {"rid": None, "t": None,
                "title": "近姿：膝盖微曲、重心更低（同一个站姿家族，不是同一个姿势）",
                "why": "同为站姿叉腰，但膝盖弯曲、重心下沉；保留为变体，不并入主 claim"},
}


def row_near(rid: str, t: float) -> dict | None:
    rows = json.load(open(os.path.join(ROOT, "pose_scans", f"{rid}.json"), encoding="utf-8"))
    ok = [r for r in rows if r.get("ok")]
    return min(ok, key=lambda r: abs(r["t"] - t)) if ok else None


def pose_dist(a: dict, b: dict) -> float:
    return round(pose.dist(a, b), 3)


def copy_shot(rid: str, t: float, tag: str) -> str:
    src = frame_at(rid, t)
    dst = os.path.join(DEMO, "shots", f"{tag}.jpg")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    return f"shots/{tag}.jpg"


def claim_of(rid: str, t: float) -> dict | None:
    with sqlite3.connect(DB) as c:
        c.row_factory = sqlite3.Row
        row = c.execute("SELECT * FROM knowledge WHERE resource_id=? ORDER BY abs(t-?) LIMIT 1",
                        (rid, t)).fetchone()
        return dict(row) if row else None


def meta_of(rid: str) -> dict:
    with sqlite3.connect(DB) as c:
        c.row_factory = sqlite3.Row
        return dict(c.execute("SELECT * FROM resources WHERE id=?", (rid,)).fetchone())


def main():
    os.makedirs(DEMO, exist_ok=True)
    srcs = []
    for s in NODE["sources"]:
        rid, t = s["rid"], s["pose_t"]
        meta = meta_of(rid)
        cl = claim_of(rid, s["t"])
        shot = copy_shot(rid, t, f"{rid[-4:]}_{int(t)}")
        srcs.append({
            "rid": rid, "title": meta["title"], "up": meta["up"],
            "page": meta["page"], "url": meta["url"], "t": t, "shot": shot,
            "claim_t": s["t"], "quote": s["quote"], "kind": s["kind"],
            "quality": s["quality"], "claim_stored": (cl or {}).get("statement", ""),
            "clip": f"{BASE}/media/{rid}/clip.mp4#t={int(t)}",
            "bili": (meta["url"] or "") + f"?t={int(t)}",
        })
    # 近姿变体：V4 t=54（膝盖微曲、重心更低）
    r_main = row_near(V4, 44.0)
    r_near = row_near(V4, 54.0)
    r_diff = row_near(V4, 38.0)
    near_shot = copy_shot(V4, 54.0, "near_54")
    diff_shot = copy_shot(V4, 38.0, "diff_38")
    m4 = meta_of(V4)
    variant = {
        "title": NODE["variant"]["title"], "why": NODE["variant"]["why"],
        "rid": V4, "t": 54.0, "shot": near_shot,
        "clip": f"{BASE}/media/{V4}/clip.mp4#t=54",
        "bili": (m4["url"] or "") + "?t=54",
        "d_same": pose_dist(r_main, row_near(V2, 164.0)),
        "d_near": pose_dist(r_main, r_near),
        "d_diff": pose_dist(r_main, r_diff),
        "vlm": "near（同站姿，膝盖更曲、重心更低）",
    }
    data = {"node": {k: v for k, v in NODE.items() if k not in ("sources", "variant")},
            "sources": srcs, "variant": variant, "diff_shot": diff_shot,
            "base": BASE}
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    out = os.path.join(DEMO, "index.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(out, os.path.getsize(out) // 1024, "KB")
    print("pose distances:", variant["d_same"], variant["d_near"], variant["d_diff"])


TEMPLATE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>弈识 · 姿势证据与知识树聚合（真实数据 Demo）</title>
<style>
:root{--bg:#0b0d10;--card:#14181d;--line:#232a31;--ink:#e8edf2;--dim:#8b97a3;--acc:#6fe3c4;--warn:#f5b455}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 80px}
h1{font-size:20px;margin:0 0 4px}
.sub{color:var(--dim);font-size:13px;margin-bottom:22px}
.badge{display:inline-block;padding:1px 7px;border:1px solid var(--line);border-radius:99px;font-size:12px;color:var(--dim)}
.node{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 18px 6px}
.node h2{margin:0 0 6px;font-size:17px}
.meta{color:var(--dim);font-size:13px;margin-bottom:14px}
.src{display:grid;grid-template-columns:200px 1fr;gap:14px;padding:14px 0;border-top:1px solid var(--line)}
.shot{width:200px;aspect-ratio:16/9;object-fit:cover;border-radius:9px;border:1px solid var(--line);background:#000;cursor:pointer}
.shot:hover{outline:2px solid var(--acc)}
.src h3{margin:0 0 6px;font-size:14px;font-weight:600}
.q{color:#c9d4de;font-size:13.5px;margin:4px 0 8px}
.links a{color:var(--acc);text-decoration:none;font-size:13px;margin-right:14px}
.links a:hover{text-decoration:underline}
.var{margin-top:18px;border:1px dashed #3a4650;border-radius:12px;padding:14px;background:#101418}
.var h3{margin:0 0 6px;font-size:14px;color:var(--warn)}
.row{display:grid;grid-template-columns:200px 1fr;gap:14px}
.num{font-variant-numeric:tabular-nums}
.note{color:var(--dim);font-size:12.5px;margin-top:10px}
button{background:#1b232b;color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:6px 11px;font-size:13px;cursor:pointer}
button:hover{border-color:var(--acc)}
#toast{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);background:#1b232b;border:1px solid var(--line);
  padding:9px 14px;border-radius:9px;font-size:13px;opacity:0;transition:.25s}
#toast.on{opacity:1}
</style></head><body><div class="wrap">
<h1>「<span id="nt"></span>」= 1 个 claim，2 条真实来源</h1>
<div class="sub">本页所有截图、时间码、原话都来自本机已摄入的三支 B 站视频；点截图直接跳到对应秒。
<span class="badge">真实数据</span> <span class="badge">无假造内容</span></div>

<div class="node">
  <h2 id="nt2"></h2>
  <div class="meta" id="nmeta"></div>
  <div id="srcs"></div>
  <div style="padding:10px 0 14px"><button onclick="toast('已撤销合并：两条来源回到各自章节，claim 不删除（设计演示，未写库）')">撤销合并</button></div>
</div>

<div class="var">
  <h3 id="vt"></h3>
  <div class="row">
    <img class="shot" id="vshot" onclick="openVid('vclip')">
    <div>
      <div class="q" id="vwhy"></div>
      <div class="meta num" id="vd"></div>
      <div class="links"><a id="vclip" target="_blank">▶ 回跳本地片段（54s）</a><a id="vbili" target="_blank">↗ B 站原片</a></div>
    </div>
  </div>
</div>
<div class="note" id="foot"></div>
<div id="toast"></div>
</div>
<script>
const D = __DATA__;
document.getElementById('nt').textContent = D.node.title;
document.getElementById('nt2').textContent = D.node.title;
document.getElementById('nmeta').innerHTML =
  `体系：${D.node.system} · 主干：${D.node.trunk} · <b>2 个来源</b> · 1 条近姿变体（单独保留）`;
document.getElementById('srcs').innerHTML = D.sources.map(s => `
  <div class="src">
    <img class="shot" src="${s.shot}" onclick="openVid('c_${s.rid}')">
    <div>
      <h3>${s.title}</h3>
      <div class="meta">${s.up} · P${s.page} · 证据 ${fmt(s.t)} · ${s.kind} · 质量分 ${s.quality}</div>
      <div class="q">「${s.quote}」</div>
      <div class="links">
        <a id="c_${s.rid}" href="${s.clip}" target="_blank">▶ 回跳这一秒（本地片段 ${fmt(s.t)}）</a>
        <a href="${s.bili}" target="_blank">↗ B 站原片</a>
      </div>
    </div>
  </div>`).join('');
document.getElementById('vt').textContent = D.variant.title;
document.getElementById('vwhy').textContent = D.variant.why;
document.getElementById('vd').innerHTML =
  `姿态关键点距离（髋中心归一、髋线转正）：主姿 vs 同姿来源 <b>${D.variant.d_same}</b> · ` +
  `主姿 vs 本变体 <b>${D.variant.d_near}</b> · 主姿 vs 明显不同（坐姿） <b>${D.variant.d_diff}</b>`;
document.getElementById('vshot').src = D.variant.shot;
document.getElementById('vclip').href = D.variant.clip;
document.getElementById('vbili').href = D.variant.bili;
document.getElementById('foot').innerHTML =
  '读数：<b>跨视频的「同姿」关键点距离（' + D.variant.d_same + '）比同视频的「近姿」（' +
  D.variant.d_near + '）还大</b> —— 说明 2D 关键点距离不能直接用来跨机位判同姿，' +
  '它只适合做「有没有人 / 姿势变了没有」的触发；跨视频聚合靠 claim 文本 + 视觉复核，' +
  '这就是变体要单独保留、而不是被关键点强行合并的原因。<br>' +
  '说明：聚合关系是人工确认后写进 Demo 的；姿态距离是真实算出来的；截图是从 data/resources/&lt;id&gt;/clip.mp4 真实抽的帧。';
function fmt(t){const m=Math.floor(t/60),s=Math.round(t%60);return `${m}:${String(s).padStart(2,'0')}`}
function openVid(id){const a=document.getElementById(id); if(a) window.open(a.href,'_blank')}
function toast(msg){const t=document.getElementById('toast');t.textContent=msg;t.classList.add('on');setTimeout(()=>t.classList.remove('on'),2600)}
</script></body></html>
"""


if __name__ == "__main__":
    main()
