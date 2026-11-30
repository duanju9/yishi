import re
import sys

sys.path.insert(0, "app")
import store

rows = [r for r in store.knowledge_all() if r["level"] != "noise"]
LEVER = {
    "倍镜": re.compile(r"(两倍|三倍|2倍|3倍|\d+(?:\.\d+)?x|放大|变焦|长焦|广角)"),
    "机位": re.compile(r"(低机位|高机位|平视|仰拍|俯拍|蹲下|贴地|举高|与.{0,3}平齐)"),
    "距离": re.compile(r"(\d+\s*(?:米|步|厘米|cm|m))"),
    "构图": re.compile(r"(三分线|九宫格|居中|留白|对角线|框架|前景)"),
    "光线": re.compile(r"(逆光|侧光|顺光|顶光|阴天|晴天|蓝调|补光|反光板)"),
}
hit = {k: 0 for k in LEVER}
hits_rows = 0
for r in rows:
    s = r["statement"]
    got = [k for k, rx in LEVER.items() if rx.search(s)]
    if got:
        hits_rows += 1
        for k in got:
            hit[k] += 1
print("非噪声 claim:", len(rows), "含至少一个杠杆:", hits_rows)
print("各杠杆出现次数:", hit)
