"""ffmpeg 封装：截取、抽帧、场景切点、缩略图。

优先用 imageio-ffmpeg 自带的二进制（pip 装，随项目走），
没有再退回 PATH 里的 ffmpeg。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time

_CACHE = {}


def ffmpeg() -> str:
    if "exe" in _CACHE:
        return _CACHE["exe"]
    exe = None
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
    if not exe or not os.path.exists(exe):
        exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("找不到 ffmpeg：pip install imageio-ffmpeg")
    _CACHE["exe"] = exe
    return exe


def available() -> bool:
    try:
        ffmpeg()
        return True
    except Exception:
        return False


def _run(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def _hdr(headers: dict | None) -> list[str]:
    if not headers:
        return []
    blob = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
    return ["-headers", blob]


def grab(url: str, dest: str, seconds: float, headers: dict | None = None,
         progress=None) -> dict:
    """从远端流里截取前 N 秒，本地存成 mp4（-c copy，不转码，快）。"""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    args = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            *_hdr(headers), "-i", url, "-t", f"{seconds:.1f}",
            "-c", "copy", "-avoid_negative_ts", "make_zero", dest]
    t0 = time.time()
    proc = _run(args)
    if proc.returncode != 0 or not os.path.exists(dest):
        # 有些流不允许多路复用，退回转码
        args = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
                *_hdr(headers), "-i", url, "-t", f"{seconds:.1f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                "-c:a", "aac", "-b:a", "96k", dest]
        proc = _run(args)
    if not os.path.exists(dest):
        raise RuntimeError(f"ffmpeg 截取失败: {proc.stderr[-400:]}")
    return {"path": dest, "bytes": os.path.getsize(dest),
            "seconds": seconds, "elapsed": round(time.time() - t0, 1)}


def to_wav(src: str, dest: str, sr: int = 16000) -> str:
    """抽音轨成 16k 单声道 wav，ASR 只吃这个。"""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    args = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-i", src, "-vn", "-ac", "1", "-ar", str(sr), "-c:a", "pcm_s16le", dest]
    proc = _run(args, timeout=600)
    if not os.path.exists(dest):
        raise RuntimeError(f"抽音轨失败: {proc.stderr[-300:]}")
    return dest


def duration(path: str) -> float:
    proc = _run([ffmpeg(), "-hide_banner", "-i", path], timeout=120)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", proc.stderr or "")
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return 0.0


def probe(path: str) -> dict:
    proc = _run([ffmpeg(), "-hide_banner", "-i", path], timeout=120)
    err = proc.stderr or ""
    out = {"duration": duration(path), "width": None, "height": None, "fps": None}
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    if m:
        out["width"], out["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?)\s+fps", err)
    if m:
        out["fps"] = float(m.group(1))
    return out


def scene_cuts(path: str, threshold: float = 0.32, max_seconds: float | None = None,
               max_cuts: int = 400) -> list[dict]:
    """基于 ffmpeg scene 分数找画面切换点。"""
    args = [ffmpeg(), "-hide_banner", "-loglevel", "info", "-i", path]
    if max_seconds:
        args += ["-t", f"{max_seconds:.1f}"]
    args += ["-filter:v", f"select='gt(scene,{threshold})',showinfo",
             "-f", "null", "-"]
    proc = _run(args, timeout=900)
    cuts = []
    for line in (proc.stderr or "").splitlines():
        if "pts_time:" not in line:
            continue
        m = re.search(r"pts_time:\s*([0-9.]+)", line)
        if not m:
            continue
        t = float(m.group(1))
        if cuts and t - cuts[-1]["t"] < 1.0:
            continue
        cuts.append({"t": round(t, 2), "score": 1.0})
        if len(cuts) >= max_cuts:
            break
    return cuts


def frame_at(path: str, t: float, dest: str, width: int = 960) -> dict:
    """抽一帧。先 -ss 再 -i，定位快且足够准。"""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    args = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{max(0, t):.2f}", "-i", path, "-frames:v", "1",
            "-vf", f"scale={width}:-2", "-q:v", "3", dest]
    _run(args, timeout=120)
    if not os.path.exists(dest):
        return {"ok": False, "t": t}
    return {"ok": True, "t": round(t, 2), "path": dest,
            "bytes": os.path.getsize(dest)}


def thumbs(path: str, dest_dir: str, every: float = 60.0, width: int = 320,
           max_n: int = 40) -> list[dict]:
    os.makedirs(dest_dir, exist_ok=True)
    dur = duration(path)
    out = []
    t = 1.0
    while t < dur and len(out) < max_n:
        dest = os.path.join(dest_dir, f"thumb_{int(t):05d}.jpg")
        r = frame_at(path, t, dest, width=width)
        if r.get("ok"):
            out.append(r)
        t += every
    return out
