"""依赖白名单闸门：app/ 与 tools/ 里出现的第三方包必须在 deps.allow.json 中登记。"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))

import gate  # noqa: E402


def test_deps_whitelist_clean():
    """所有被 import 的第三方包都已登记。"""
    assert gate.cmd_deps() == 0, "有未登记的第三方包，按 AGENTS.md 第二节处理"


def test_unregistered_package_is_detected(monkeypatch):
    """反向验证：闸门真的会拦住未登记的包。"""
    real = gate.scan_imports
    monkeypatch.setattr(gate, "scan_imports", lambda: {**real(), "definitely_not_registered_pkg": ["x.py"]})
    assert gate.cmd_deps() == 1, "闸门没能拦住未登记的包"


def test_spec_requires_sections(tmp_path):
    """spec 缺段时必须判失败。"""
    missing = gate.cmd_spec("__no_such_spec__")
    assert missing == 1
