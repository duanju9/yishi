---
name: yishi
description: 当用户分享 B 站视频链接、想把长视频拆成可调用的知识、或问「我以前存过什么和这件事有关」时使用。调用本机弈识 YISHI 服务的摄入与检索接口，返回真实的时间戳、关键帧与知识单元。
---

# 弈识 YISHI · 视频知识拆解与场景检索

弈识是一个跑在本机的个人认知工作台。它把 B 站视频真实拆成章节、关键帧和知识单元，
存进 SQLite 与智慧树，并按用户当下的场景把知识取回来。

服务默认地址：`http://127.0.0.1:8902`（用 `.\start.ps1` 启动）。

## 什么时候用

- 用户丢来一个 B 站链接（`BV...`、`av...`、`b23.tv/...`），想知道「这视频讲了什么、能怎么用」
- 用户问「这个我好像收藏过」「我以前看过关于 X 的」→ 场景检索
- 用户要把一段长视频变成可以复用的一堆知识点

## 怎么做

**1. 摄入一条视频**（真的会下载、识别、抽帧，通常 30–60 秒）

```powershell
python tools\ingest_cli.py "https://www.bilibili.com/video/BVxxxx" --page 3 --seconds 420
```

- `--page`：分P 序号，先调 `GET /api/tasks` 或看 CLI 打印的分P 列表
- `--seconds`：只处理前 N 秒（CPU 转写有成本，默认 420）

流程成功后会打印章节和时间戳。数据落在 `data/resources/<id>/` 与 `data/yishi.db`。

**2. 读结果**

```powershell
curl "http://127.0.0.1:8902/api/resources"          # 资源列表与统计
curl "http://127.0.0.1:8902/api/resources/<id>"     # 章节 + 知识单元
```

**3. 按场景取用**

```powershell
curl -X POST "http://127.0.0.1:8902/api/recall" -H "Content-Type: application/json" -d '{\"query\":\"明天去咖啡店拍人像\"}'
```

返回带顺序的行动路径，每步带 `nodeId`、原话和可跳转的时间戳。

**4. 记录实践证据**

```powershell
curl -X POST "http://127.0.0.1:8902/api/knowledge/<kid>" -H "Content-Type: application/json" -d '{\"mastery\":\"practicing\"}'
```

状态：`unknown` → `exposed` → `understood` → `practicing` → `demonstrated`。
「收藏了」只算 `exposed`，不要替用户升级到 `practicing`，除非他给了实际证据。

## 规矩

- **不要编造视频内容。** 如果摄入失败（无字幕且识别失败），如实告诉用户，不要把标题扩写成摘要。
- **时间戳只能来自工具输出**，不要自己算。
- **不要读用户 Cookie / 登录态**，项目本身也不读。
- 用户没有授权时，不要替他把 `mastery` 调到 `demonstrated`。
- 演示数据（`data/seed_*.json`）和真实摄入的数据要分清，回答时说明来源。

## 相关文件

- `README.md`：整体说明与边界
- `PROGRESS.md`：当前完成度与已知问题
- `pipeline/run.py`：一次摄入的完整阶段
