"""SQLite 持久化：资源 / 章节 / 知识 / 关系 / 证据 / 事件。

树的状态仍沿用 engine 的 state 结构，存在 kv 表里，避免两套真相。
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB_PATH = os.path.join(DATA, "yishi.db")
RES_DIR = os.path.join(DATA, "resources")

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);

CREATE TABLE IF NOT EXISTS resources (
  id TEXT PRIMARY KEY, bvid TEXT, page INTEGER, cid INTEGER,
  title TEXT, up TEXT, cover TEXT, duration INTEGER, part TEXT, url TEXT,
  status TEXT DEFAULT 'queued', stage TEXT DEFAULT '', progress INTEGER DEFAULT 0,
  error TEXT, transcript_source TEXT, has_video INTEGER DEFAULT 0,
  chapters INTEGER DEFAULT 0, knowledge INTEGER DEFAULT 0,
  analyzer TEXT DEFAULT 'rules', overview TEXT, tags TEXT,
  created_at TEXT, updated_at TEXT, meta TEXT
);

CREATE TABLE IF NOT EXISTS segments (
  id TEXT PRIMARY KEY, resource_id TEXT, idx INTEGER,
  title TEXT, start REAL, end REAL, summary TEXT, text TEXT,
  keywords TEXT, frame TEXT, storyboard TEXT
);

CREATE TABLE IF NOT EXISTS knowledge (
  id TEXT PRIMARY KEY, resource_id TEXT, segment_id TEXT,
  name TEXT, statement TEXT, kind TEXT, t REAL,
  keywords TEXT, domains TEXT, node_id TEXT,
  mastery TEXT DEFAULT 'unknown', activation TEXT DEFAULT 'active',
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS relations (
  id TEXT PRIMARY KEY, src TEXT, dst TEXT, type TEXT, weight REAL, why TEXT, created_at TEXT
);

CREATE TABLE IF NOT EXISTS evidence (
  id TEXT PRIMARY KEY, knowledge_id TEXT, kind TEXT, note TEXT, created_at TEXT
);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, type TEXT, text TEXT, payload TEXT
);

CREATE TABLE IF NOT EXISTS claim_variants (
  id TEXT PRIMARY KEY, a TEXT, b TEXT, kind TEXT, score REAL, why TEXT, created_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_seg_res ON segments(resource_id, idx);
CREATE INDEX IF NOT EXISTS idx_k_res ON knowledge(resource_id);
CREATE INDEX IF NOT EXISTS idx_k_node ON knowledge(node_id);
"""


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def connect() -> sqlite3.Connection:
    os.makedirs(DATA, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    for col, ddl in (("analyzer", "ALTER TABLE resources ADD COLUMN analyzer TEXT DEFAULT 'rules'"),
                     ("overview", "ALTER TABLE resources ADD COLUMN overview TEXT"),
                     ("tags", "ALTER TABLE resources ADD COLUMN tags TEXT"),
                     ("added", "ALTER TABLE resources ADD COLUMN added INTEGER DEFAULT 0"),
                     ("merged", "ALTER TABLE resources ADD COLUMN merged INTEGER DEFAULT 0"),
                     ("conflicts", "ALTER TABLE resources ADD COLUMN conflicts INTEGER DEFAULT 0"),
                     ("quality", "ALTER TABLE resources ADD COLUMN quality REAL DEFAULT 0")):
        try:
            conn.execute(ddl)
        except sqlite3.OperationalError:
            pass
    for col, ddl in (("level", "ALTER TABLE knowledge ADD COLUMN level TEXT DEFAULT 'foundation'"),
                     ("scene_tags", "ALTER TABLE knowledge ADD COLUMN scene_tags TEXT"),
                     ("uses", "ALTER TABLE knowledge ADD COLUMN uses TEXT"),
                     ("variant_of", "ALTER TABLE knowledge ADD COLUMN variant_of TEXT"),
                     ("confidence", "ALTER TABLE knowledge ADD COLUMN confidence REAL DEFAULT 0.5")):
        try:
            conn.execute(ddl)
        except sqlite3.OperationalError:
            pass
    return conn


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


# ---------------------------------------------------------------- kv / state
def get_kv(k: str, default=None):
    with connect() as conn:
        row = conn.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    if not row:
        return default
    try:
        return json.loads(row["v"])
    except Exception:
        return default


def set_kv(k: str, v) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                     (k, json.dumps(v, ensure_ascii=False)))


