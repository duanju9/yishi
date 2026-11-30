"""接口契约测试（对着正在跑的服务）。

服务没起就整体 skip，不让 CI 因为环境挂掉。
"""

import json
import urllib.request

import pytest

BASE = "http://127.0.0.1:8902"


def _get(path, timeout=10):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "yishi-test"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode()


def _post(path, body, timeout=20):
    req = urllib.request.Request(BASE + path, data=json.dumps(body, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode())


@pytest.fixture(scope="module", autouse=True)
def server_up():
    try:
        _get("/api/state", timeout=4)
    except Exception:
        pytest.skip("本地服务没起，跳过接口测试")


def test_state_shape():
    code, body = _get("/api/state")
    st = json.loads(body)
    assert code == 200
    assert isinstance(st["nodes"], list) and st["nodes"]
    assert isinstance(st["branches"], list) and st["branches"]
    assert all("id" in n and "title" in n for n in st["nodes"][:5])


def test_recall_returns_steps_with_source():
    code, out = _post("/api/recall", {"query": "明天去咖啡店拍几张人像"})
    assert code == 200 and out.get("steps")
    step = out["steps"][0]
    for key in ("move", "nodeTitle", "source"):
        assert key in step, f"检索结果缺字段 {key}"
    assert "url" in step["source"]


def test_recall_cross_domain_via_core():
    """跨领域提问能命中：运维故障 → 职场值班的通知方法。"""
    _code, out = _post("/api/recall", {"query": "线上系统故障了，怎么通知客户才不会漏"})
    titles = [s["nodeTitle"] for s in out["steps"]]
    assert any("通知" in t or "上报" in t or "复述" in t for t in titles), titles


def test_reminders_shape():
    code, body = _get("/api/reminders")
    d = json.loads(body)
    assert code == 200 and isinstance(d["due"], list)
    for item in d["due"][:3]:
        assert {"nodeId", "title", "kind"} <= set(item)


def test_calendar_serves_ics():
    req = urllib.request.Request(BASE + "/api/calendar.ics")
    with urllib.request.urlopen(req, timeout=10) as r:
        assert r.status == 200
        assert "text/calendar" in r.headers.get("Content-Type", "")
        body = r.read().decode()
    assert body.startswith("BEGIN:VCALENDAR")


def test_resources_list_and_detail():
    _code, body = _get("/api/resources")
    items = json.loads(body)["items"]
    assert items, "资源列表为空"
    rid = items[0]["id"]
    _code, detail = _get(f"/api/resources/{rid}")
    d = json.loads(detail)
    assert d["resource"]["id"] == rid
    assert isinstance(d["segments"], list)


def test_segments_expose_storyboard_key():
    """分镜列必须出现在接口返回里（没有图时是 None）。"""
    _code, body = _get("/api/resources")
    for it in json.loads(body)["items"][:5]:
        _c, detail = _get(f"/api/resources/{it['id']}")
        segs = json.loads(detail)["segments"]
        if segs:
            assert "storyboard" in segs[0]
            return
    pytest.skip("没有带章节的资源")


def test_commitment_rejects_unknown_node():
    code, out = _post("/api/commitment", {"nodeId": "n_not_exist", "agree": "yes"})
    assert code == 200
    assert out.get("ok") is False


def test_review_rejects_uncommitted_node():
    code, out = _post("/api/review", {"nodeId": "n_not_exist", "remembered": True})
    assert code == 200
    assert out.get("ok") is False
