"""分镜/量测的回归测试。

这里的每一条都对应一个真实踩过的坑：

· test_motion_covers_full_video —— vision.probe 曾把逐帧运动截断到 4000 帧，
  391 秒的视频只覆盖前 133 秒，长视频后半段数据全空，直到做"演示段成章"才炸出来。
· test_snap_moves_boundary_to_cut —— 章节边界应当吸附到最近的镜头切点。
· test_snap_merges_short_chapter —— 过短的章节要并进相邻章。
· test_storyboard_cell_width_follows_duration —— 长镜头格子宽，快闪格子窄。
"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

from pipeline import chapters as chap  # noqa: E402
from pipeline import media, vision  # noqa: E402


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    """生成一段 12 秒的测试视频（带画面变化）。"""
    if not media.available():
        pytest.skip("没有可用的 ffmpeg")
    d = tmp_path_factory.mktemp("clip")
    path = str(d / "t.mp4")
    # testsrc 每秒都在变；再叠加一个大的亮度跳变用来制造切点
    import subprocess
    subprocess.run([media.ffmpeg(), "-y", "-v", "error", "-f", "lavfi",
                    "-i", "testsrc=size=320x180:rate=15:duration=12",
                    "-pix_fmt", "yuv420p", path], check=True, timeout=120)
    return path


def test_motion_covers_full_video(clip):
    """运动数据必须覆盖到结尾，不能只覆盖前一段。"""
    pb = vision.probe(clip)
    assert pb["frames"] > 0
    assert pb["motion"], "没有任何运动数据"
    last = pb["motion"][-1]["t"]
    assert last >= pb["duration"] - 2.0, (
        f"运动只覆盖到 {last:.1f}s，视频长 {pb['duration']:.1f}s —— 长视频会被截断")


def test_snap_moves_boundary_to_cut():
    chs = [{"title": "a", "start": 0.0, "end": 10.0},
           {"title": "b", "start": 10.6, "end": 20.0}]
    out = chap.snap(chs, cuts=[1.0, 10.9, 18.0])
    assert out[1]["start"] == pytest.approx(10.9, abs=0.01)
    assert out[0]["end"] == pytest.approx(10.9, abs=0.01)


def test_snap_merges_short_chapter():
    chs = [{"title": "a", "start": 0.0, "end": 20.0},
           {"title": "b", "start": 20.0, "end": 24.0},   # 只有 4 秒
           {"title": "c", "start": 24.0, "end": 40.0}]
    out = chap.snap(chs, cuts=[], min_len=9.0)
    assert len(out) == 2
    assert out[0]["end"] == pytest.approx(24.0)


def test_storyboard_cell_width_follows_duration(clip):
    """一格的宽度应当随时长增长：长镜头占满，快闪只占一小条。"""
    pb = vision.probe(clip)
    # 人为制造切点：2 秒处切一刀，得到 2 秒 + 10 秒两个镜头
    pb = dict(pb)
    pb["cuts"] = [{"t": 2.0, "score": 0.9}]
    r = vision.storyboard(clip, pb, 0.0, pb["duration"], max_frames=6,
                          dest=os.path.join(ROOT, "tests", "_sb.jpg"))
    assert r["ok"], r
    cells = sorted(r["cells"], key=lambda c: c["dur"])
    assert len(cells) >= 2
    assert cells[-1]["w"] > cells[0]["w"], (
        f"长镜头({cells[-1]['dur']}s)宽 {cells[-1]['w']}，"
        f"短镜头({cells[0]['dur']}s)宽 {cells[0]['w']} —— 宽度没跟时长走")
    os.remove(os.path.join(ROOT, "tests", "_sb.jpg"))
