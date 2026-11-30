"""提交前的三道闸门：依赖白名单 / spec 完整性 / 开源选型打分。

    python tools/gate.py deps
    python tools/gate.py spec <slug>
    python tools/gate.py oss <owner/repo> [--purpose "用途"]

规则见 AGENTS.md。任何一条不过，退出码非零。
"""

from __future__ import annotations

import ast
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOW = os.path.join(ROOT, "deps.allow.json")
SPECS = os.path.join(ROOT, "docs", "specs")
REQUIRED = ("## 目标", "## 非目标", "## 方案", "## 验收", "## 依赖")

LOCAL_MODULES = {"app", "pipeline", "engine", "store", "media", "run", "llm", "chapters", "constants",
                 "asr", "bili", "extract", "vision", "server"}


def _local_modules() -> set[str]:
    """项目内模块 = 硬编码的旧名字 + app/ 下真实存在的 .py。

    手写清单会随新模块过期（实测：新增 app/intent.py 后被误判成第三方包）。
    这里以目录为准，避免每次加模块都要改闸门。
    """
    names = set(LOCAL_MODULES)
    app_dir = os.path.join(ROOT, "app")
    if os.path.isdir(app_dir):
        for f in os.listdir(app_dir):
            if f.endswith(".py"):
                names.add(f[:-3])
    return names


# ---------------------------------------------------------------- deps

