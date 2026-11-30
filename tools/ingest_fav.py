"""把一个公开 B 站收藏夹里的视频批量排进摄入队列。

用法：
    python tools/ingest_fav.py --fid 2198835806 --limit 13
    python tools/ingest_fav.py --fid 2198835806 --limit 13 --seconds 150 --keyword 姿势

只用公开接口 `x/v3/fav/resource/list`（不需要登录态）；拿不到就如实报错，不绕访问控制。
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0 Safari/537.36"
LIST_API = ("https://api.bilibili.com/x/v3/fav/resource/list"
            "?media_id={fid}&pn={pn}&ps=20&platform=web")
POST_API = "{base}/api/resources"


def fetch(fid: int) -> list[dict]:
    out, pn = [], 1
    while pn <= 5:
        req = urllib.request.Request(
            LIST_API.format(fid=fid, pn=pn),
            headers={"User-Agent": UA, "Referer": f"https://space.bilibili.com/{fid}/favlist"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode())
        if d.get("code") != 0:
            raise RuntimeError(f"收藏夹接口返回 {d.get('code')}: {d.get('message')}")
        data = d.get("data") or {}
        for m in data.get("medias") or []:
            out.append({"bvid": m.get("bvid"), "title": m.get("title"),
                        "dur": m.get("duration"), "up": (m.get("upper") or {}).get("name")})
        if not data.get("has_more"):
            break
        pn += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fid", type=int, required=True)
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--seconds", type=int, default=180)
    ap.add_argument("--keyword", default="")
    ap.add_argument("--base", default="http://127.0.0.1:8902")
    a = ap.parse_args()

    items = fetch(a.fid)
    if a.keyword:
        items = [i for i in items if a.keyword in (i["title"] or "")]
    items = items[:a.limit]
    print(f"收藏夹共取到 {len(items)} 条，开始入队")
    for i in items:
        body = json.dumps({"url": "https://www.bilibili.com/video/" + i["bvid"],
                           "page": 1, "seconds": min(a.seconds, max(5, i["dur"] or a.seconds))}
                          ).encode()
        req = urllib.request.Request(POST_API.format(base=a.base), data=body,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read())
            print(f"  {i['bvid']} {j.get('ok')} {j.get('id')} {i['title'][:28]}")
        except Exception as exc:  # noqa: BLE001
            print(f"  {i['bvid']} 失败：{exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
