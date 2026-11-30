"""用「摄影六要素」给 103 条摄影 claim 打要素标签，看分布与缺口。"""
import json
import re
import sys
from collections import Counter

sys.path.insert(0, "app")
import store

ELEMENTS = {
    "光色": ["光线", "逆光", "侧光", "顺光", "顶光", "阴天", "晴天", "蓝调", "曝光", "色温",
             "白平衡", "黑白", "对比", "饱和", "影调", "氛围", "补光", "反光板", "柔和"],
    "光学": ["焦距", "长焦", "广角", "定焦", "变焦", "倍镜", "两倍", "三倍", "2x", "3x",
             "镜头", "压缩", "景深", "虚化", "放大"],
    "构图": ["三分", "九宫", "居中", "留白", "前景", "框架", "引导线", "对称", "对角线",
             "平衡", "构图", "呼吸感"],
    "视点": ["机位", "俯拍", "仰拍", "平视", "低机位", "高机位", "蹲下", "贴地", "距离",
             "角度", "米", "步"],
    "表现": ["姿态", "站姿", "坐姿", "蹲", "手", "重心", "表情", "眼神", "动作", "互动",
             "合照", "身体", "肩", "腿", "脚", "脸", "下巴", "头发", "抱", "靠"],
    "时刻清晰": ["抓拍", "瞬间", "快门", "对焦", "清晰", "锐", "连拍", "时机", "动起来"],
}
PHOTO = re.compile(r"(摄影|拍照|人像|姿势|摆姿|机位|构图|显瘦|美姿|出片|拍照技巧)")


def main() -> None:
    rows = [r for r in store.knowledge_all()
            if r["level"] != "noise" and PHOTO.search(r.get("res_title") or "")]
    dist = Counter()
    multi = Counter()
    unmapped = []
    for r in rows:
        s = r["statement"] or ""
        hit = [e for e, ws in ELEMENTS.items() if any(w in s for w in ws)]
        if not hit:
            unmapped.append(s)
            continue
        for e in hit:
            multi[e] += 1
        dist[hit[0]] += 1
    cores = json.load(open("data/core_groups.json", encoding="utf-8"))["items"]
    core_map = {}
    for g in cores:
        s = g["action"] + " " + " ".join(c["statement"] for c in g["claims"])
        hit = [e for e, ws in ELEMENTS.items() if any(w in s for w in ws)]
        core_map[g["core_id"]] = hit[0] if hit else "未覆盖"

    print(f"摄影 claim {len(rows)} 条")
    print("主要素分布（首要素）:", dict(dist))
    print("多要素命中（含次要）:", dict(multi))
    print("未映射:", len(unmapped), unmapped[:5])
    print("15 核的主要素:", dict(Counter(core_map.values())))
    print("未覆盖核:", [k for k, v in core_map.items() if v == "未覆盖"])
    json.dump({"claims": len(rows), "primary": dict(dist), "any": dict(multi),
               "unmapped": unmapped, "core_map": core_map},
              open("exp/element_stats.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
