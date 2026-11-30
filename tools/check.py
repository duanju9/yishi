"""一条命令跑完全部门禁。

    python tools/check.py

等价于 AGENTS.md 第七节的四条：deps、spec 模板、测试、以及（可选）oss 复核。
任何一条不过，退出码非零。提交前跑这个就行。
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(title: str, args: list[str]) -> tuple[bool, str]:
    print(f"\n── {title} " + "─" * max(0, 46 - len(title)))
    p = subprocess.run([PY, *args], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (p.stdout or "").strip()
    err = (p.stderr or "").strip()
    if out:
        print(out)
    if p.returncode != 0 and err:
        print(err[-1200:])
    ok = p.returncode == 0
    print(("✔ " if ok else "✘ ") + title)
    return ok, out


def main() -> int:
    results = []
    results.append(run("依赖白名单", [os.path.join("tools", "gate.py"), "deps"]))
    results.append(run("spec 模板", [os.path.join("tools", "gate.py"), "spec", "_TEMPLATE"]))
    results.append(run("测试", ["-m", "pytest", "tests", "-q"]))

    ok = all(r[0] for r in results)
    print("\n" + "=" * 52)
    print("全部门禁通过，可以提交。" if ok else "有门禁未通过，按 AGENTS.md 对应条款处理。")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
