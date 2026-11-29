"""探测 DeepSeek 接口可用性（不打印任何密钥）。"""
import json
import os
import re
import sys
import urllib.request

CRED = os.path.join(os.path.expanduser("~"), ".dsh", ".credentials.yaml")


def load_key():
    if os.environ.get("YISHI_LLM_KEY"):
        return os.environ["YISHI_LLM_KEY"].strip()
    if not os.path.exists(CRED):
        return None
    txt = open(CRED, encoding="utf-8", errors="replace").read()
    m = re.search(r"DEEPSEEK_API_KEY\s*:\s*['\"]?([A-Za-z0-9\-_\.]{16,})", txt)
    return m.group(1) if m else None


def main():
    key = load_key()
    print("key found:", bool(key), "len:", len(key) if key else 0)
    if not key:
        print("没有可用的 DeepSeek 密钥")
        return
    body = {
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": "用一句话说明水族箱里硝化细菌的作用。"}],
        "max_tokens": 120,
        "temperature": 0.3,
    }
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            d = json.loads(resp.read().decode())
        print("status:", resp.status, "model:", d.get("model"))
        print("reply:", d["choices"][0]["message"]["content"][:200])
        print("usage:", d.get("usage"))
    except Exception as exc:
        print("ERR", type(exc).__name__, exc)


if __name__ == "__main__":
    main()
