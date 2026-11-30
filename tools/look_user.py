"""看看 SAOS-3624 这个账号下有什么。"""

import json
import os
import subprocess
import urllib.error
import urllib.request

API = "https://api.github.com"
USER = "SAOS-3624"


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=25,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def get(path, tk):
    req = urllib.request.Request(API + path, headers={
        "Authorization": f"token {tk}", "Accept": "application/vnd.github+json",
        "User-Agent": "yishi-research"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return {"__err": e.code, "msg": e.read().decode()[:200]}


tk = token()
me = get(f"/users/{USER}", tk)
print("用户:", me.get("login"), "| 仓库", me.get("public_repos"), "| 注册", me.get("created_at", "")[:10])
print("bio:", (me.get("bio") or "")[:120])
print()

repos = get(f"/users/{USER}/repos?sort=updated&per_page=30", tk)
if isinstance(repos, dict):
    print("ERR", repos)
    raise SystemExit
for r in repos:
    print("%-38s ★%-4s %-8s %s" % (r["name"], r["stargazers_count"], r.get("language") or "-",
                                   (r.get("description") or "")[:70]))
    print("     updated", r["updated_at"][:10], "| topics:", ",".join(r.get("topics") or [])[:60])
