import json
import sqlite3

ids = json.load(open("exp/fav_rids.json"))
c = sqlite3.connect("data/yishi.db")
c.row_factory = sqlite3.Row
q = ",".join("?" * len(ids))
rows = c.execute(f"""
  SELECT k.id,k.statement,k.level,k.scene_tags,k.uses,k.t,k.resource_id,r.title
  FROM knowledge k JOIN resources r ON r.id=k.resource_id
  WHERE k.resource_id IN ({q}) ORDER BY k.resource_id, k.t""", ids).fetchall()
for r in rows:
    print(f"{r['level'][:4]:<5} {r['resource_id'][-4:]} {r['t']:>6.1f}  {r['statement'][:52]}")
    print(f"      tags={r['scene_tags']} uses={r['uses']}")
print("---- variants among favlist")
rows2 = c.execute("""SELECT v.kind,v.score,v.why,a.statement sa,b.statement sb
 FROM claim_variants v JOIN knowledge a ON a.id=v.a JOIN knowledge b ON b.id=v.b
 ORDER BY v.score DESC LIMIT 12""").fetchall()
for r in rows2:
    print(f"{r['kind']:<5} {r['score']:.2f}  {r['sa'][:26]}  ||  {r['sb'][:26]}")
