"""给空库灌一条示例视频，让新用户打开就能看到东西。

    python tools/seed_demo.py

不传参数：库为空时摄入一条短视频；库里已有内容就跳过。
只用于演示，不会覆盖你的数据。
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import store  # noqa: E402

# 一条 38 秒的养鱼视频：短、有明确观点、适合演示 claim 与冲突
DEMO_URL = "https://www.bilibili.com/video/BV1sDK1zqEQs"


def main() -> int:
    items = store.list_resources()
    if items:
        print(f"库里已有 {len(items)} 条资源，跳过种子数据。")
        print("想看示例的话，直接贴一条 B 站链接就行。")
        return 0

    print("空库，开始灌示例视频…")
    print("（需要网络，约 30–60 秒；没有配置 DeepSeek 也能跑，会退回规则抽取）")
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
        from pipeline import bili, run  # noqa: E402

        bv, _av, page = bili.parse_ids(DEMO_URL)
        info = bili.view(DEMO_URL)
        rid = store.create_resource(info, page)
        print(f"资源已建：{rid}  {info.get('title', '')[:30]}")
        run.process(rid, max_seconds=180)
    except Exception as exc:  # noqa: BLE001
        print(f"失败：{type(exc).__name__}: {exc}")
        print("常见原因：网络不通、B 站接口限流、没装 imageio-ffmpeg。")
        print("也可以直接用本地文件，或稍后再贴链接。")
        return 1

    st = store.stats()
    print("\n完成。")
    for k, v in st.items():
        print(f"  {k}: {v}")
    print("\n打开 http://127.0.0.1:8902 看看。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
