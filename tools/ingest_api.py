"""通过 HTTP 接口摄入一条链接，并轮询进度（用于验证前端同一条路径）。"""
import json
import sys
import time
import urllib.request

BASE = "http://127.0.0.1:8902"
RAW = sys.argv[1] if len(sys.argv) > 1 else (
    "【王处小课堂之当你半夜值班的时候，有紧急事情需要通知，我们该如何去做？"
    "话说有踩坑的朋友吗？一起分享下 。#体制  #职场  #考公    #seko-哔哩哔哩】 "
    "https://bili2233.cn/HePSbDD")


def post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=90).read().decode())


def get(path):
    return json.loads(urllib.request.urlopen(BASE + path, timeout=20).read().decode())


def main():
    d = post("/api/resources", {"url": RAW, "seconds": 420})
    print("POST ->", json.dumps(d, ensure_ascii=False))
    rid = d.get("id")
    if not rid:
        return
    for _ in range(60):
        time.sleep(5)
        r = get("/api/resources/" + rid)["resource"]
        line = "%s %3d%% %s | ch=%s kn=%s" % (r["status"], r["progress"], r["stage"],
                                              r["chapters"], r["knowledge"])
        print("  " + line)
        if r["status"] in ("done", "error"):
            print("  err:", (r["error"] or "")[:200])
            print("  analyzer:", r.get("analyzer"), "| overview:", (r.get("overview") or "")[:80])
            break


if __name__ == "__main__":
    main()
