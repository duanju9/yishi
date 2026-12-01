"""对正在跑的服务做一遍功能冒烟，输出 Markdown 测试记录（docs/research/FEATURE-TEST-LOG.md）。"""
from __future__ import annotations

import gzip
import http.client
import json
import os
import subprocess
import sys
import time

BASE = os.environ.get("YISHI_API", "http://127.0.0.1:8902")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "research", "FEATURE-TEST-LOG.md")


def run_unit_tests() -> list[str]:
    """真跑一遍 pytest 再写报告。

    2026-12-01 审计 P0-4：原实现直接把 "98 passed" 拼进报告，从未执行过 pytest。
    跑不了就写 NOT_RUN，不编造通过数。
    """
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q"],
                           cwd=ROOT, capture_output=True, text=True, timeout=600)
    except Exception as exc:  # 没有 pytest / 超时 / 起不来
        return ["```", "$ python -m pytest tests -q",
                f"NOT_RUN（{type(exc).__name__}: {exc}）", "```", ""]
    out = (r.stdout or "").strip().splitlines()
    summary = out[-1] if out else "(无输出)"
    status = "PASS" if r.returncode == 0 else "FAIL"
    return ["```", "$ python -m pytest tests -q", summary,
            f"exit={r.returncode} · {status}", "```", ""]


def host_port() -> tuple[str, int]:
    u = BASE.replace("http://", "")
    host, _, port = u.partition(":")
    return host, int(port or 80)


def get(path: str, headers: dict | None = None):
    host, port = host_port()
    c = http.client.HTTPConnection(host, port, timeout=20)
    c.request("GET", path, headers=headers or {})
    r = c.getresponse()
    body = r.read()
    hdrs = dict(r.getheaders())
    c.close()
    return r.status, body, hdrs


def post(path: str, body: dict | bytes, headers: dict | None = None):
    host, port = host_port()
    c = http.client.HTTPConnection(host, port, timeout=120)
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    h = {"Content-Type": "application/json"} if not isinstance(body, bytes) else {}
    h.update(headers or {})
    c.request("POST", path, body=data, headers=h)
    r = c.getresponse()
    raw = r.read()
    hdrs = dict(r.getheaders())
    c.close()
    return r.status, raw, hdrs


def main() -> None:
    rows = []

    def check(name: str, ok: bool, detail: str) -> None:
        rows.append((name, ok, detail))
        print(("PASS " if ok else "FAIL ") + name + " | " + detail)

    t0 = time.time()
    st, raw, _ = get("/api/state")
    state = json.loads(raw)
    check("知识树 /api/state", st == 200 and state["nodes"] and state["branches"],
          f"{len(state['nodes'])} 节点 / {len(state['branches'])} 枝 / {len(state['links'])} 潜在关联")

    st, raw, _ = get("/api/state", {"Accept-Encoding": "gzip"})
    check("gzip 压缩", st == 200 and len(raw) < 60000, f"{len(raw)} 字节（gzip 后）")

    st, raw, hdrs = get("/api/state")
    etag = hdrs.get("ETag") or hdrs.get("etag")
    st2, raw2, _ = get("/api/state", {"If-None-Match": etag})
    check("ETag 304", st2 == 304 and not raw2, f"ETag {etag}")

    st, raw, _ = get("/api/resources")
    items = json.loads(raw)["items"]
    check("资源列表", st == 200 and len(items) > 0, f"{len(items)} 条资源")
    rid = next((i["id"] for i in items if i["status"] == "done"), items[0]["id"])
    st, raw, _ = get(f"/api/resources/{rid}")
    d = json.loads(raw)
    check("资源详情", st == 200 and "segments" in d,
          f"{len(d['segments'])} 章 / {len(d['knowledge'])} 条 claim")

    st, raw, _ = post("/api/intent", {"query": "明天下午去咖啡店，想给朋友拍几张松弛自然的人像"})
    it = json.loads(raw)
    check("意图召回 /api/intent", st == 200 and it.get("steps"),
          f"{len(it['steps'])} 步，首步 {it['steps'][0]['kind']}，证据 {it['steps'][0]['evidence']['t']}s")

    st, raw, _ = get("/api/variants")
    vs = json.loads(raw)["items"]
    check("变体 /api/variants", st == 200 and isinstance(vs, list), f"{len(vs)} 对")
    st, raw, _ = get("/api/strata")
    sp = json.loads(raw)
    check("分层 /api/strata", st == 200, f"foundation {sp['foundation']} / scenario {sp['scenario']} / noise {sp['noise'] if 'noise' in sp else '—'}")

    st, raw, _ = get("/api/jargon")
    j = json.loads(raw)
    check("黑话 /api/jargon", st == 200 and j["total"] >= 20,
          f"{j['total']} 词 / {len(j['domains'])} 领域")
    st, raw, _ = get(f"/api/jargon?rid={rid}")
    jv = json.loads(raw)
    check("黑话按视频命中", st == 200, f"{len(jv.get('video_terms') or [])} 条")

    st, raw, _ = get("/api/reminders")
    check("复习提醒", st == 200, "ok")
    st, raw, _ = get("/api/calendar.ics")
    check("日历导出", st == 200 and raw.startswith(b"BEGIN:VCALENDAR"), f"{len(raw)} 字节")
    st, raw, _ = get("/api/health")
    check("体检", st == 200, "ok")

    st, raw, hdrs = get(f"/media/{rid}/clip.mp4", {"Range": "bytes=0-1023"})
    check("媒体 Range 回放", st == 206 and len(raw) == 1024, f"{st} / {len(raw)} 字节")

    st, raw, _ = post("/api/upload", b"x", {"X-Filename": "bad.exe"})
    check("上传格式校验", st == 400 and "不支持的格式" in raw.decode(), raw.decode()[:40])

    st, raw, _ = post("/api/upload", b"not-a-video", {"X-Filename": "tiny.mp4"})
    ok = st in (200, 500)
    detail = raw.decode()[:60] if st != 200 else "已入队（内容不是真视频，会由流水线报错）"
    check("上传接口可达", ok, detail)

    total = len(rows)
    passed = sum(1 for _, ok, _ in rows if ok)
    lines = ["# 功能测试记录（自动生成）", "",
             f"> {time.strftime('%Y-%m-%d %H:%M')} · 目标 `{BASE}` · 耗时 {time.time() - t0:.1f}s",
             f"> 结果：**{passed}/{total} 通过**", "",
             "| # | 检查项 | 结果 | 明细 |", "|---|---|---|---|"]
    for i, (name, ok, detail) in enumerate(rows, 1):
        lines.append(f"| {i} | {name} | {'✅' if ok else '❌'} | {detail} |")
    lines += ["", "## 单元测试", ""] + run_unit_tests()
    open(OUT, "w", encoding="utf-8").write("\n".join(lines))
    print(f"\n{passed}/{total} → {OUT}")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
