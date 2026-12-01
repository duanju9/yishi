"""分析器身份标注（QA r2 F5）。

全部章节都短于 MIN_CHAPTER_CHARS 时，`analyze_full` 一批都没发，返回"空成功"。
旧代码只要 llm_info 是真值就写 `analyzer=deepseek` —— 模型从没被调用也算模型结果。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import run  # noqa: E402


def test_no_chapters_means_rules():
    assert run.analyzer_label({"chapters": {}}) == "rules"
    assert run.analyzer_label({"chapters": {}, "overview": "x"}) == "rules"


def test_real_chapters_mean_deepseek():
    assert run.analyzer_label({"chapters": {0: {"title": "t"}}}) == "deepseek"


def test_missing_info_means_rules():
    assert run.analyzer_label(None) == "rules"
    assert run.analyzer_label({}) == "rules"
