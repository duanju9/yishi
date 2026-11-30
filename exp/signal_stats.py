import sqlite3
from collections import Counter

c = sqlite3.connect("data/yishi.db")
c.row_factory = sqlite3.Row
print("knowledge", c.execute("select count(*) from knowledge").fetchone()[0])
print("evidence", c.execute("select count(*) from evidence").fetchone()[0])
print("evidence kinds", [dict(r) for r in c.execute(
    "select kind, count(*) n from evidence group by kind").fetchall()])
print("mastery", [dict(r) for r in c.execute(
    "select mastery, count(*) n from knowledge group by mastery").fetchall()])
print("levels", [dict(r) for r in c.execute(
    "select level, count(*) n from knowledge group by level").fetchall()])
print("resources by month", [dict(r) for r in c.execute(
    "select substr(created_at,1,7) m, count(*) n from resources group by m order by m").fetchall()])
print("tags top", Counter(t for r in c.execute(
    "select scene_tags from knowledge where level!='noise'") for t in
    __import__("json").loads(r["scene_tags"] or "[]")).most_common(18))
