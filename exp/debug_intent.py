import sys

sys.path.insert(0, "app")
import engine
import intent
import store

state = engine.load_state()
rows = store.knowledge_all()
q = "明天下午去咖啡店，想给朋友拍几张松弛自然的人像"
i = intent.parse_intent(q)
print("intent", i["tags"])
sc = [r for r in rows if r["level"] == "scenario"]
print("scenario rows", len(sc))
for r in sc:
    hits = [w for w in i["tags"] if w in (r["scene_tags"] or [])]
    if hits or "咖啡" in r["statement"]:
        print("  HIT", hits, r["scene_tags"], r["statement"][:40], "uses", r["uses"])
out = intent.recall_intent(state, q, rows)
for s in out["steps"][:6]:
    print(s["kind"], round(s["score"], 3), s["statement"][:40], "| why:", s["why"][:40])
