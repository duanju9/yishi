"""实验用：真实调用 DeepSeek 视觉接口（同一模型、同一批样本），记录 usage 与延迟。

统一走 chat/completions，图像用 data URI。每次调用把 (prompt, 图) 的结果缓存进 jsonl，
重跑不重复花钱。
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipeline import llm  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, "vlm_cache.jsonl")
MODEL = os.environ.get("YISHI_VLM_MODEL", "deepseek-flash")
ENDPOINT = os.environ.get("YISHI_LLM_ENDPOINT", "https://api.deepseek.com/chat/completions")

_lock = threading.Lock()
_cache: dict[str, dict] | None = None


def _key_of(prompt: str, paths: list[str]) -> str:
    h = hashlib.sha256(prompt.encode())
    for p in paths:
        with open(p, "rb") as fh:
            h.update(hashlib.md5(fh.read()).digest())
    return h.hexdigest()[:24]


def _load_cache() -> dict[str, dict]:
    global _cache
    if _cache is not None:
        return _cache
    _cache = {}
    if os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                    _cache[row["k"]] = row
                except Exception:
                    continue
    return _cache


def _data_uri(path: str) -> str:
    with open(path, "rb") as fh:
        return "data:image/jpeg;base64," + base64.b64encode(fh.read()).decode()


def _ask(prompt: str, paths: list[str], max_tokens: int = 160,
         detail: str = "low") -> dict:
    content: list[dict] = [{"type": "text", "text": prompt}]
    for p in paths:
        content.append({"type": "image_url",
                        "image_url": {"url": _data_uri(p), "detail": detail}})
    payload = {"model": MODEL, "temperature": 0,
               "messages": [{"role": "user", "content": content}],
               "max_tokens": max_tokens,
               "thinking": {"type": "disabled"}}
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {llm._key()}"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=180) as resp:
        d = json.loads(resp.read().decode())
    dt = time.time() - t0
    msg = (d.get("choices") or [{}])[0].get("message") or {}
    return {"text": msg.get("content") or "", "usage": d.get("usage") or {},
            "latency": round(dt, 3), "model": d.get("model") or MODEL}


def call(kind: str, prompt: str, paths: list[str], max_tokens: int = 160,
         retries: int = 3) -> dict:
    c = _load_cache()
    k = _key_of(prompt, paths)
    if k in c:
        return dict(c[k], cached=True)
    last = None
    for i in range(retries):
        try:
            r = _ask(prompt, paths, max_tokens)
            row = {"k": k, "kind": kind, "paths": [os.path.basename(p) for p in paths],
                   "text": r["text"], "usage": r["usage"],
                   "latency": r["latency"], "model": r["model"], "t": time.time()}
            with _lock:
                c[k] = row
                with open(CACHE, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            return dict(row, cached=False)
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code} {exc.read()[:200]!r}"
            if exc.code in (429, 500, 502, 503):
                time.sleep(2 + i * 3)
                continue
            break
        except Exception as exc:
            last = f"{type(exc).__name__}: {exc}"
            time.sleep(1 + i * 2)
    return {"k": k, "kind": kind, "error": str(last), "usage": {}, "latency": 0}


def parse_json(text: str) -> dict:
    import re
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return {}
    return {}


GATE_PROMPT = (
    "这是一段人像摄影教学视频的截图。判断画面里有没有『正在被示范的摆姿主体』——"
    "一个完整的人（至少到膝盖，最好到脚），身体在做某个明确的摆拍姿势。"
    "说话的主播面对面特写不算；翻拍的照片、杂志图、幻灯片上的模特算。"
    "严格输出 JSON，不要解释："
    '{"subject":true|false,"full_body":true|false,"static":true|false,'
    '"desc":"不超过12个字的姿势描述"}'
)

PAIR_PROMPT = (
    "这两张图分别截自不同的人像摄影教学视频，每张里都有一个正在被示范的摆姿主体。"
    "请比较两张图里主体的姿势本身（忽略人物、服装、背景、机位远近）：\n"
    "- same：手/腿/躯干/头的相对关系基本一致，是同一种摆姿\n"
    "- near：只差一两个关节或角度（例如手从腰移到腿上、头多转 15 度）\n"
    "- different：明显不是一种姿势（例如站 vs 坐、正面 vs 侧身）\n"
    "严格输出 JSON："
    '{"verdict":"same|near|different","why":"不超过20字","diff":"不超过12字"}'
)


if __name__ == "__main__":
    # 冒烟测试：单图门控 + 双图比较
    a, b = sys.argv[1], sys.argv[2]
    r1 = call("gate", GATE_PROMPT, [a])
    print("gate", r1.get("usage"), r1.get("latency"), r1.get("text")[:120])
    r2 = call("pair", PAIR_PROMPT, [a, b])
    print("pair", r2.get("usage"), r2.get("latency"), r2.get("text")[:160])
