"""存储层测试：章节表的新列、老库迁移幂等、知识单元读写。"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import store  # noqa: E402


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    monkeypatch.setattr(store, "DB_PATH", db)
    monkeypatch.setattr(store, "DATA", str(tmp_path))
    return db


def test_segment_accepts_storyboard(tmp_db):
    rid = store.create_resource({"title": "t", "bvid": "BV1", "url": "u", "up": "up",
                                 "duration": 60, "cover": ""}, 1)
    sid = store.add_segment(rid, 0, "章一", 0.0, 30.0, "摘要", "正文", ["kw"],
                            "frames/ch00.jpg", "frames/sb_00.jpg")
    segs = store.segments_of(rid)
    assert segs[0]["id"] == sid
    assert segs[0]["storyboard"] == "frames/sb_00.jpg"


def test_storyboard_is_nullable(tmp_db):
    rid = store.create_resource({"title": "t", "bvid": "BV2", "url": "u", "up": "up",
                                 "duration": 60, "cover": ""}, 1)
    store.add_segment(rid, 0, "章一", 0.0, 30.0, "", "", [], None)
    assert store.segments_of(rid)[0]["storyboard"] is None


def test_migration_is_idempotent(tmp_db):
    """老库补列跑两次不应报错。"""
    rid = store.create_resource({"title": "t", "bvid": "BV3", "url": "u", "up": "up",
                                 "duration": 60, "cover": ""}, 1)
    store.add_segment(rid, 0, "章", 0.0, 10.0, "", "", [], None)
    store._ensure_segment_columns()
    store._ensure_segment_columns()
    cols = {r[1] for r in store.connect().execute("PRAGMA table_info(segments)")}
    assert "storyboard" in cols


def test_knowledge_roundtrip(tmp_db):
    rid = store.create_resource({"title": "t", "bvid": "BV4", "url": "u", "up": "up",
                                 "duration": 60, "cover": ""}, 1)
    sid = store.add_segment(rid, 0, "章", 0.0, 10.0, "", "", [], None)
    kid = store.add_knowledge(rid, sid, "名字", "一条断言", "method", 3.5, ["kw"], ["域"], None)
    kn = store.knowledge_of(rid)
    assert kn[0]["id"] == kid
    assert kn[0]["statement"] == "一条断言"
    store.set_mastery(kid, "got", "手动")
    assert store.knowledge_of(rid)[0]["mastery"] == "got"


def test_events_logged(tmp_db):
    store.log("test", "发生了一件事", {"a": 1})
    ev = store.events(5)
    assert any(e["text"] == "发生了一件事" for e in ev)
