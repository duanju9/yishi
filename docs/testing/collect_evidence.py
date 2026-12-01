"""验收证据采集：只读取验收库，输出可核对的指标。"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(ROOT, "data", "yishi.db")
sys.path.insert(0, os.path.join(ROOT, "app"))


def ro(path=DB):
    c = sqlite3.connect(f"file:{path.replace(chr(92), '/')}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def main():
    c = ro()
    out = {}
    out["resources"] = [dict(r) for r in c.execute(
        "select bvid,page,title,status,analyzer,chapters,knowledge,duration,transcript_source,conflicts "
        "from resources order by bvid,page")]
    out["counts"] = {t: c.execute(f"select count(*) from {t}").fetchone()[0]
                     for t in ("resources", "segments", "knowledge", "evidence", "events",
                               "relations", "claim_variants")}

    # 证据覆盖：claim 的 t 是否落在所属 segment 区间
    bad = []
    for k in c.execute("select k.id,k.statement,k.t,s.start,s.end from knowledge k "
                       "left join segments s on s.id=k.segment_id"):
        if k["start"] is None or not (k["start"] <= (k["t"] or 0) <= k["end"]):
            bad.append(dict(k))
    out["evidence_out_of_range"] = len(bad)
    out["evidence_samples_bad"] = bad[:5]

    # 规则兜底时 claim 是否为字幕原文子串
    verbatim = nonverbatim = 0
    for k in c.execute("select k.statement,s.text,r.analyzer from knowledge k "
                       "join segments s on s.id=k.segment_id join resources r on r.id=k.resource_id "
                       "where r.analyzer='rules'"):
        if (k["statement"] or "") in (k["text"] or ""):
            verbatim += 1
        else:
            nonverbatim += 1
    out["rules_verbatim"] = {"in_subtitle": verbatim, "not_in_subtitle": nonverbatim}

    # 树与冲突
    import engine
    st = engine.load_state()
    out["tree"] = {"nodes": len(st["nodes"]), "branches": len(st["branches"]),
                   "events": len(st.get("events") or [])}
    conflicts = []
    for n in st["nodes"]:
        for cf in n.get("conflicts") or []:
            conflicts.append({"node": n["id"], "a": cf.get("a"), "b": cf.get("b"),
                              "why": cf.get("why")})
    out["conflicts"] = conflicts

    # 归并：一条 claim 多来源
    multi = [dict(r) for r in c.execute(
        "select statement, count(*) n from knowledge group by statement having n > 1")]
    out["duplicate_statements"] = multi

    # 来源可追溯：claim -> resource/segment 是否能连上
    orphan = c.execute("select count(*) from knowledge k left join resources r on r.id=k.resource_id "
                       "where r.id is null").fetchone()[0]
    out["orphan_claims"] = orphan

    print(json.dumps(out, ensure_ascii=False, indent=2))
    c.close()


if __name__ == "__main__":
    main()
