"""把本轮 search API 取到的 11 个仓库快照并入 reference-repos.json。"""
import json
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "docs", "research", "reference-repos.json")

EXTRA = {
    "getzep/graphiti": ("memory", 33198, "Apache-2.0", "2026-11-27", False, "Python", 587, 89),
    "mem0ai/mem0": ("memory", 69662, "Apache-2.0", "2026-11-27", False, "Python", 1041, 91),
    "letta-ai/letta": ("memory", 25597, "Apache-2.0", "2026-10-18", False, None, 1, 96),
    "facebookresearch/faiss": ("retrieval", 41978, "MIT", "2026-11-30", False, "C++", 413, 88),
    "khoj-ai/khoj": ("memory", 38294, "AGPL-3.0", "2026-08-02", False, "Python", 181, 74),
    "neo4j/neo4j": ("graph", 17514, "GPL-3.0", "2026-11-23", False, "Java", 261, 81),
    "FalkorDB/FalkorDB": ("graph", 10569, "NOASSERTION", "2026-11-30", False, "Rust", 890, 64),
    "asg017/sqlite-vec": ("retrieval", 8290, "Apache-2.0", "2026-05-18", False, "C", 252, 79),
    "basicmachines-co/basic-memory": ("memory", 4783, "AGPL-3.0", "2026-11-29", False, "Python", 85, 85),
    "kuzudb/kuzu": ("graph", 4021, "MIT", "2025-10-10", True, "C++", 329, 33),
    "open-spaced-repetition/py-fsrs": ("srs", 542, "MIT", "2026-11-29", False, "Python", 0, 92),
}


def score(stars, lic, days, archived, issues) -> float:
    import math
    activity = max(0.0, 1 - days / 365) * (0.0 if archived else 1.0)
    adoption = min(1.0, math.log10(max(1, stars)) / 4)
    maintain = 0.0 if archived else max(0.0, 1 - min(1.0, issues / max(50, stars * 0.1)))
    lico = 1.0 if lic in ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
                          "ISC", "MPL-2.0") else (0.0 if lic in (
                              "GPL-2.0", "GPL-3.0", "AGPL-3.0") else 0.5)
    return round(activity * .40 + adoption * .25 + maintain * .20 + lico * .15, 2)


def main() -> None:
    d = json.load(open(P, encoding="utf-8"))
    import datetime as dt
    today = dt.date(2026, 11, 30)
    for repo, (cat, stars, lic, pushed, archived, lang, issues, size) in EXTRA.items():
        days = (today - dt.date.fromisoformat(pushed)).days
        d["items"][repo] = {
            "cat": cat, "full_name": repo, "stars": stars, "license": lic,
            "pushed_at": pushed, "archived": archived, "language": lang,
            "open_issues": issues, "size_kb": size,
            "score": score(stars, lic, days, archived, issues),
            "source": "api.github.com search 快照",
        }
    d["note"] = d.get("note", "") + " 其中 11 个来自 search API 快照，其余来自 /repos 快照；限流导致部分仓库未取数。"
    json.dump(d, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("items", len(d["items"]), "failed", len(d.get("failed") or []))


if __name__ == "__main__":
    main()
