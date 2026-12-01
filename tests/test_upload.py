"""本地上传与响应压缩的单元测试：不依赖服务器进程，也不跑 ffmpeg/ASR。

覆盖 spec `docs/specs/local-upload.md` 的验收里能离线判定的部分：
- gzip 只对大响应生效且可解压；
- ETag 稳定且区分内容；
- 扩展名白名单；
- source=file 的资源 meta 能原样读回；
- 本地文件缺失时流水线快速失败并给出可读原因（不静默成功）。
"""

import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import pytest

import server  # noqa: E402
import store  # noqa: E402
from pipeline import run as pipeline_run  # noqa: E402


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(store, "DATA", str(tmp_path))
    monkeypatch.setattr(store, "RES_DIR", str(tmp_path / "resources"))
    return tmp_path


def test_json_payload_compresses_large():
    raw = b'{"a":"' + b"x" * 5000 + b'"}'
    body, enc = server.json_payload(raw, "gzip, deflate")
    assert enc == "gzip"
    assert len(body) < len(raw) // 2
    assert gzip.decompress(body) == raw


def test_json_payload_skips_small_and_no_accept():
    raw = b'{"ok":1}'
    assert server.json_payload(raw, "gzip") == (raw, None)          # 太小不压
    big = b"{" + b"x" * 5000 + b"}"
    assert server.json_payload(big, "") == (big, None)              # 没声明就不压


def test_etag_stable_and_content_sensitive():
    assert server.json_etag(b"abc") == server.json_etag(b"abc")
    assert server.json_etag(b"abc") != server.json_etag(b"abd")
    assert server.json_etag(b"abc").startswith('"')


def test_upload_ext_whitelist():
    assert ".mp4" in server.UPLOAD_EXTS and ".mkv" in server.UPLOAD_EXTS
    assert ".exe" not in server.UPLOAD_EXTS
    assert server.UPLOAD_MAX >= 100 * 1024 * 1024


def test_file_resource_meta_roundtrip(tmp_db):
    info = {"bvid": "", "title": "本地.mp4", "up": "本地文件", "url": "", "cover": "",
            "duration": 0, "source": "file", "filename": "本地.mp4", "size": 123}
    rid = store.create_resource(info, 1)
    res = store.get_resource(rid)
    meta = json.loads(res["meta"])
    assert res["bvid"] == ""
    assert meta["source"] == "file" and meta["filename"] == "本地.mp4"


def test_missing_local_clip_fails_fast_with_readable_error(tmp_db):
    info = {"bvid": "", "title": "缺失.mp4", "up": "本地文件", "url": "", "cover": "",
            "duration": 0, "source": "file", "filename": "缺失.mp4"}
    rid = store.create_resource(info, 1)
    pipeline_run.process(rid, 1800)          # 同步：没有 clip.mp4，应在 ffmpeg 之前就失败
    res = store.get_resource(rid)
    assert res["status"] == "error"
    assert "上传文件不存在" in (res["error"] or "")
