"""个人意图召回：把「一句话的当下意图」翻译成有顺序的行动路径。

和 engine.recall 的区别：
  - engine.recall 在**树**上按枝/节点走，回答「该补哪一块」；
  - 这里在**claim** 上按场景/通用层走，回答「今天这件事，先记什么、再做什么」，
    并且每一步都能落到一条真实视频的某一秒。

排序规则（可解释，测试可断言）：
  场景命中 0.45 · 字面相近 0.35 · 风格匹配 0.15 · 质量分 0.05
  通用层不参与主排序，而是作为命中特化的「前置」被提到前面；掌握度越低越靠前。
"""

from __future__ import annotations

import json

from pipeline import stratify

MASTERY_SCORE = {"unknown": 0, "exposed": 20, "understood": 40,
                 "practicing": 60, "demonstrated": 80, "got": 80}


def parse_intent(query: str) -> dict:
    tags = stratify.scenes_of(query or "")
    groups: dict[str, list[str]] = {}
    for t in tags:
        groups.setdefault(t["group"], []).append(t["word"])
    return {"raw": query or "", "tags": [t["word"] for t in tags], "groups": groups,
            "scenes": [t["word"] for t in tags if t["group"] == "场地"],
            "styles": groups.get("风格", []),
            "subjects": groups.get("主体", []),
            "poses": groups.get("姿态", [])}


def _mastery(state: dict, node_id: str | None) -> int:
    if not node_id:
        return 0
    for n in (state or {}).get("nodes") or []:
        if n.get("id") == node_id:
            m = n.get("mastery")
            if isinstance(m, int):
                return m
            return MASTERY_SCORE.get(str(m), 0)
    return 0


def _evidence(row: dict) -> dict:
    rid = row.get("resource_id")
    frame = row.get("frame") or ""
    t = float(row.get("t") or 0)
    return {
        "rid": rid,
        "t": round(t, 2),
        "title": row.get("res_title") or row.get("seg_title") or "",
        "up": row.get("res_up") or "",
        "frame": f"/media/{rid}/{frame}" if rid and frame else "",
        "clip": f"/media/{rid}/clip.mp4" if rid else "",
        "bili": (row.get("res_url") or "") + (f"?t={int(t)}" if row.get("res_url") else ""),
    }


def _variant_rows(rows: list[dict], variants: dict[str, list[dict]] | None) -> dict[str, list[dict]]:
    if variants is not None:
        return variants
    try:
        import store
        by_id = {r["id"]: r for r in rows}
        out: dict[str, list[dict]] = {}
        for v in store.variants_all(400):
            a, b = by_id.get(v["a"]), by_id.get(v["b"])
            if not a or not b:
                continue
            out.setdefault(v["a"], []).append(
                {"id": b["id"], "kind": v["kind"], "score": v["score"], "why": v["why"],
                 "statement": b["statement"], "rid": b.get("resource_id"), "t": b.get("t")})
            out.setdefault(v["b"], []).append(
                {"id": a["id"], "kind": v["kind"], "score": v["score"], "why": v["why"],
                 "statement": a["statement"], "rid": a.get("resource_id"), "t": a.get("t")})
        return out
    except Exception:
        return {}