def scan_imports() -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    for sub in ("app", "tools"):
        base = os.path.join(ROOT, sub)
        for root, _dirs, files in os.walk(base):
            for f in files:
                if not f.endswith(".py"):
                    continue
                path = os.path.join(root, f)
                try:
                    tree = ast.parse(open(path, encoding="utf-8-sig").read())
                except Exception as exc:  # noqa: BLE001
                    # 解析失败绝不能静默跳过：带 BOM 或语法错误的文件
                    # 会因此绕过依赖扫描（实测过）。记成脏文件，由调用方判失败。
                    hits.setdefault("__parse_error__", []).append(
                        f"{os.path.relpath(path, ROOT)}: {type(exc).__name__}")
                    continue
                for node in ast.walk(tree):
                    names: list[str] = []
                    if isinstance(node, ast.Import):
                        names = [a.name.split(".")[0] for a in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                        names = [node.module.split(".")[0]]
                    for n in names:
                        hits.setdefault(n, []).append(os.path.relpath(path, ROOT))
    return hits


def cmd_deps() -> int:
    allow = {}
    if os.path.exists(ALLOW):
        allow = (json.load(open(ALLOW, encoding="utf-8")).get("packages") or {})
    std = set(sys.stdlib_module_names)
    hits = scan_imports()

    dirty = hits.pop("__parse_error__", [])
    if dirty:
        print(f"有 {len(dirty)} 个 Python 文件解析失败，依赖扫描无法确认：")
        for d in dirty[:10]:
            print("  -", d)
        print("\n先修语法（常见原因：UTF-8 BOM、编辑器写坏了），再跑闸门。")
        return 1

    third = {k: v for k, v in hits.items() if k not in std and k not in _local_modules()}
    bad = {k: v for k, v in third.items() if k not in allow}

    print(f"扫描到第三方包 {len(third)} 个：{', '.join(sorted(third)) or '无'}")
    for k in sorted(third):
        mark = "✓" if k in allow else "✗ 未登记"
        why = (allow.get(k) or {}).get("why", "")
        print(f"  {mark:8s} {k:16s} {why}")

    if bad:
        print(f"\n违规：{len(bad)} 个包不在 deps.allow.json 白名单里")
        for k, v in bad.items():
            print(f"  - {k}  出现在 {', '.join(sorted(set(v))[:3])}")
        print("\n按 AGENTS.md 第二节：先改 deps.allow.json 并在 spec 的「依赖」段写理由。")
        return 1
    print("\n依赖闸门：通过")
    return 0


# ---------------------------------------------------------------- spec

def _sections(text: str) -> dict[str, str]:
    """把 `## X` 切成 {标题: 正文}。"""
    out: dict[str, str] = {}
    cur, buf = None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if cur:
                out[cur] = "\n".join(buf).strip()
            cur, buf = line.strip(), []
        elif cur:
            buf.append(line)
    if cur:
        out[cur] = "\n".join(buf).strip()
    return out


def cmd_spec(slug: str) -> int:
    path = os.path.join(SPECS, f"{slug}.md")
    if not os.path.exists(path):
        print(f"没有 spec：docs/specs/{slug}.md")
        print("按 AGENTS.md 第一条：没有 spec 不许开工。")
        return 1
    text = open(path, encoding="utf-8-sig").read()
    missing = [h for h in REQUIRED if h not in text]
    if missing:
        print(f"spec 不完整，缺：{', '.join(missing)}")
        return 1

    secs = _sections(text)
    problems = []

    # 1) 每段不能是空壳
    for h in REQUIRED:
        body = secs.get(h, "")
        if len(body.strip()) < 10:
            problems.append(f"{h} 基本是空的（{len(body.strip())} 字）")

    # 2) 验收必须是可勾选的清单，至少两条
    checks = [ln for ln in secs.get("## 验收", "").splitlines() if ln.strip().startswith("- [ ]")]
    if len(checks) < 2:
        problems.append(f"验收只有 {len(checks)} 条 `- [ ]`，至少要 2 条可判定的")

    # 3) 依赖要么写"无新增"，要么提到已登记的包
    dep = secs.get("## 依赖", "")
    allow = {}
    if os.path.exists(ALLOW):
        allow = (json.load(open(ALLOW, encoding="utf-8")).get("packages") or {})
    names = set(allow.keys()) | {"pillow", "imageio-ffmpeg", "modelscope"}
    if "无新增" not in dep and not any(n.lower() in dep.lower() for n in names):
        problems.append("依赖段既没写「无新增」，也没提到 deps.allow.json 里已登记的包")

    if problems:
        print(f"spec 内容不合格（{slug}）：")
        for x in problems:
            print("  -", x)
        return 1
    print(f"spec 闸门：通过（{slug}）")
    return 0


# ---------------------------------------------------------------- oss

def _gh(path: str) -> dict:
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "yishi-gate"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return {"__err": e.code}
    except Exception as e:  # noqa: BLE001
        return {"__err": str(e)}


def cmd_oss(repo: str, purpose: str) -> int:
    import datetime as dt
    import math

    d = _gh(f"/repos/{repo}")
    if "__err" in d:
        print("查询失败:", d["__err"])
        return 2

    stars = d.get("stargazers_count", 0)
    archived = bool(d.get("archived"))
    lic = ((d.get("license") or {}).get("spdx_id") or "NOASSERTION")
    pushed = d.get("pushed_at") or ""
    issues = d.get("open_issues_count", 0)
    forks = d.get("forks_count", 0)

    days = 9999
    if pushed:
        try:
            t = dt.datetime.strptime(pushed[:10], "%Y-%m-%d")
            days = (dt.datetime.utcnow() - t).days
        except ValueError:
            pass

    activity = max(0.0, 1 - days / 365) * (0.0 if archived else 1.0)          # 40%
    adoption = min(1.0, math.log10(max(1, stars)) / 4)                        # 25%
    maintain = 0.0 if archived else max(0.0, 1 - min(1.0, issues / max(50, stars * 0.1)))
    # 20%
    license_ok = 1.0 if lic in ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
                                "ISC", "MPL-2.0") else (0.0 if lic in ("GPL-2.0", "GPL-3.0",
                                                                       "AGPL-3.0") else 0.5)
    score = activity * 0.40 + adoption * 0.25 + maintain * 0.20 + license_ok * 0.15

    print(f"仓库：{repo}   用途：{purpose or '-'}")
    print(f"  ★{stars}  fork {forks}  未关 issue {issues}  许可 {lic}  "
          f"最近提交 {days} 天前{'（已归档）' if archived else ''}")
    print(f"  活跃度 {activity:.2f} ×0.40 | 采用度 {adoption:.2f} ×0.25 | "
          f"维护性 {maintain:.2f} ×0.20 | 许可 {license_ok:.2f} ×0.15")
    print(f"  综合 {score:.2f}")

    if archived or lic in ("GPL-2.0", "GPL-3.0", "AGPL-3.0"):
        verdict = "自研需登记 / 人工确认许可证"
    elif score >= 0.65:
        verdict = "直接用（薄封装接入）"
    elif score >= 0.45:
        verdict = "薄封装，只写胶水层"
    else:
        verdict = "自研需登记理由（活跃度或维护性不足）"
    print(f"  建议：{verdict}")
    print(f"\n按 AGENTS.md 第六节，把这个结论写进 spec 的「方案」段。")
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == "deps":
        return cmd_deps()
    if cmd == "spec":
        if len(sys.argv) < 3:
            print("用法：python tools/gate.py spec <slug> | spec --all")
            return 2
        if sys.argv[2] == "--all":
            if not os.path.isdir(SPECS):
                print("没有 docs/specs 目录")
                return 1
            bad = 0
            for f in sorted(os.listdir(SPECS)):
                if f.endswith(".md"):
                    bad += cmd_spec(f[:-3])
            print(f"\n共检查 {len([f for f in os.listdir(SPECS) if f.endswith('.md')])} 份，"
                  f"{'全部通过' if bad == 0 else f'{bad} 份不合格'}")
            return 0 if bad == 0 else 1
        return cmd_spec(sys.argv[2])
    if cmd == "oss":
        if len(sys.argv) < 3:
            print("用法：python tools/gate.py oss <owner/repo> [--purpose 用途]")
            return 2
        purpose = ""
        if "--purpose" in sys.argv:
            purpose = sys.argv[sys.argv.index("--purpose") + 1]
        return cmd_oss(sys.argv[2], purpose)
    print("未知命令：", cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
