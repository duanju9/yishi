"""弈识 YISHI · 本地服务（stdlib）。

    python app/server.py --port 8902

页面、API、媒体文件（关键帧、片段）都从这里出。
"""

from __future__ import annotations

import base64
import gzip
import hashlib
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
import intent  # noqa: E402
import jargon  # noqa: E402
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

UPLOAD_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".flv", ".m4v", ".avi"}
UPLOAD_MAX = 800 * 1024 * 1024          # 800MB，超出直接拒绝而不是把内存撑爆
UPLOAD_CAP_SECONDS = 1800               # 本地文件默认最多处理 30 分钟（CPU 转写）


def jbytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def json_payload(raw: bytes, accept: str) -> tuple[bytes, str | None]:
    """大响应才 gzip：小 JSON 压缩反而更慢、还多一层头。"""
    if len(raw) > 2048 and "gzip" in (accept or "").lower():
        return gzip.compress(raw), "gzip"
    return raw, None


def json_etag(raw: bytes) -> str:
    return '"' + hashlib.md5(raw).hexdigest() + '"'


def _friendly(err: str) -> str:
    """把 B 站接口的原始报错翻译成人能看懂的一句话。"""
    table = {
        "62002": "这个稿件不可见（可能已删除、被 UP 主设为私密，或者只在 App 内可见）",
        "-404": "视频不存在，检查一下链接是不是复制全了",
        "-403": "没有权限访问这个视频",
        "62004": "稿件审核中，暂时看不了",
        "62012": "这是仅 UP 主可见的稿件",
    }
    for code, text in table.items():
        if code in err:
            return text
    if "没认出 BV 号" in err:
        return "链接里没有 BV 号。支持 bilibili.com/video/BV...、av 号、b23.tv 短链；专栏、动态、直播链接不行。"
    if "timed out" in err or "Timeout" in err or "URLError" in err:
        return "连不上 B 站接口（网络超时）。稍等再试，或者检查代理。"
    return err[:160]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # http.server 在 4xx/5xx 时会把 HTTPStatus 传进来，直接做 `in` 判断会抛 TypeError，
        # 结果整个请求线程被杀掉、浏览器看到连接被中断（实测过，表现为"卡/报错"）。
        try:
            text = " ".join(str(a) for a in args)
        except Exception:  # noqa: BLE001
            text = fmt
        if "/api/" in text:
            sys.stderr.write("%s %s\n" % (self.command, text))

    def _safe_write(self, body: bytes) -> bool:
        """客户端提前断开时不要炸栈（封面/大 JSON 常见），返回是否写完。"""
        try:
            self.wfile.write(body)
            return True
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return False

    # ---------------------------------------------------------- helpers
    def send_json(self, obj, code=200):
        raw = jbytes(obj)
        etag = json_etag(raw)
        # 条件请求：客户端带上次的 ETag，直接 304，省掉 187KB 的重复传输与重绘
        if self.command == "GET" and self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body, enc = json_payload(raw, self.headers.get("Accept-Encoding") or "")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("ETag", etag)
        self.send_header("Vary", "Accept-Encoding")
        if enc:
            self.send_header("Content-Encoding", enc)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self._safe_write(body)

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
        self._safe_write(body)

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
            vision = None
            vpath = os.path.join(store.RES_DIR, rid, "vision.json")
            if os.path.exists(vpath):
                try:
                    with open(vpath, encoding="utf-8") as fh:
                        vision = json.load(fh)
                except Exception:
                    vision = None
            self.send_json({"resource": res, "segments": segs, "knowledge": kn,
                            "vision": vision, "events": store.events(20)})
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
        if path == "/api/reminders":
            st = self.state()
            self.send_json({"due": engine.due_reminders(st)})
            return
        if path == "/api/calendar.ics":
            body = engine.calendar_ics(self.state()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/calendar; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", 'inline; filename="yishi.ics"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self._safe_write(body)
            return
        if path == "/api/events":
            self.send_json({"items": store.events(int(qs.get("n", ["40"])[0]))})
            return
        if path == "/api/variants":
            rows = {r["id"]: r for r in store.knowledge_all()}
            out = []
            for v in store.variants_all(int(qs.get("n", ["200"])[0])):
                a, b = rows.get(v["a"]), rows.get(v["b"])
                if not a or not b:
                    continue
                out.append({"kind": v["kind"], "score": v["score"], "why": v["why"],
                            "a": {"id": a["id"], "statement": a["statement"],
                                  "rid": a["resource_id"], "t": a["t"],
                                  "title": a.get("res_title")},
                            "b": {"id": b["id"], "statement": b["statement"],
                                  "rid": b["resource_id"], "t": b["t"],
                                  "title": b.get("res_title")}})
            self.send_json({"items": out})
            return
        if path == "/api/strata":
            rows = store.knowledge_all()
            f = [r for r in rows if (r.get("level") or "foundation") == "foundation"]
            s = [r for r in rows if r.get("level") == "scenario"]
            self.send_json({"total": len(rows), "foundation": len(f), "scenario": len(s),
                            "variants": len(store.variants_all(1000))})
            return
        if path == "/api/stats":
            self.send_json(store.stats())
            return
        if path == "/api/jargon":
            # 只读：?domain= 取某域词表，?rid= 取该视频命中的黑话（≤5 条）
            try:
                self.send_json(jargon.api((qs.get("domain") or [None])[0],
                                          (qs.get("rid") or [None])[0]))
            except ValueError as exc:
                self.send_json({"error": f"data/jargon.json 校验失败：{exc}"}, 500)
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
        if path == "/api/upload":
            self.handle_upload()
            return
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
        if path == "/api/intent":
            self.send_json(intent.recall_intent(self.state(), body.get("query", "")))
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
        if path == "/api/commitment":
            res = engine.set_commitment(self.state(), body.get("nodeId", ""),
                                        body.get("agree") or "yes",
                                        body.get("scenario") or "",
                                        body.get("when") or "",
                                        body.get("kind") or "practical",
                                        body.get("note") or "")
            self.send_json(res)
            return
        if path == "/api/review":
            self.send_json(engine.review(self.state(), body.get("nodeId", ""),
                                         bool(body.get("remembered"))))
            return
        if path == "/api/tasks":
            try:
                info = bili.view(body.get("url", ""))
            except Exception as exc:
                self.send_json({"ok": False, "error": _friendly(str(exc))})
                return
            self.send_json({"ok": True, "info": info})
            return
        self.send_json({"error": "unknown endpoint"}, 404)

    # ---------------------------------------------------------- 新增资源
    def create_resource(self, body):
        url = (body.get("url") or "").strip()
        store.log("intake", f"收到链接：{url[:120]}", {"url": url})
        try:
            info = bili.view(url)
        except bili.BiliError as exc:
            msg = _friendly(str(exc))
            store.log("error", f"链接解析失败：{msg}", {"url": url})
            self.send_json({"ok": False, "error": msg})
            return
        except Exception as exc:
            msg = _friendly(f"{type(exc).__name__}: {exc}")
            store.log("error", f"链接解析异常：{msg}", {"url": url})
            self.send_json({"ok": False, "error": msg})
            return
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

    # ---------------------------------------------------------- 本地上传
    def handle_upload(self):
        """收一个本地视频：原始字节 + X-Filename 头，落盘后走同一条流水线。

        不用 multipart（stdlib 的 cgi 已废弃，手写解析易错）；分块写盘，不整段进内存。
        """
        name = urllib.parse.unquote(self.headers.get("X-Filename") or "").strip()
        ext = os.path.splitext(name)[1].lower()
        if ext not in UPLOAD_EXTS:
            self.send_json({"ok": False, "error": f"不支持的格式「{ext or '无扩展名'}」，"
                                                  f"支持 mp4/mkv/mov/webm/flv/m4v/avi"}, 400)
            return
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = 0
        if size <= 0:
            self.send_json({"ok": False, "error": "没有收到文件内容"}, 400)
            return
        if size > UPLOAD_MAX:
            self.send_json({"ok": False, "error": f"文件太大（{size / 1e6:.0f}MB），"
                                                  f"上限 {UPLOAD_MAX // 1024 // 1024}MB"}, 413)
            return
        info = {"bvid": "", "title": name, "up": "本地文件", "url": "", "cover": "",
                "duration": 0, "source": "file", "filename": name, "size": size}
        rid = store.create_resource(info, 1)
        dest = os.path.join(store.RES_DIR, rid, "clip.mp4")
        tmp = dest + ".part"
        got = 0
        try:
            with open(tmp, "wb") as fh:
                while got < size:
                    chunk = self.rfile.read(min(1 << 20, size - got))
                    if not chunk:
                        break
                    fh.write(chunk)
                    got += len(chunk)
            if got != size:
                raise RuntimeError(f"只收到 {got}/{size} 字节，连接中断")
            os.replace(tmp, dest)
        except Exception as exc:  # noqa: BLE001
            for p in (tmp, dest):
                try:
                    os.remove(p)
                except OSError:
                    pass
            store.update_resource(rid, status="error", stage="上传失败",
                                  error=f"{type(exc).__name__}: {exc}")
            self.send_json({"ok": False, "error": f"保存失败：{exc}"}, 500)
            return
        store.update_resource(rid, has_video=1, meta=json.dumps(info, ensure_ascii=False))
        store.log("upload", f"收到本地视频《{name}》（{size / 1e6:.1f}MB），开始拆解",
                  {"resource": rid})
        th = threading.Thread(target=pipeline_run.process, args=(rid, UPLOAD_CAP_SECONDS),
                              daemon=True)
        th.start()
        self.send_json({"ok": True, "id": rid, "size": size, "filename": name,
                        "cap_seconds": UPLOAD_CAP_SECONDS})

    # ---------------------------------------------------------- 封面代理
    def cover(self, url):
        if not url.startswith("http"):
            self.send_json({"error": "bad url"}, 400)
            return
        candidates = [url]
        if "hdslb.com" in url and "@" not in url:
            candidates = [url + "@640w_0.8c.jpg", url]
        last = None
        for u in candidates:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": engine.UA,
                                                         "Referer": "https://www.bilibili.com/"})
                with urllib.request.urlopen(req, timeout=12) as resp:
                    body = resp.read()
                    ctype = resp.headers.get("Content-Type", "image/jpeg")
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self._safe_write(body)
                return
            except Exception as exc:
                last = exc
        # 拉不到就回一个 1x1 透明图，别在日志里刷异常
        px = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(px)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self._safe_write(px)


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
