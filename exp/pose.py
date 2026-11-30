"""实验用：轻量姿态检测（MediaPipe PoseLandmarker）+ 姿态描述子。

不属于产品代码。仅用于验证「轻量姿态检测 + 按需视觉复核」这条路线的成本与准确率。
"""
from __future__ import annotations

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
# MediaPipe 的 C++ 层打不开含中文的路径（Windows 已知坑），模型放纯英文目录。
MODEL = os.environ.get("POSE_MODEL") or os.path.join(
    os.path.expanduser("~"), "yishi-exp-models", "pose_landmarker_full.task")

# MediaPipe 33 点的名字（索引固定）
NAMES = ["nose", "l_eye_in", "l_eye", "l_eye_out", "r_eye_in", "r_eye", "r_eye_out",
         "l_ear", "r_ear", "mouth_l", "mouth_r", "l_shoulder", "r_shoulder",
         "l_elbow", "r_elbow", "l_wrist", "r_wrist", "l_pinky", "r_pinky",
         "l_index", "r_index", "l_thumb", "r_thumb", "l_hip", "r_hip",
         "l_knee", "r_knee", "l_ankle", "r_ankle", "l_heel", "r_heel",
         "l_foot", "r_foot"]
CORE = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]   # 肩肘腕髋膝踝


def _lm():
    from mediapipe.tasks.python import vision, BaseOptions
    opts = vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=MODEL),
        running_mode=vision.RunningMode.IMAGE,
        num_poses=1,
        min_pose_detection_confidence=0.4,
        min_pose_presence_confidence=0.4,
    )
    return vision.PoseLandmarker.create_from_options(opts)


def descriptor(lms) -> dict:
    """把 33 点压成一个可比较的描述子：髋中心为原点、躯干长度归一、髋线转正。"""
    pts = np.array([[l.x, l.y] for l in lms], dtype=float)
    vis = np.array([getattr(l, "visibility", 1.0) for l in lms], dtype=float)
    w = np.array([[l.x, l.y, l.z] for l in lms], dtype=float)
    hip = (pts[23] + pts[24]) / 2
    sh = (pts[11] + pts[12]) / 2
    torso = float(np.linalg.norm(sh - hip)) or 1e-6
    q = (pts - hip) / torso
    ang = math.atan2(q[24][1] - q[23][1], q[24][0] - q[23][0])
    c, s = math.cos(-ang), math.sin(-ang)
    rot = np.array([[c, -s], [s, c]])
    q = q @ rot.T
    wq = (w - (w[23] + w[24]) / 2) / (np.linalg.norm(w[11] - w[23]) or 1e-6)
    return {
        "xy": q.reshape(-1).round(4).tolist(),
        "world": wq.reshape(-1).round(4).tolist(),
        "vis": vis.round(3).tolist(),
        "torso_px": round(torso, 1),
        "bbox": [float(pts[:, 0].min()), float(pts[:, 1].min()),
                 float(pts[:, 0].max()), float(pts[:, 1].max())],
    }


def dist(a: dict, b: dict, min_vis: float = 0.55) -> float:
    """按可见核心点做加权平均欧氏距离（描述子已归一化，单位≈躯干长度）。"""
    if not a or not b:
        return 9.9
    qa, qb = np.array(a["xy"]).reshape(-1, 2), np.array(b["xy"]).reshape(-1, 2)
    va, vb = np.array(a["vis"]), np.array(b["vis"])
    idx = [i for i in CORE if va[i] >= min_vis and vb[i] >= min_vis]
    if len(idx) < 4:
        return 9.9
    d = np.linalg.norm(qa[idx] - qb[idx], axis=1)
    return float(d.mean())


def scan(clip: str, fps: float = 2.0, t0: float = 0.0, t1: float | None = None,
         out: str | None = None) -> list[dict]:
    """逐帧（抽到 fps）跑姿态检测，返回每个采样点的姿态描述子。"""
    cap = cv2.VideoCapture(clip)
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT) / src_fps
    t1 = min(t1 or total, total)
    step = max(1, int(round(src_fps / fps)))
    lm = _lm()
    rows = []
    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = frame_idx / src_fps
        if t < t0:
            frame_idx += 1
            continue
        if t > t1:
            break
        if frame_idx % step == 0:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            import mediapipe as mp
            img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = lm.detect(img)
            if res.pose_landmarks:
                d = descriptor(res.pose_landmarks[0])
                row = {"t": round(t, 2), "ok": 1, "w": frame.shape[1], "h": frame.shape[0]}
                row.update(d)
            else:
                row = {"t": round(t, 2), "ok": 0, "w": frame.shape[1], "h": frame.shape[0]}
            rows.append(row)
        frame_idx += 1
    cap.release()
    lm.close()
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False)
    return rows


def changes(rows: list[dict], tau: float = 0.16, gap: float = 1.0) -> list[dict]:
    """姿态变化点：与上一次有效检测的描述子距离超过 tau。"""
    out, last = [], None
    for r in rows:
        if not r.get("ok"):
            continue
        if last is not None:
            d = dist(last, r)
            if d >= tau and (not out or r["t"] - out[-1]["t"] >= gap):
                out.append({"t": r["t"], "d": round(d, 3)})
        last = r
    return out


if __name__ == "__main__":
    clip = sys.argv[1]
    t0 = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
    t1 = float(sys.argv[3]) if len(sys.argv) > 3 else None
    rows = scan(clip, 2.0, t0, t1)
    ok = [r for r in rows if r.get("ok")]
    print(clip, "samples", len(rows), "pose_ok", len(ok), "detect_rate",
          round(len(ok) / max(1, len(rows)), 2))
    for c in changes(rows)[:15]:
        print("  change", c)