def recall_intent(state: dict, query: str, rows: list[dict] | None = None,
                  variants: dict[str, list[dict]] | None = None,
                  limit: int = 8) -> dict:
    if rows is None:
        import store
        rows = store.knowledge_all()
    rows = [r for r in rows if (r.get("level") or "") != "noise"]
    intent = parse_intent(query)
    q = query or ""
    vmap = _variant_rows(rows, variants)

    scored = []
    for r in rows:
        text = " ".join([r.get("statement") or "", r.get("name") or "",
                         " ".join(r.get("keywords") or [])])
        tags = r.get("scene_tags") or [t["word"] for t in stratify.scenes_of(text)]
        scene_hits = [w for w in intent["tags"] if w in tags]
        scene_ratio = len(scene_hits) / max(1, len(intent["tags"])) if intent["tags"] else 0.0
        sim = stratify.similarity(q, r.get("statement") or "")
        style_hit = 1.0 if any(s in text for s in intent["styles"]) else 0.0
        quality = float(r.get("res_quality") or r.get("quality") or 0.0)
        score = 0.55 * scene_ratio + 0.25 * min(1.0, sim * 2.2) + 0.10 * style_hit \
            + 0.10 * min(1.0, quality)
        scored.append({"row": r, "score": round(score, 3), "scene_hits": scene_hits,
                       "sim": sim, "level": r.get("level") or "foundation"})

    scenario = [s for s in scored if s["level"] == "scenario" and s["score"] > 0.12]
    foundation = [s for s in scored if s["level"] == "foundation"]
    scenario.sort(key=lambda s: -s["score"])
    # 直接命中的通用层：场景标签命中，或说法就贴着这句话
    direct_f = sorted([s for s in foundation
                       if (s["scene_hits"] or s["sim"] >= 0.25) and s["score"] > 0.2],
                      key=lambda s: -s["score"])
    f_by_id = {s["row"]["id"]: s for s in foundation}

    found_steps, sc_steps, seen, gaps = [], [], set(), []
    for s in scenario[:limit]:
        row = s["row"]
        uses = row.get("uses") or []
        for uid in uses:
            f = f_by_id.get(uid)
            if not f or uid in seen:
                continue
            m = _mastery(state, f["row"].get("node_id"))
            if m >= 60:
                continue
            seen.add(uid)
            found_steps.append({
                "kind": "foundation", "id": uid, "statement": f["row"]["statement"],
                "why": f"先补地基：{row['statement'][:18]}…依赖这条（掌握度 {m}）",
                "score": round(f["score"], 3), "mastery": m,
                "scene_tags": f["row"].get("scene_tags") or [],
                "evidence": _evidence(f["row"]), "variants": vmap.get(uid, [])[:2],
            })
        if uses and not any(u in f_by_id for u in uses):
            gaps.append({"need": "通用层缺失",
                         "why": f"「{row['statement'][:20]}」依赖的通用规律不在库里，你只收藏了做法"})
        sc_steps.append({
            "kind": "scenario", "id": row["id"], "statement": row["statement"],
            "why": ("场景命中：" + "、".join(s["scene_hits"]) if s["scene_hits"]
                    else ("说法相近：" + f"{s['sim']:.2f}")),
            "score": s["score"], "mastery": _mastery(state, row.get("node_id")),
            "scene_tags": row.get("scene_tags") or [],
            "evidence": _evidence(row), "variants": vmap.get(row["id"], [])[:2],
        })
    # 通用层统一前置：掌握度越低越靠前，"先记规律，再看做法"
    found_steps.sort(key=lambda x: (x["mastery"], -x["score"]))
    direct_steps = []
    for s in direct_f[:2]:
        r = s["row"]
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        direct_steps.append({
            "kind": "foundation", "id": r["id"], "statement": r["statement"],
            "why": f"这句话本身就在讲这件事的规律（相近度 {s['sim']:.2f}）",
            "score": s["score"], "mastery": _mastery(state, r.get("node_id")),
            "scene_tags": r.get("scene_tags") or [],
            "evidence": _evidence(r), "variants": vmap.get(r["id"], [])[:2]})
    steps = found_steps + direct_steps + sc_steps

    if not scenario:
        for s in sorted(scored, key=lambda x: -x["score"])[:3]:
            r = s["row"]
            steps.append({"kind": r.get("level") or "foundation", "id": r["id"],
                          "statement": r["statement"], "why": f"没有场景命中，按相近度 {s['sim']:.2f}",
                          "score": s["score"], "mastery": _mastery(state, r.get("node_id")),
                          "scene_tags": r.get("scene_tags") or [],
                          "evidence": _evidence(r), "variants": vmap.get(r["id"], [])[:2]})
        gaps.append({"need": "场景未命中",
                     "why": "这批收藏里没有和这句话直接对应的场景，先给你最接近的几条"})

    return {"ok": True, "intent": intent, "steps": steps[:limit + 4],
            "gaps": gaps, "stats": {"rows": len(rows), "scenario_hits": len(scenario),
                                    "foundation": len(foundation)}}
