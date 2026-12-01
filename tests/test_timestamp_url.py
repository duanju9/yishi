"""来源链接的秒数参数（H3 实跑发现的缺陷）。

`run.py` 存进 sources 的 url 自带 `t=0`，旧实现直接追加 `&t=53`，
得到 `...&t=0&t=53`；B 站只认第一个 t，点开永远停在 0 秒。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import engine  # noqa: E402


def test_replaces_existing_t():
    url = "https://www.bilibili.com/video/BV1xx?p=1&t=0"
    out = engine.timestamp_url(url, 53)
    assert out == "https://www.bilibili.com/video/BV1xx?p=1&t=53"
    assert out.count("t=") == 1


def test_appends_when_query_present_without_t():
    out = engine.timestamp_url("https://example.com/v?p=2", 90)
    assert out == "https://example.com/v?p=2&t=90"


def test_uses_question_mark_without_query():
    out = engine.timestamp_url("https://example.com/v", 12)
    assert out == "https://example.com/v?t=12"


def test_empty_url_stays_empty():
    assert engine.timestamp_url("", 10) == ""
