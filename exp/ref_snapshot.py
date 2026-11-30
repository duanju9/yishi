"""实验/文档用：抓一批仓库的 GitHub 快照（stars / license / pushed_at / archived）。

只用于生成 docs/research/REFERENCE-LIBRARY.md 与 reference-repos.json，
不属于产品代码，不进 deps 白名单。打分口径与 tools/gate.py oss 保持一致，
方便以后恢复 api.github.com 直连时对照。

用法：python exp/ref_snapshot.py      （需要 api.github.com 可达，60 次/小时/IP）
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(ROOT, "docs", "research", "reference-repos.json")
UA = "yishi-ref-snapshot"

REPOS = {
    # A/B：视频、视觉、姿态、ASR、OCR、本地 VLM
    "breakthrough/PySceneDetect": "video",
    "FFmpeg/FFmpeg": "video",
    "PaddlePaddle/PaddleOCR": "vision",
    "RapidAI/RapidOCR": "vision",
    "google-ai-edge/mediapipe": "pose",
    "open-mmlab/mmpose": "pose",
    "kennymckormick/pyskl": "pose",
    "ultralytics/ultralytics": "pose",
    "openpifpaf/openpifpaf": "pose",
    "openai/whisper": "asr",
    "ggml-org/whisper.cpp": "asr",
    "SYSTRAN/faster-whisper": "asr",
    "m-bain/whisperX": "asr",
    "modelscope/FunASR": "asr",
    "snakers4/silero-vad": "asr",
    "QwenLM/Qwen2.5-VL": "vlm",
    "OpenGVLab/InternVL": "vlm",
    "OpenBMB/MiniCPM-V": "vlm",
    "haotian-liu/LLaVA": "vlm",
    "vllm-project/vllm": "vlm",
    "ggml-org/llama.cpp": "vlm",
    "ollama/ollama": "vlm",
    "facebookresearch/decord": "video",
    "PyAV-Org/PyAV": "video",
    "Zulko/moviepy": "video",
    # C：记忆、图谱、检索、复习
    "getzep/graphiti": "memory",
    "mem0ai/mem0": "memory",
    "letta-ai/letta": "memory",
    "topoteretes/cognee": "memory",
    "WujiangXu/A-mem": "memory",
    "OSU-NLP-Group/HippoRAG": "memory",
    "basicmachines-co/basic-memory": "memory",
    "khoj-ai/khoj": "memory",
    "kuzudb/kuzu": "graph",
    "neo4j/neo4j": "graph",
    "FalkorDB/FalkorDB": "graph",
    "asg017/sqlite-vec": "retrieval",
    "facebookresearch/faiss": "retrieval",
    "nmslib/hnswlib": "retrieval",
    "unum-cloud/usearch": "retrieval",
    "chroma-core/chroma": "retrieval",
    "lancedb/lancedb": "retrieval",
    "FlagOpen/FlagEmbedding": "retrieval",
    "UKPLab/sentence-transformers": "retrieval",
    "tantivy-search/tantivy": "retrieval",
    "open-spaced-repetition/py-fsrs": "srs",
    "open-spaced-repetition/fsrs4anki": "srs",
}


def gh(path: str) -> dict:
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def score(d: dict) -> tuple[float, str]:
    stars = d.get("stargazers_count", 0)
    archived = bool(d.get("archived"))
    lic = ((d.get("license") or {}).get("spdx_id") or "NOASSERTION")
    pushed = d.get("pushed_at") or ""
    issues = d.get("open_issues_count", 0)
    days = 9999
    if pushed:
        try:
            t = dt.datetime.strptime(pushed[:10], "%Y-%m-%d")
            days = (dt.datetime.utcnow() - t).days
        except ValueError:
            pass
    activity = max(0.0, 1 - days / 365) * (0.0 if archived else 1.0)
    adoption = min(1.0, math.log10(max(1, stars)) / 4)
    maintain = 0.0 if archived else max(0.0, 1 - min(1.0, issues / max(50, stars * 0.1)))
    lico = 1.0 if lic in ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
                          "ISC", "MPL-2.0") else (0.0 if lic in (
                              "GPL-2.0", "GPL-3.0", "AGPL-3.0") else 0.5)
    return round(activity * .40 + adoption * .25 + maintain * .20 + lico * .15, 2), lic


def main() -> None:
    out, failed = {}, []
    for i, (repo, cat) in enumerate(REPOS.items(), 1):
        try:
            d = gh(f"/repos/{repo}")
        except urllib.error.HTTPError as exc:
            failed.append([repo, f"HTTP {exc.code}"])
            print(f"{repo}\tFAIL\t{exc.code}", flush=True)
            time.sleep(1)
            continue
        except Exception as exc:  # noqa: BLE001
            failed.append([repo, str(exc)[:60]])
            print(f"{repo}\tFAIL\t{exc}", flush=True)
            continue
        s, lic = score(d)
        out[repo] = {
            "cat": cat, "full_name": d.get("full_name"), "stars": d.get("stargazers_count"),
            "license": lic, "pushed_at": (d.get("pushed_at") or "")[:10],
            "archived": bool(d.get("archived")), "language": d.get("language"),
            "open_issues": d.get("open_issues_count"), "size_kb": d.get("size"),
            "score": s,
        }
        print(f"{repo}\t{out[repo]['stars']}\t{lic}\t{out[repo]['pushed_at']}\t"
              f"{'ARCHIVED' if out[repo]['archived'] else '-'}\t{s}", flush=True)
        time.sleep(0.15)

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump({"accessed_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                   "source": "api.github.com /repos/{owner}/{repo}",
                   "items": out, "failed": failed}, fh, ensure_ascii=False, indent=1)
    print(f"\nwrote {OUT_JSON}  ok={len(out)} fail={len(failed)}")


if __name__ == "__main__":
    main()
