"""把 SQLite 里的知识导出成 Obsidian 可读的 Markdown 库。

Issue #7（P0）："导出 Markdown：让 claim 能落进 Obsidian"。
契约约定：Markdown 是**单向投影**（`docs/contracts.md` §1），只写不读，
不构成第二事实源，运行时不得据此改判知识。

用法：
    python tools/export_vault.py --out D:\\vault\\yishi
    python tools/export_vault.py --db data/yishi.db --dry-run
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "data", "yishi.db")

_BAD = re.compile(r'[\\/:*?"<>|\r\n\t]+')


def safe_name(name: str, fallback: str = "未命名") -> str:
    """文件名：去掉路径分隔符与 Windows 非法字符，长度截断。"""
    cleaned = _BAD.sub("_", (name or "").strip()).strip(" .")
    return (cleaned or fallback)[:60]


def stamp(seconds: float | int | None) -> str:
    if seconds is None:
        return "00:00"
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


def with_t(url: str, t: float | int | None) -> str:
    """来源链接加秒数；已有 t= 就替换，避免拼出 &t=0&t=53。"""
    if not url:
        return ""
    url = re.sub(r"([?&])t=\d+", r"\1", url).rstrip("?&")
    if t is None:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}t={int(t)}"


def render_node(node_id: str, title: str, branch: str, claims: list[dict]) -> str:
    """一个知识节点 = 一个 Markdown 文件。纯函数，便于测试。"""
    lines = [
        "---",
        f"id: {node_id}",
        f"branch: {branch}",
        f"claims: {len(claims)}",
        f"exported: {time.strftime('%Y-%m-%dT%H:%M:%S')}",
        "source: yishi-sqlite",
        "---",
        "",
        f"# {title or '未命名'}",
        "",
        "> 由弈识从 SQLite 单向导出；改这里不会改回系统。",
        "",
    ]
    for c in claims:
        statement = (c.get("statement") or "").strip()
        if not statement:
            continue
        t = c.get("t")
        src_title = (c.get("res_title") or "")[:40]
        url = with_t(c.get("res_url") or "", t)
        line = f"- [ ] {statement}"
        meta = [f"⏱ {stamp(t)}"]
        if c.get("analyzer"):
            meta.append(str(c["analyzer"]))
        if src_title:
            meta.append(f"[{src_title}]({url})" if url else src_title)
        lines.append(line)
        lines.append("  - " + " · ".join(meta))
    lines.append("")
    return "\n".join(lines)


def render_index(counts: dict, nodes: list[tuple[str, str, int]]) -> str:
    lines = [
        "# 弈识知识库",
        "",
        f"> 导出于 {time.strftime('%Y-%m-%d %H:%M')} · "
        f"{counts['nodes']} 个节点 · {counts['claims']} 条知识 · {counts['resources']} 个来源",
        "",
        "| 节点 | 分枝 | 条数 |",
        "|---|---|---|",
    ]
    for title, branch, n in nodes:
        lines.append(f"| [[{safe_name(title)}]] | {branch} | {n} |")
    lines.append("")
    return "\n".join(lines)


def load(db_path: str) -> tuple[list[dict], int, dict]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "select k.id, k.statement, k.t, k.node_id, r.analyzer as analyzer, "
        "       s.start, s.end, r.title as res_title, r.url as res_url "
        "from knowledge k "
        "left join segments s on s.id = k.segment_id "
        "left join resources r on r.id = k.resource_id "
        "order by k.node_id, k.t"
    ).fetchall()
    n_res = conn.execute("select count(*) from resources").fetchone()[0]
    # 节点名与分枝在树状态里（kv.state），不在 knowledge 表
    nodes: dict[str, dict] = {}
    try:
        raw = conn.execute("select v from kv where k='state'").fetchone()
        if raw:
            import json
            state = json.loads(raw[0])
            branches = {b.get("id"): b.get("name") for b in state.get("branches") or []}
            for n in state.get("nodes") or []:
                nodes[n.get("id")] = {
                    "title": n.get("title") or "",
                    "branch": branches.get(n.get("branch")) or "未分类",
                }
    except Exception:
        pass
    conn.close()
    return [dict(r) for r in rows], n_res, nodes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--out", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(args.db):
        print(f"[error] 找不到数据库：{args.db}")
        sys.exit(1)

    claims, n_res, node_meta = load(args.db)
    by_node: dict[str, list[dict]] = {}
    for c in claims:
        by_node.setdefault(c.get("node_id") or "unsorted", []).append(c)

    counts = {"nodes": len(by_node), "claims": len(claims), "resources": n_res}
    print(f"[plan] {counts['nodes']} 节点 / {counts['claims']} 条知识 / {counts['resources']} 个来源")
    if args.dry_run:
        print("[dry-run] 未写入任何文件")
        return

    out = args.out or os.path.join(ROOT, "vault")
    os.makedirs(out, exist_ok=True)
    written = []
    used: set[str] = set()
    for node_id, rows in by_node.items():
        meta = node_meta.get(node_id) or {}
        title = (meta.get("title") or rows[0].get("res_title") or node_id)[:40]
        branch = meta.get("branch") or "未分类"
        base = safe_name(title)
        name = base
        if name in used:                      # 同名节点不能互相覆盖
            name = f"{base}-{node_id[-6:]}"
        used.add(name)
        path = os.path.join(out, safe_name(branch), name + ".md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(render_node(node_id, title, branch, rows))
        written.append((name, branch, len(rows)))
    with open(os.path.join(out, "index.md"), "w", encoding="utf-8") as fh:
        fh.write(render_index(counts, written))
    print(f"[done] 写入 {len(written)} 个文件 + index.md → {out}")


if __name__ == "__main__":
    main()
