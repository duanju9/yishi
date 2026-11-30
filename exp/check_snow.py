import json
import sqlite3

d = json.load(open("data/core_groups.json", encoding="utf-8"))
grouped = set()
for g in d["items"]:
    for c in g["claims"]:
        grouped.add(c["id"])
        if "雪山" in c["statement"]:
            print(g["core_id"], g["action"], "->", g["effect"], "|", c["statement"][:60])

print("--- 未入组但含雪山/倍镜：")
conn = sqlite3.connect("data/yishi.db")
conn.row_factory = sqlite3.Row
for r in conn.execute("select id, statement from knowledge where level!='noise'"):
    s = r["statement"] or ""
    if r["id"] not in grouped and ("雪山" in s or "三倍" in s or "两倍" in s):
        print("  ", s[:62])
