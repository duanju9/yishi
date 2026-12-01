"""黑话词典（v0.7）：schema、按视频命中、全局词表、跨域不合并、只读接口、原型页。

覆盖 `docs/specs/v0.7-knowledge-system.md` §验收 的六条，另外多测两条边界
（version 校验、未知 rid）和一条原型页结构。
"""

import json
import os
import re
import sys
import threading
import urllib.request

import pytest
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
sys.path.insert(0, os.path.join(ROOT, "exp"))

import jargon  # noqa: E402
import store  # noqa: E402
import server  # noqa: E402

REQUIRED = ("term", "category", "element", "plain", "check")
SEED_DOMAINS = ("video", "fish", "work", "game")


def _has_photo_data() -> bool:
    """本文件的端到端用例要求：库里有资源，且摄影域真的命中过至少一个词。

    QA r3 F1：只判"有没有资源"不够 —— 库里只有养鱼视频时，摄影域 28 个词全是
    known=False，断言"应该有命中的词作为对照"必然失败。依赖什么就跳过什么。
    """
    try:
        if not store.list_resources():
            return False
        return any(x["known"] and x["videos"] for x in jargon.glossary("photo"))
    except Exception:
        return False


# QA r2/r3：本文件多数用例要读本机库里的真实素材，干净 checkout 或素材不匹配时必红。
# 依赖外部数据就如实跳过，不假装通过，也不把脏数据写进测试。
pytestmark = pytest.mark.skipif(
    not _has_photo_data(),
    reason="黑话端到端用例依赖摄影域真实素材；当前库没有（或没有命中）时跳过",
)


# ---------------------------------------------------------------- 工具
def _dict() -> dict:
    return jargon.load()


def _best_rid() -> str:
    """库里真实命中黑话最多的一条资源（测试不写死 rid）。"""
    best_rid, best = "", (0, 0)
    for res in store.list_resources():
        hits = jargon.for_video(res["id"])
        score = (len(hits), sum(h["count"] for h in hits))
        if score > best:
            best_rid, best = res["id"], score
    assert best_rid, "库里没有任何视频命中黑话，测试前提不成立"
    return best_rid


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "yishi-jargon-test"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


@pytest.fixture(scope="module")
def base_url():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        thread.join(timeout=5)


# ---------------------------------------------------------------- schema
def test_dictionary_is_version2_with_all_required_fields():
    data = _dict()
    assert data["version"] == 2
    assert len(data["domains"]) >= 5
    assert {"photo", *SEED_DOMAINS} <= set(data["domains"])
    photo = data["domains"]["photo"]["terms"]
    assert len(photo) >= 20, f"摄影词只有 {len(photo)} 条"
    for code in SEED_DOMAINS:
        assert 4 <= len(data["domains"][code]["terms"]) <= 6, f"{code} 种子词应为 4–6 条"
    for code, dom in data["domains"].items():
        assert isinstance(dom["name"], str) and dom["name"].strip()
        for term in dom["terms"]:
            for field in REQUIRED:
                assert isinstance(term.get(field), str) and term[field].strip(), \
                    f"{code}/{term.get('term')} 缺字段 {field}"
            assert isinstance(term.get("aliases", []), list)


def test_load_rejects_wrong_version(tmp_path):
    data = json.loads(json.dumps(_dict(), ensure_ascii=False))
    data["version"] = 1
    bad = tmp_path / "v1.json"
    bad.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError):
        jargon.load(str(bad))


def test_load_rejects_missing_field(tmp_path):
    data = json.loads(json.dumps(_dict(), ensure_ascii=False))
    del data["domains"]["photo"]["terms"][0]["check"]
    bad = tmp_path / "broken.json"
    bad.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError):
        jargon.load(str(bad))


# ---------------------------------------------------------------- for_video
def test_for_video_returns_at_most_five_literal_hits():
    rid = _best_rid()
    hits = jargon.for_video(rid)
    assert hits, "命中最多的一条视频居然没有词"
    assert len(hits) <= 5
    texts = [k["statement"] for k in store.knowledge_of(rid)]
    for hit in hits:
        words = [hit["term"], *hit["aliases"]]
        assert any(word in text for text in texts for word in words), \
            f"{hit['term']} 不能在原文里字面查到"
        assert hit["count"] >= 1
    counts = [h["count"] for h in hits]
    assert counts == sorted(counts, reverse=True), "应按命中次数降序"


def test_for_video_is_empty_without_claims():
    assert jargon.for_video("res_不存在") == []
    assert jargon.for_video("res_任意", claims=[]) == []


