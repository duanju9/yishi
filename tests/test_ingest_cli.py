"""重复摄入保护（T06 QA #4）。

QA 实测：CLI 打印 `[skip] already ingested` 后仍调用 run.process()，
同一支视频被再次拆解，knowledge 3→6、segments 1→2、moves 3→4。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ingest_cli as ic  # noqa: E402


def test_done_resource_is_skipped():
    assert ic.should_skip({"status": "done"}, force=False) is True


def test_force_overrides_skip():
    assert ic.should_skip({"status": "done"}, force=True) is False


def test_unfinished_resource_is_resumed():
    assert ic.should_skip({"status": "failed"}, force=False) is False
    assert ic.should_skip({"status": "running"}, force=False) is False


def test_missing_resource_is_processed():
    assert ic.should_skip(None, force=False) is False