# ---------------------------------------------------------------- resources
def create_resource(info: dict, page: int) -> str:
    rid = new_id("res")
    with connect() as conn:
        conn.execute(
            """INSERT INTO resources(id,bvid,page,cid,title,up,cover,duration,part,url,
                 status,created_at,updated_at,meta)
               VALUES(?,?,?,?,?,?,?,?,?,?,'queued',?,?,?)""",
            (rid, info["bvid"], page, info.get("cid"), info.get("title"), info.get("up"),
             info.get("cover"), info.get("duration"), info.get("part"), info.get("url"),
             now(), now(), json.dumps(info, ensure_ascii=False)))
    os.makedirs(os.path.join(RES_DIR, rid, "frames"), exist_ok=True)
    return rid


def update_resource(rid: str, **fields) -> None:
    if not fields:
        return
    fields["updated_at"] = now()
    keys = ", ".join(f"{k}=?" for k in fields)
    with connect() as conn:
        conn.execute(f"UPDATE resources SET {keys} WHERE id=?", (*fields.values(), rid))


def get_resource(rid: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM resources WHERE id=?", (rid,)).fetchone()
    return dict(row) if row else None


def list_resources() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM resources ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def find_resource(bvid: str, page: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM resources WHERE bvid=? AND page=?", (bvid, page)).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------- segments
def add_segment(res: str, idx: int, title: str, start: float, end: float,
                summary: str, text: str, keywords: list[str], frame: str | None,
                storyboard: str | None = None) -> str:
    sid = new_id("seg")
    with connect() as conn:
        conn.execute(
            """INSERT INTO segments(id,resource_id,idx,title,start,end,summary,text,keywords,frame,storyboard)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (sid, res, idx, title, start, end, summary, text,
             json.dumps(keywords, ensure_ascii=False), frame, storyboard))
    return sid


def _ensure_segment_columns() -> None:
    """老库补列：segments.storyboard。"""
    with connect() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(segments)").fetchall()}
        if cols and "storyboard" not in cols:
            conn.execute("ALTER TABLE segments ADD COLUMN storyboard TEXT")


def segments_of(rid: str) -> list[dict]:
    _ensure_segment_columns()
    with connect() as conn:
        rows = conn.execute("SELECT * FROM segments WHERE resource_id=? ORDER BY idx", (rid,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["keywords"] = json.loads(d.get("keywords") or "[]")
        out.append(d)
    return out


# ---------------------------------------------------------------- knowledge
def add_knowledge(res: str, seg: str | None, name: str, statement: str, kind: str,
                  t: float, keywords: list[str], domains: list[str], node_id: str | None) -> str:
    kid = new_id("kn")
    with connect() as conn:
        conn.execute(
            """INSERT INTO knowledge(id,resource_id,segment_id,name,statement,kind,t,
                 keywords,domains,node_id,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (kid, res, seg, name, statement, kind, t,
             json.dumps(keywords, ensure_ascii=False),
             json.dumps(domains, ensure_ascii=False), node_id, now()))
    return kid


def knowledge_of(rid: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM knowledge WHERE resource_id=? ORDER BY t", (rid,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["keywords"] = json.loads(d.get("keywords") or "[]")
        d["domains"] = json.loads(d.get("domains") or "[]")
        out.append(d)
    return out


def knowledge_by_node(node_id: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM knowledge WHERE node_id=?", (node_id,)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- 分层与变体
def set_strata(kid: str, level: str, scene_tags: list[str], uses: list[str],
               confidence: float = 0.5) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE knowledge SET level=?, scene_tags=?, uses=?, confidence=? WHERE id=?",
            (level, json.dumps(scene_tags, ensure_ascii=False),
             json.dumps(uses, ensure_ascii=False), confidence, kid))


def knowledge_all() -> list[dict]:
    """所有 claim + 它所在章节的帧/时间 + 资源标题，供意图召回一次取全。"""
    with connect() as conn:
        rows = conn.execute(
            """SELECT k.*, s.title AS seg_title, s.start AS seg_start, s.end AS seg_end,
                      s.frame AS frame, r.title AS res_title, r.up AS res_up,
                      r.url AS res_url, r.quality AS res_quality, r.bvid AS bvid,
                      r.page AS page
               FROM knowledge k
               LEFT JOIN segments s ON s.id = k.segment_id
               LEFT JOIN resources r ON r.id = k.resource_id
               ORDER BY k.t""").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        for f in ("keywords", "domains", "scene_tags", "uses"):
            try:
                d[f] = json.loads(d.get(f) or "[]")
            except Exception:
                d[f] = []
        d["level"] = d.get("level") or "foundation"
        out.append(d)
    return out


def clear_variants() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM claim_variants")


def add_variant(a: str, b: str, kind: str, score: float, why: str) -> str:
    vid = new_id("var")
    with connect() as conn:
        conn.execute(
            "INSERT INTO claim_variants(id,a,b,kind,score,why,created_at) VALUES(?,?,?,?,?,?,?)",
            (vid, a, b, kind, score, why, now()))
    return vid


def variants_of(kid: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM claim_variants WHERE a=? OR b=?",
                            (kid, kid)).fetchall()
    return [dict(r) for r in rows]


def variants_all(limit: int = 200) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM claim_variants ORDER BY score DESC LIMIT ?",
                            (limit,)).fetchall()
    return [dict(r) for r in rows]


def set_mastery(kid: str, mastery: str, note: str = "", kind: str = "auto") -> None:
    with connect() as conn:
        conn.execute("UPDATE knowledge SET mastery=? WHERE id=?", (mastery, kid))
        conn.execute("INSERT INTO evidence(id,knowledge_id,kind,note,created_at) VALUES(?,?,?,?,?)",
                     (new_id("ev"), kid, kind, note, now()))


def set_node(kid: str, node_id: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE knowledge SET node_id=? WHERE id=?", (node_id, kid))


# ---------------------------------------------------------------- relations / events
def add_relation(src: str, dst: str, rtype: str, weight: float, why: str) -> str:
    rid = new_id("rel")
    with connect() as conn:
        conn.execute("INSERT INTO relations(id,src,dst,type,weight,why,created_at) VALUES(?,?,?,?,?,?,?)",
                     (rid, src, dst, rtype, weight, why, now()))
    return rid


def relations_of(rid: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT r.*, k.name AS dst_name FROM relations r LEFT JOIN knowledge k ON k.id=r.src "
            "WHERE r.src=? OR r.dst=?", (rid, rid)).fetchall()
    return [dict(r) for r in rows]


def log(kind: str, text: str, payload: dict | None = None) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO events(ts,type,text,payload) VALUES(?,?,?,?)",
                     (now(), kind, text, json.dumps(payload or {}, ensure_ascii=False)))


def events(limit: int = 40) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def stats() -> dict:
    with connect() as conn:
        q = lambda s: conn.execute(s).fetchone()[0]  # noqa: E731
        return {
            "resources": q("SELECT COUNT(*) FROM resources"),
            "done": q("SELECT COUNT(*) FROM resources WHERE status='done'"),
            "segments": q("SELECT COUNT(*) FROM segments"),
            "knowledge": q("SELECT COUNT(*) FROM knowledge"),
            "relations": q("SELECT COUNT(*) FROM relations"),
            "evidence": q("SELECT COUNT(*) FROM evidence"),
            "minutes": round((q("SELECT COALESCE(SUM(end-start),0) FROM segments") or 0) / 60),
            "frames": len([f for r in list_resources() if r["status"] == "done"
                           for f in os.listdir(os.path.join(RES_DIR, r["id"], "frames"))
                           if f.endswith(".jpg")]) if os.path.isdir(RES_DIR) else 0,
        }
