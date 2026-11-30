import os
import sqlite3
import sys

db = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "yishi.db")
rid = sys.argv[1] if len(sys.argv) > 1 else None
conn = sqlite3.connect(db)
conn.row_factory = sqlite3.Row
if not rid:
    for r in conn.execute("SELECT id, title, status FROM resources ORDER BY created_at DESC"):
        print(r["id"], r["status"], (r["title"] or "")[:36])
else:
    conn.execute("DELETE FROM resources WHERE id=?", (rid,))
    conn.execute("DELETE FROM segments WHERE resource_id=?", (rid,))
    conn.execute("DELETE FROM knowledge WHERE resource_id=?", (rid,))
    conn.commit()
    print("removed", rid)
conn.close()
