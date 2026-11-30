"""在 GitHub 上找这几类项目，打印基本信息。"""
import json
import urllib.parse
import urllib.request

QUERIES = [
    "wikillm",
    "codex-history-ingest",
    "obsidian codex agent",
    "obsidian second brain codex",
    "obsidian wiki agent skill",
]


def search(q, per_page=6):
    url = ("https://api.github.com/search/repositories?q="
           + urllib.parse.quote(q) + f"&sort=stars&per_page={per_page}")
    req = urllib.request.Request(url, headers={"User-Agent": "yishi-research",
                                               "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode())
    except Exception as exc:
        return {"__err": str(exc)}


for q in QUERIES:
    d = search(q)
    print("=" * 70)
    print("query:", q)
    if "__err" in d:
        print("  ERR", d["__err"])
        continue
    for it in (d.get("items") or [])[:6]:
        print("  %-42s ★%-5s %s" % (it["full_name"], it["stargazers_count"],
                                    (it.get("description") or "")[:70]))
