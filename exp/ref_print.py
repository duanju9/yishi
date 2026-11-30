import json

d = json.load(open("docs/research/reference-repos.json", encoding="utf-8"))
for k, v in sorted(d["items"].items(), key=lambda kv: -kv[1]["stars"]):
    print(f"{v['stars']:>7} {v['score']:.2f} {v['license']:<13} {v['pushed_at']} {k}")
print("missing:", ", ".join(sorted({r.split("/")[-1] for r, _ in d.get("failed") or []})))
