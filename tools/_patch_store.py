"""给 segments 加 storyboard 列（幂等），并支持写入。"""

import re

p = "app/store.py"
s = open(p, encoding="utf-8").read()

# 1) 建表语句加上新列
s = s.replace(
    "  keywords TEXT, frame TEXT\n);",
    "  keywords TEXT, frame TEXT, storyboard TEXT\n);", 1)

# 2) 迁移：老库补列
anchor = "def segments_of(rid: str) -> list[dict]:"
mig = '''def _ensure_segment_columns() -> None:
    """老库补列：segments.storyboard。"""
    with connect() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(segments)").fetchall()}
        if cols and "storyboard" not in cols:
            conn.execute("ALTER TABLE segments ADD COLUMN storyboard TEXT")


'''
if "_ensure_segment_columns" not in s:
    s = s.replace(anchor, mig + anchor, 1)

# 3) add_segment 支持 storyboard
old_sig = '''def add_segment(res: str, idx: int, title: str, start: float, end: float,
                summary: str, text: str, keywords: list[str], frame: str | None) -> str:
    sid = new_id("seg")
    with connect() as conn:
        conn.execute(
            """INSERT INTO segments(id,resource_id,idx,title,start,end,summary,text,keywords,frame)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (sid, res, idx, title, start, end, summary, text,
             json.dumps(keywords, ensure_ascii=False), frame))
    return sid'''
new_sig = '''def add_segment(res: str, idx: int, title: str, start: float, end: float,
                summary: str, text: str, keywords: list[str], frame: str | None,
                storyboard: str | None = None) -> str:
    sid = new_id("seg")
    with connect() as conn:
        conn.execute(
            """INSERT INTO segments(id,resource_id,idx,title,start,end,summary,text,keywords,frame,storyboard)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (sid, res, idx, title, start, end, summary, text,
             json.dumps(keywords, ensure_ascii=False), frame, storyboard))
    return sid'''
assert old_sig in s
s = s.replace(old_sig, new_sig, 1)

# 4) 启动时确保列存在
if "_ensure_segment_columns()" not in s.split("def segments_of")[0]:
    s = s.replace("def segments_of", "_ensure_segment_columns()\n\n\ndef segments_of", 1)

open(p, "w", encoding="utf-8", newline="").write(s)
import ast
ast.parse(s)
print("store.py 更新完成")
