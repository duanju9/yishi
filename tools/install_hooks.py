"""安装提交前门禁钩子：把 git 的 core.hooksPath 指向 .githooks。

    python tools/install_hooks.py
    python tools/install_hooks.py --python C:/Python312/python.exe

安装后每次 git commit 会先跑：
    python tools/gate.py deps     （AGENTS.md 第二节）
    python -m pytest tests -q     （AGENTS.md 第四节）

只用标准库。钩子本身不硬编码解释器：优先用 PATH 里的 python / py -3；
如果这台机器上两者都不可用（比如只有某个运行时内的解释器），才把当前
可用的解释器写进本仓库的 git config（yishi.python），钩子会读取它。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, ".githooks", "pre-commit")


def run(cmd: list[str], cwd: str = ROOT):
    try:
        return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True,
                              encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return None


def usable(cmd: list[str]) -> bool:
    # 不只看退出码：Windows 商店的 python.exe 空壳可能返回 0 但没有输出
    r = run(cmd + ["-c", "import sys; print(sys.executable)"])
    return r is not None and r.returncode == 0 and bool((r.stdout or "").strip())


def find_python(explicit: str) -> tuple[list[str], str]:
    """返回 (调用命令, 需要写进 git config 的绝对路径或空串)。"""
    if explicit:
        path = os.path.abspath(os.path.expanduser(explicit))
        if not usable([path]):
            print(f"指定的 Python 不能用：{path}")
            sys.exit(1)
        return [path], path.replace("\\", "/")

    # 用 which 解析成绝对路径再试：Windows 的 CreateProcess 会先在父进程目录里
    # 找 python.exe，直接跑 "python" 可能找到的并不是 PATH 里的那个。
    p = shutil.which("python")
    if p and usable([p]):
        return ["python"], ""
    p = shutil.which("py")
    if p and usable([p, "-3"]):
        return ["py", "-3"], ""

    # 兜底：用当前正在跑这个脚本的解释器（例如装在运行时目录里的 Python）
    exe = sys.executable
    if exe and usable([exe]):
        return [exe], exe.replace("\\", "/")

    print("找不到可用的 Python。先装 Python 3.10+，或改用：")
    print("  python tools/install_hooks.py --python C:/Python312/python.exe")
    sys.exit(1)


def git_config(key: str, value: str | None, unset: bool = False) -> bool:
    if unset:
        run(["git", "config", "--local", "--unset-all", key])
        return True
    r = run(["git", "config", "--local", key, value])
    return r is not None and r.returncode == 0


def normalize_lf(path: str) -> bool:
    """Windows 上 core.autocrlf=true 会把钩子 checkout 成 CRLF，bash 会因为
    `#!/usr/bin/env bash\\r` 报 bad interpreter。安装时统一改回 LF。"""
    with open(path, "rb") as fh:
        data = fh.read()
    fixed = data.replace(b"\r\n", b"\n")
    if fixed != data:
        with open(path, "wb") as fh:
            fh.write(fixed)
        return True
    return False


def main() -> int:
    explicit = ""
    args = sys.argv[1:]
    if "--python" in args:
        i = args.index("--python")
        if i + 1 >= len(args):
            print("用法：python tools/install_hooks.py [--python <python.exe>]")
            return 2
        explicit = args[i + 1]
    elif args:
        print("用法：python tools/install_hooks.py [--python <python.exe>]")
        return 2

    if not os.path.exists(HOOK):
        print(f"缺钩子文件：{HOOK}")
        return 1

    if normalize_lf(HOOK):
        print("已把钩子换行改成 LF（Windows 上 CRLF 会让 bash 报 bad interpreter）")

    top = run(["git", "rev-parse", "--show-toplevel"])
    if top is None or top.returncode != 0:
        print("这里不是 git 仓库（或没装 git），先 git init / git clone。")
        return 1

    _, pinned = find_python(explicit)
    if not git_config("core.hooksPath", ".githooks"):
        print("设置 core.hooksPath 失败。手动执行：")
        print("  git config --local core.hooksPath .githooks")
        return 1

    if pinned:
        git_config("yishi.python", pinned)
        print(f"钩子解释器：{pinned}（PATH 里没有可用的 python / py -3，已写进本仓库 git config）")
    else:
        git_config("yishi.python", None, unset=True)
        print("钩子解释器：PATH 里的 python / py -3")

    if os.name != "nt":
        try:
            os.chmod(HOOK, 0o755)
        except OSError:
            pass

    check = run(["git", "config", "--local", "--get", "core.hooksPath"])
    value = (check.stdout or "").strip() if check else ""
    print(f"core.hooksPath = {value or '(空)'}")
    print("已启用提交前门禁：git commit 时会先跑 deps 闸门和测试。")
    print("临时跳过（不推荐）：git commit --no-verify")
    return 0


if __name__ == "__main__":
    sys.exit(main())
