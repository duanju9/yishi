"""验证：DeepSeek chat 接口是否接受图像输入，并返回 usage。"""
from __future__ import annotations

import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipeline import llm  # noqa: E402


def data_uri(path: str) -> str:
    with open(path, "rb") as fh:
        b = base64.b64encode(fh.read()).decode()
    return "data:image/jpeg;base64," + b


def ask(model: str, images: list[str], prompt: str, detail: str = "low") -> dict:
    content = [{"type": "text", "text": prompt}]
    for p in images:
        content.append({"type": "image_url",
                        "image_url": {"url": data_uri(p), "detail": detail}})
    payload = {"model": model, "messages": [{"role": "user", "content": content}],
               "max_tokens": 200, "temperature": 0}
    endpoint = os.environ.get("YISHI_LLM_ENDPOINT", "https://api.deepseek.com/chat/completions")
    import urllib.request
    req = urllib.request.Request(endpoint, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {llm._key()}"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        d = json.loads(resp.read().decode())
    return d


if __name__ == "__main__":
    img = sys.argv[1]
    for model in ("deepseek-chat", "deepseek-flash"):
        try:
            d = ask(model, [img], "这张图里有几个人？用一句话回答。")
            msg = d["choices"][0]["message"]["content"]
            print(model, "OK usage=", d.get("usage"), "answer=", msg[:80])
        except Exception as exc:
            body = ""
            if hasattr(exc, "read"):
                body = exc.read().decode("utf-8", "replace")[:300]
            print(model, "ERR", type(exc).__name__, str(exc)[:120], body)
