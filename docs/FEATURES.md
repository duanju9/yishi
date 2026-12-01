# 功能清单与截图索引（v0.7）

> 2026-12-01 · 全部截图来自本机真实运行，1280×900，headless Edge。
> 自动验证：`exp/feature_smoke.py` → 16/16 通过，记录见 [FEATURE-TEST-LOG.md](research/FEATURE-TEST-LOG.md)；单测 98 条。

| # | 功能 | 怎么看到 | 截图 | 自动验证 |
|---|---|---|---|---|
| 1 | 知识树（枝/节点/层级/3D） | `#/tree` | [shot-tree.png](research/shot-tree.png) | `/api/state` 103 节点 / 19 枝 / 34 关联 |
| 2 | 意图召回（一句话→有序路径） | `#/recall` | [shot-recall.png](research/shot-recall.png) | `/api/intent` 10 步、首步通用层 |
| 3 | B 站摄入（链接/分P/长度） | `#/res` 顶部 | [res-upload.png](research/res-upload.png) | `/api/resources` 28 条；POST 建资源 |
| 4 | 本机视频上传（拖拽/选择） | `#/res` 虚线框 | [res-upload.png](research/res-upload.png) | `/api/upload` 可达 + 格式校验；真实上传 61s → done |
| 5 | 阅读器（章节/关键帧/分镜/claim） | `#/read/<id>` | [shot-read.png](research/shot-read.png) | `/api/resources/<id>` 2 章 / 5 claim |
| 6 | 知识状态与实践证据 | 阅读器每条 claim 下 | [shot-read.png](research/shot-read.png) | `/api/knowledge/<kid>` 写 mastery + evidence |
| 7 | 收藏夹体检（压缩率/冗余/降温） | `#/fav` 右侧 | [shot-fav.png](research/shot-fav.png) | `/api/health` 200 |
| 8 | 五维自评 | `#/me` | [shot-me.png](research/shot-me.png) | `/api/eval` 200 |
| 9 | 变体保留（同一知识点不同说法） | 抽屉 →「同一知识点的不同说法」 | —（抽屉需点击，未截图） | `/api/variants` 11 对 |
| 10 | 通用层/特化分层 | 抽屉 + 树筛选 | [shot-tree.png](research/shot-tree.png) | `/api/strata` foundation 142 / scenario 35 |
| 11 | 多领域黑话 + 渐进披露 | `docs/research/jargon-prototype.html` | [jargon-prototype.png](research/jargon-prototype.png) | `/api/jargon` 50 词 / 5 领域 |
| 12 | 复习提醒 + 日历 | 抽屉「记下来」 | — | `/api/reminders` / `.ics` 864 字节 |
| 13 | 媒体回放（Range 拖动） | 阅读器左栏 | [shot-read.png](research/shot-read.png) | `/media/<rid>/clip.mp4` 206 |
| 14 | 错误如实可见 | 任意失败操作 | — | 上传 .exe → 400 可读错误；前端 error toast 限 3 次 |
| 15 | 大响应压缩 + 条件请求 | 浏览器网络面板 | — | gzip 46,900 B（原 189KB）；ETag 304 |
| 16 | 五道门禁 | `python tools/check.py` | — | deps + spec + 98 tests 全过 |

## 截图怎么复现

```powershell
.\start.ps1                       # 起服务（8902）
python exp\feature_smoke.py       # 生成测试记录
msedge --headless --disable-gpu --hide-scrollbars --virtual-time-budget=2500 `
  --window-size=1280,900 --screenshot=docs\research\shot-tree.png http://127.0.0.1:8902/#/tree
```

> 提示：`--virtual-time-budget` 是必要的——SPA 的数据在 load 事件之后才到，不加会拍到空列表。
