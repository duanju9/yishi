"""实验用：把片段（可选区间）按固定间隔拼成联系表，供人工/模型目视标注。"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.pipeline import media  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))


def sheet(path: str, dest: str, every: float, start: float = 0.0,
          end: float | None = None, cols: int = 6, width: int = 320,
          rows: int | None = None) -> str:
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    dur = (end - start) if end else None
    n = int(dur / every) if dur else 48
    rows = rows or max(1, (n + cols - 1) // cols)
    vf = (
        f"fps=1/{every},scale={width}:-2,"
        "drawtext=text='%{pts\\:hms}':x=4:y=4:fontsize=14:fontcolor=yellow:"
        "box=1:boxcolor=black@0.6,"
        f"tile={cols}x{rows}"
    )
    args = [media.ffmpeg(), "-y", "-v", "error"]
    if start:
        args += ["-ss", f"{start}"]
    args += ["-i", path]
    if dur:
        args += ["-t", f"{dur}"]
    args += ["-vf", vf, "-frames:v", "1", dest]
    proc = subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr[-500:])
    return dest


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("clip")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--every", type=float, default=4.0)
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--width", type=int, default=320)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    tag = os.path.splitext(os.path.basename(a.clip))[0]
    suffix = a.tag or f"_{int(a.start)}_{int(a.end or 0)}_{int(a.every)}s"
    out = os.path.join(ROOT, "sheets", f"{tag}{suffix}.jpg")
    print(sheet(a.clip, out, a.every, a.start, a.end, a.cols, a.width),
          os.path.getsize(out) // 1024, "KB")
