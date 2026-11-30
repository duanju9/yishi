"""开启 GitHub Pages（main 根目录），打印站点地址。"""
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

REPO = "duanju9/yishi"
API = "https://api.github.com"


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=25,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def call(method, path, tk, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": f"token {tk}", "Accept": "application/vnd.github+json",
        "User-Agent": "yishi-pages", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}


def main():
    tk = token()
    st, cur = call("GET", f"/repos/{REPO}/pages", tk)
    print("current pages:", st, (cur or {}).get("html_url"))
    if st == 404:
        st, res = call("POST", f"/repos/{REPO}/pages", tk,
                       {"source": {"branch": "main", "path": "/"}})
        print("create:", st, res.get("html_url") or res.get("message"))
    elif st == 200:
        st2, res = call("PUT", f"/repos/{REPO}/pages", tk,
                        {"source": {"branch": "main", "path": "/"}})
        print("update:", st2, res.get("html_url") or res.get("message"))
    else:
        print("unexpected:", st, cur)
        return

    for i in range(20):
        time.sleep(8)
        st, d = call("GET", f"/repos/{REPO}/pages", tk)
        if st != 200:
            print("poll", st)
            continue
        print("  status:", d.get("status"), "| url:", d.get("html_url"))
        if d.get("status") == "built":
            break


if __name__ == "__main__":
    main()