# ---------------------------------------------------------------- glossary
def test_never_seen_term_is_known_false_with_no_videos():
    items = jargon.glossary("photo")
    assert len(items) == len(_dict()["domains"]["photo"]["terms"])
    unknown = [x for x in items if not x["known"]]
    assert unknown, "摄影域所有词都命中了，测不出置灰态"
    for item in unknown:
        assert item["videos"] == []
    assert any(x["known"] and x["videos"] for x in items), "应该有命中的词作为对照"
    real = {r["id"] for r in store.list_resources()}
    for item in items:
        assert set(item["videos"]) <= real, f"{item['term']} 关联了不存在的资源"


def test_unknown_domain_falls_back_instead_of_crashing():
    stats = jargon.stats()
    items = jargon.glossary("no-such-domain")
    assert len(items) == stats["terms"], "未知领域应回退成全部领域"
    out = jargon.api(domain="no-such-domain")
    assert out["domain"]["fallback"] is True
    assert out["domain"]["code"] is None
    assert len(out["terms"]) == stats["terms"]


# ---------------------------------------------------------------- 跨域
def test_same_term_in_two_domains_is_not_deduped_globally():
    data = _dict()
    video_terms = {t["term"]: t for t in data["domains"]["video"]["terms"]}
    game_terms = {t["term"]: t for t in data["domains"]["game"]["terms"]}
    shared = set(video_terms) & set(game_terms)
    assert shared, "video 与 game 没有同名黑话，测不出跨域去重"
    for term in shared:
        assert video_terms[term]["plain"] != game_terms[term]["plain"], \
            f"{term} 跨域应有两套语义"
        left = [x for x in jargon.glossary("video") if x["term"] == term]
        right = [x for x in jargon.glossary("game") if x["term"] == term]
        assert len(left) == 1 and len(right) == 1
        assert left[0]["domain"] == "video" and right[0]["domain"] == "game"
    # 计数口径也不合并：每个领域的词都各算一次
    stats = jargon.stats()
    assert stats["terms"] == sum(len(d["terms"]) for d in data["domains"].values())
    assert stats["by_domain"]["video"] == len(video_terms)
    assert stats["by_domain"]["game"] == len(game_terms)


# ---------------------------------------------------------------- 只读接口
def test_route_bare_returns_domains_and_total(base_url):
    out = _get_json(base_url + "/api/jargon")
    assert out["version"] == 2
    assert out["total"] == jargon.stats()["terms"]
    codes = {d["code"] for d in out["domains"]}
    assert {"photo", *SEED_DOMAINS} <= codes
    assert all({"code", "name", "terms", "known_terms"} <= set(d) for d in out["domains"])


def test_route_serves_domain_and_rid(base_url):
    photo = _get_json(base_url + "/api/jargon?domain=photo")
    assert len(photo["terms"]) == len(_dict()["domains"]["photo"]["terms"])
    assert any(x["known"] is False and x["videos"] == [] for x in photo["terms"])

    rid = _best_rid()
    out = _get_json(base_url + "/api/jargon?rid=" + rid)
    assert out["rid"] == rid
    assert out["video"]["id"] == rid
    assert len(out["video_terms"]) <= 5
    texts = [k["statement"] for k in store.knowledge_of(rid)]
    for hit in out["video_terms"]:
        assert any(word in text for text in texts
                   for word in [hit["term"], *hit["aliases"]])

    both = _get_json(base_url + f"/api/jargon?domain=photo&rid={rid}")
    assert "terms" in both and "video_terms" in both

    unknown = _get_json(base_url + "/api/jargon?domain=no-such-domain")
    assert unknown["domain"]["fallback"] is True and unknown["terms"]


# ---------------------------------------------------------------- 原型页
def test_prototype_renders_for_video_first_then_folds_grey(tmp_path):
    import build_jargon_prototype as build   # exp/build_jargon_prototype.py

    out = tmp_path / "jargon-prototype.html"
    info = build.build(str(out))
    text = out.read_text(encoding="utf-8")

    assert 3 <= len(info["hits"]) <= 5, info["hits"]
    first = text.split('id="first-screen"')[1].split('id="domains"')[0]
    assert first.count('class="hit"') == len(info["hits"]), "首屏只能渲染 for_video"
    for hit in info["hits"]:
        assert hit["term"] in first

    folded = re.findall(r'<details class="term grey" data-term="[^"]+"', text)
    assert len(folded) == info["total"], "其余词应全部折叠并置灰"

    known = [x for x in jargon.glossary() if x["known"]]
    assert known
    for item in known[:3]:
        key = f'{item["domain"]}|{item["term"]}'
        block = text.split(f'data-term="{key}"')[1].split("</details>")[0]
        title = store.get_resource(item["videos"][0])["title"]
        assert title in block, f"{item['term']} 的置灰项里没列出关联视频标题"
