"""B 站资源访问：元数据 / 分P / 字幕 / 播放流。

只使用公开接口，不读取任何 Cookie，不绕过登录与访问控制。
拿不到的内容就如实报告拿不到。
"""

from __future__ import annotations

import gzip
import json
import os
import re
import time
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.bilibili.com/",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
}
STREAM_HEADERS = {"User-Agent": UA, "Referer": "https://www.bilibili.com/"}

BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
AV_RE = re.compile(r"(?:av|AV)(\d+)")

# 手机端「分享」出来的是整段话：标题 + 短链。先把链接抠出来。
URL_RE = re.compile(r"https?://[^\s\u4e00-\u9fa5，。！？、；：）】》」』]+")
BARE_RE = re.compile(r"(?:^|\s)((?:b23\.tv|bili2233\.cn|bilibili\.com|m\.bilibili\.com)/[A-Za-z0-9_\-./?=&%]+)")
SHORT_HOSTS = ("b23.tv", "bili2233.cn")


def extract_url(text: str) -> str:
    """从一段分享文本里抠出真正的链接。"""
    text = (text or "").strip()
    if not text:
        return ""
    m = URL_RE.search(text)
    if m:
        return m.group(0).rstrip("）)。，,、；;】」』\"'")
    m = BARE_RE.search(text)
    if m:
        return "https://" + m.group(1).rstrip("）)。，,、；;】」』")
    # 单个 BV 号也能用
    m = BV_RE.search(text)
    if m and len(text) <= 40:
        return "https://www.bilibili.com/video/" + m.group(1)
    return text


class BiliError(Exception):
    pass


def _get(url: str, timeout: int = 15, raw: bool = False):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
        if raw:
            return data, resp
        return json.loads(data.decode("utf-8", "replace"))


def resolve(url: str) -> str:
    """b23.tv / bili2233.cn 短链 → 长链。"""
    url = (url or "").strip()
    if any(h in url for h in SHORT_HOSTS):
        if not url.startswith("http"):
            url = "https://" + url.lstrip("/")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=12) as resp:
                return resp.geturl()
        except Exception:
            return url
    return url


def parse_ids(url: str) -> tuple[str | None, str | None, int]:
    url = resolve(extract_url(url))
    m = BV_RE.search(url)
    bv = m.group(1) if m else None
    av = AV_RE.search(url)
    aid = av.group(1) if av else None
    page = None
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    if "p" in q:
        try:
            page = int(q["p"][0])
        except ValueError:
            page = None
    return bv, aid, page


def view(url_or_id: str) -> dict:
    bv, aid, page = parse_ids(url_or_id)
    if not bv and not aid:
        raise BiliError("没认出 BV 号或 av 号")
    q = f"bvid={bv}" if bv else f"aid={aid}"
    j = _get(f"https://api.bilibili.com/x/web-interface/view?{q}")
    if j.get("code") != 0:
        raise BiliError(f"接口返回 {j.get('code')}: {j.get('message')}")
    d = j["data"]
    pages = []
    for i, p in enumerate(d.get("pages") or []):
        pages.append({
            "page": p.get("page", i + 1),
            "cid": p.get("cid"),
            "part": p.get("part") or f"P{i+1}",
            "duration": p.get("duration") or 0,
        })
    return {
        "bvid": d.get("bvid"),
        "aid": d.get("aid"),
        "title": d.get("title"),
        "desc": d.get("desc") or "",
        "up": (d.get("owner") or {}).get("name"),
        "up_mid": (d.get("owner") or {}).get("mid"),
        "cover": d.get("pic"),
        "duration": d.get("duration"),
        "pubdate": d.get("pubdate"),
        "view": (d.get("stat") or {}).get("view"),
        "like": (d.get("stat") or {}).get("like"),
        "tname": d.get("tname"),
        "pages": pages,
        "url": f"https://www.bilibili.com/video/{d.get('bvid')}",
        "default_page": page or 1,
        "fetched_at": int(time.time()),
    }


def subtitles(bvid: str, cid: int) -> dict:
    """公开 CC 字幕。多数视频没有；没有时如实返回空列表。"""
    try:
        j = _get(f"https://api.bilibili.com/x/player/v2?bvid={bvid}&cid={cid}")
    except Exception as exc:
        return {"ok": False, "items": [], "error": str(exc)}
    data = j.get("data") or {}
    subs = data.get("subtitle") or {}
    items = []
    for s in subs.get("subtitles") or []:
        url = s.get("subtitle_url") or ""
        if url.startswith("//"):
            url = "https:" + url
        items.append({"lan": s.get("lan"), "lan_doc": s.get("lan_doc"),
                      "url": url, "ai": bool(s.get("ai_type"))})
    return {"ok": bool(items), "items": items, "raw": subs,
            "need_login": not items}


def fetch_subtitle_json(url: str) -> list[dict]:
    j = _get(url)
    body = (j or {}).get("body") or []
    cues = []
    for c in body:
        cues.append({
            "start": float(c.get("from", 0)),
            "end": float(c.get("to", 0)),
            "text": (c.get("content") or "").strip(),
        })
    return [c for c in cues if c["text"]]


def playurl(bvid: str, cid: int, qn: int = 32) -> dict:
    """公开可得的播放流（未登录通常 ≤480P）。"""
    q = (f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}"
         f"&qn={qn}&fnval=1&fnver=0&fourk=0")
    j = _get(q)
    if j.get("code") != 0:
        raise BiliError(f"playurl {j.get('code')}: {j.get('message')}")
    d = j["data"]
    durl = d.get("durl") or []
    if not durl:
        raise BiliError("没有直接可用的视频流")
    return {
        "quality": d.get("quality"),
        "format": d.get("format"),
        "size": durl[0].get("size"),
        "duration_ms": durl[0].get("length"),
        "url": durl[0].get("url"),
        "backup": [x.get("url") for x in durl[1:]],
        "accept_quality": d.get("accept_quality"),
    }


def download(stream_url: str, dest: str, max_bytes: int | None = None,
             max_seconds: float | None = None, progress=None) -> dict:
    """带 Referer 拉流。max_bytes/max_seconds 用 ffmpeg 截取，避免整段下载。"""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    from . import media

    if max_seconds:
        return media.grab(stream_url, dest, max_seconds, headers=STREAM_HEADERS,
                          progress=progress)
    req = urllib.request.Request(stream_url, headers=STREAM_HEADERS)
    total = 0
    with urllib.request.urlopen(req, timeout=30) as resp, open(dest, "wb") as fh:
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            total += len(chunk)
            if progress:
                progress(total)
            if max_bytes and total >= max_bytes:
                break
    return {"bytes": total, "path": dest}
