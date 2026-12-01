"""Markdown 导出（Issue #7 / T06 #9）。

QA 实测：仓库里根本没有导出能力，`/api/export`、`/api/markdown`、`/api/compose` 全 404。
这里补一个只写不读的单向投影工具。
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import export_vault as ex  # noqa: E402


def test_render_node_has_frontmatter_and_claims():
    claims = [{"statement": "底沙能培养硝化细菌", "t": 29.13, "analyzer": "deepseek",
               "res_title": "古法养鱼", "res_url": "https://b23.tv/x?p=1"}]
    md = ex.render_node("n_1", "底沙植物古法养鱼", "养鱼", claims)
    assert md.startswith("---\n")
    assert "id: n_1" in md
    assert "branch: 养鱼" in md
    assert "claims: 1" in md
    assert "- [ ] 底沙能培养硝化细菌" in md
    assert "⏱ 00:29" in md
    assert "https://b23.tv/x?p=1&t=29" in md


def test_with_t_replaces_existing():
    assert ex.with_t("https://b23.tv/x?p=1&t=0", 53) == "https://b23.tv/x?p=1&t=53"
    assert ex.with_t("https://b23.tv/x?p=1", 5) == "https://b23.tv/x?p=1&t=5"
    assert ex.with_t("", 5) == ""


def test_safe_name_strips_illegal_chars():
    assert ex.safe_name('a/b\\c:d*e?f"g<h>i|j') == "a_b_c_d_e_f_g_h_i_j"
    assert ex.safe_name("   ") == "未命名"
    assert len(ex.safe_name("长" * 200)) == 60


def test_stamp_formats():
    assert ex.stamp(29.13) == "00:29"
    assert ex.stamp(65) == "01:05"
    assert ex.stamp(None) == "00:00"


def test_render_index_lists_nodes():
    md = ex.render_index({"nodes": 1, "claims": 2, "resources": 1},
                         [("底沙植物古法养鱼", "养鱼", 2)])
    assert "1 个节点" in md
    assert "[[底沙植物古法养鱼]]" in md
