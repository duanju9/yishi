"""弈识 YISHI · 本地服务（stdlib）。

    python app/server.py --port 8902

页面、API、媒体文件（关键帧、片段）都从这里出。
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import store  # noqa: E402
from pipeline import bili, run as pipeline_run  # noqa: E402

ROOT = engine.ROOT
WEB = os.path.join(ROOT, "app", "web")
PORT = 8902

MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8", ".png": "image/png",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
        ".ico": "image/x-icon", ".mp4": "video/mp4", ".wav": "audio/wav"}


def jbytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            sys.stderr.write("%s %s\n" % (self.command, args[0] if args else ""))

    # ---------------------------------------------------------- helpers
    def send_json(self, obj, code=200):
        body = jbytes(obj)
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, cache="no-cache"):
        if not os.path.isfile(path):
            self.send_json({"error": "not found", "path": os.path.basename(path)}, 404)
            return
        size = os.path.getsize(path)
        ext = os.path.splitext(path)[1].lower()
        ctype = MIME.get(ext, "application/octet-stream")
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
        length = end - start + 1
        with open(path, "rb") as fh:
            fh.seek(start)
            body = fh.read(length)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes")
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        except Exception:
            return {}

    def state(self):
        return engine.load_state()

    # ---------------------------------------------------------- GET
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/state":
            st = self.state()
            self.send_json({"profile": st["profile"], "branches": st["branches"],
                            "nodes": st["nodes"], "links": st["links"],
                            "events": (st.get("events") or [])[:24],
                            "resources": store.stats()})
            return
        if path == "/api/health":
            self.send_json(engine.health(self.state()))
            return
        if path == "/api/eval":
            self.send_json(engine.eval_questions(self.state()))
            return
        if path == "/api/resources":
            self.send_json({"items": store.list_resources(), "stats": store.stats()})
            return
        if path.startswith("/api/resources/"):
            rid = path.rsplit("/", 1)[-1]
            res = store.get_resource(rid)
            if not res:
                self.send_json({"error": "no such resource"}, 404)
                return
            segs = store.segments_of(rid)
            kn = store.knowledge_of(rid)
            self.send_json({"resource": res, "segments": segs, "knowledge": kn,
                            "events": store.events(20)})
            return
        if path.startswith("/api/node/"):
            nid = path.rsplit("/", 1)[-1]
            kn = store.knowledge_by_node(nid)
            segs, res = [], None
            if kn:
                rid = kn[0]["resource_id"]
                res = store.get_resource(rid)
                want = {k["segment_id"] for k in kn}
                segs = [s for s in store.segments_of(rid) if s["id"] in want]
            self.send_json({"knowledge": kn, "segments": segs, "resource": res})
            return
        if path == "/api/events":
            self.send_json({"items": store.events(int(qs.get("n", ["40"])[0]))})
            return
        if path == "/api/stats":
            self.send_json(store.stats())
            return
        if path == "/api/cover":
            self.cover(qs.get("u", [""])[0])
            return
        if path.startswith("/media/"):
            rel = path[len("/media/"):]
            safe = os.path.normpath(os.path.join(store.RES_DIR, rel))
            if not safe.startswith(store.RES_DIR):
                self.send_json({"error": "bad path"}, 403)
                return
            self.send_file(safe, cache="public, max-age=86400")
            return
        if path.startswith("/api/"):
            self.send_json({"error": "unknown endpoint"}, 404)
            return

        if path in ("/", ""):
            path = "/index.html"
        safe = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
        if not safe.startswith(WEB):
            self.send_json({"error": "bad path"}, 403)
            return
        self.send_file(safe)

    # ---------------------------------------------------------- POST
    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        body = self.read_json()
        if not isinstance(body, dict):
            body = {"answers": body}
        try:
            self.route_post(path, body)
        except Exception as exc:
            self.send_json({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 500)

    def route_post(self, path, body):
        if path == "/api/recall":
            self.send_json(engine.recall(self.state(), body.get("query", "")))
            return
        if path == "/api/use":
            self.send_json(engine.mark_use(self.state(), body.get("id", ""), body.get("kind", "used")))
            return
        if path == "/api/eval":
            self.send_json(engine.apply_eval(self.state(), body.get("answers") or []))
            return
        if path == "/api/resources":
            self.create_resource(body)
            return
        if path.startswith("/api/knowledge/"):
            kid = path.rsplit("/", 1)[-1]
            store.set_mastery(kid, body.get("mastery") or "understood",
                              body.get("note") or "", body.get("kind") or "manual")
            store.log("evidence", f"知识状态更新为 {body.get('mastery')}", {"knowledge": kid})
            self.send_json({"ok": True})
            return
        if path == "/api/tasks":
            info = bili.view(body.get("url", ""))
            self.send_json({"ok": True, "info": info})
            return
        self.send_json({"error": "unknown endpoint"}, 404)

    # ---------------------------------------------------------- 新增资源
    def create_resource(self, body):
        url = (body.get("url") or "").strip()
        info = bili.view(url)
        page = int(body.get("page") or info.get("default_page") or 1)
        part = next((p for p in info["pages"] if p["page"] == page), info["pages"][0])
        seconds = float(body.get("seconds") or 420)

        exist = store.find_resource(info["bvid"], part["page"])
        if exist and exist["status"] in ("done", "running"):
            self.send_json({"ok": True, "id": exist["id"], "duplicate": True,
                            "status": exist["status"]})
            return

        meta = dict(info)
        meta.update({"cid": part["cid"], "page": part["page"], "part": part["part"],
                     "duration": part["duration"]})
        rid = store.create_resource(meta, part["page"])
        store.log("queue", f"排队处理 P{part['page']} {part['part']}", {"resource": rid})
        th = threading.Thread(target=pipeline_run.process, args=(rid, seconds), daemon=True)
        th.start()
        self.send_json({"ok": True, "id": rid, "duplicate": False, "page": part["page"]})

    # ---------------------------------------------------------- 封面代理
    def cover(self, url):
        if not url.startswith("http"):
            self.send_json({"error": "bad url"}, 400)
            return
        if "hdslb.com" in url and "@" not in url:
            url = url + "@640w_0.8c.jpg"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": engine.UA,
                                                       "Referer": "https://www.bilibili.com/"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                body = resp.read()
                ctype = resp.headers.get("Content-Type", "image/jpeg")
        except Exception:
            self.send_json({"error": "cover fetch failed"}, 502)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(body)


def main():
    port = PORT
    host = "127.0.0.1"
    args = sys.argv[1:]
    if "--port" in args:
        port = int(args[args.index("--port") + 1])
    if "--lan" in args:
        host = "0.0.0.0"   # 手机同局域网访问；仅在你信任的网络里用
    engine.decay(engine.load_state())
    srv = ThreadingHTTPServer((host, port), Handler)
    if host == "0.0.0.0":
        import socket
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            ip = "本机局域网 IP"
        print(f"弈识 YISHI  ->  http://{ip}:{port}  (局域网模式，未加认证，勿在公共网络使用)",
              flush=True)
    else:
        print(f"弈识 YISHI  ->  http://127.0.0.1:{port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
