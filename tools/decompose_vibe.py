"""vibe 细化 v3：按「参照帧 → 具体感受 → 可观测特征 → 核三元组 → 单变量验证」拆。

采纳 Codex 评审：vibe 不设封闭清单，必须绑定参考帧与个人解释；风格是跨层配方；
技术特征不得直接推出情绪；无画面证据的标 pending。

产物 data/vibe_decompose.json，只标注不写库。
"""
from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import store  # noqa: E402
from pipeline import llm  # noqa: E402

OUT = os.path.join(ROOT, "data", "vibe_decompose.json")
VIBES = ["松弛感", "氛围感", "通透", "故事感", "高级感", "生活感", "生命力", "情绪"]
FEEL = ["感觉", "氛围", "自然", "高级", "质感", "美感", "好看", "舒服", "意境"]
PHOTO = re.compile(r"(摄影|拍照|人像|姿势|摆姿|机位|构图|显瘦|美姿|出片|拍照技巧)")

SYS = """你在把一条「感受型」摄影断言拆成可执行、可验证的子断言。只输出 JSON。

禁止换说法：每一层都要落到"看得见"或"可操作"。

字段：
- vibe_meaning：≤30 字，写清这条到底让人看到什么，不是复述原句；不许只写"很氛围"这种空话
- features：3 条可在照片/视频上指出的特征（位置/明暗/颜色/形状/遮挡/清晰度），每条 ≤14 字，
  不许出现：感觉/氛围/自然/高级/质感/美感/好看
- cores：2–3 条，每条 {"action":"动词开头≤14字","effect":"直接效果≤14字","condition":"成立条件≤16字"}
- test：单变量对照 {"variable":"改哪个变量","control":"对照怎么拍","criterion":"怎么判定通过"}
- jargon：这条里用到的行业黑话（没有就空数组）

原文没说的不要补；拿不准的字段给空字符串。
输出：{"vibe_meaning":"","features":["","",""],"cores":[{"action":"","effect":"","condition":""}],"test":{"variable":"","control":"","criterion":""},"jargon":[]}
"""


def pick() -> list[dict]:
    rows = [r for r in store.knowledge_all()
            if r["level"] != "noise" and PHOTO.search(r.get("res_title") or "")]
    keys = {"松弛感": ["松弛", "不费力", "放松", "不僵硬"],
            "氛围感": ["氛围", "气氛"],
            "通透": ["通透", "不灰", "发灰"],
            "故事感": ["故事", "叙事"],
            "高级感": ["高级", "克制", "质感"],
            "生活感": ["生活感", "日常", "随手"],
            "生命力": ["生命力", "生动", "活力"],
            "情绪": ["情绪", "表情", "眼神"]}
    out = []
    for r in rows:
        s = r["statement"] or ""
        for v in VIBES:
            if any(w in s for w in keys[v]):
                out.append({"claim_id": r["id"], "rid": r["resource_id"], "t": r["t"],
                            "frame": r.get("frame") or "", "statement": s,
                            "vibe_hint": v, "title": r.get("res_title")})
                break
    return out


def one(p: dict) -> dict:
    body = (f"断言：{p['statement']}\n视频标题：{p.get('title') or ''}\n"
            f"可能属于：{p['vibe_hint']}\n严格输出 JSON。")
    try:
        txt = llm.chat([{"role": "system", "content": SYS},
                        {"role": "user", "content": body}], json_mode=True,
                       max_tokens=600, temperature=0)
        m = re.search(r"\{.*\}", txt, re.S)
        d = json.loads(m.group(0)) if m else {}
    except Exception as exc:  # noqa: BLE001
        d = {"error": f"{type(exc).__name__}: {exc}"[:100]}
    return {**p, **d}


def check(o: dict) -> tuple[bool, list[str]]:
    why = []
    vm = o.get("vibe_meaning") or ""
    if not vm or len(vm) > 34:
        why.append("vibe_meaning 缺失/过长")
    feats = o.get("features") or []
    if len(feats) < 2:
        why.append("features <2")
    if any(any(w in f for w in FEEL) for f in feats):
        why.append("features 含感受词")
    cores = o.get("cores") or []
    if len([c for c in cores if c.get("action") and c.get("effect") and c.get("condition")]) < 2:
        why.append("cores 不足 2 条或字段不全")
    t = o.get("test") or {}
    if not (t.get("variable") and t.get("criterion")):
        why.append("test 缺变量或判据")
    if o.get("error"):
        why.append("调用失败")
    return (not why), why


def main() -> int:
    picked = pick()
    print(f"含 vibe 词的摄影 claim：{len(picked)} 条")
    with ThreadPoolExecutor(max_workers=5) as ex:
        items = list(ex.map(one, picked))
    for o in items:
        o["reference"] = {"rid": o["rid"], "t": o["t"], "frame": o.get("frame") or ""}
        o["status"] = "candidate"
        o["pass"], o["why"] = check(o)
        if not o["pass"]:
            o["status"] = "pending"
    json.dump({"generated_at": store.now(), "schema": 3, "items": items},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ok = sum(1 for o in items if o["pass"])
    print(f"通过：{ok}/{len(items)} → {OUT}")
    for o in items:
        tag = "✓" if o["pass"] else "✗"
        print(f"  {tag} [{o['vibe_hint']}] {o['statement'][:30]}")
        if o["pass"]:
            print(f"      {o['vibe_meaning']}")
            print(f"      特征：{' / '.join(o['features'][:3])}")
            print(f"      核：{[(c['action'], c['condition']) for c in o['cores'][:2]]}")
            print(f"      验证：{o['test'].get('variable')} → {o['test'].get('criterion')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
