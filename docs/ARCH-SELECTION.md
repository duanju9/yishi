# 弈识 YISHI · 架构选型（为什么是现在这套）

> 2026-12-01 · 配套：[需求规格](requirements/SRS-v0.7.md)、[技术选型](TECH-SELECTION.md)、[架构与知识体系](ARCHITECTURE-v0.7.md)
> 原始项目：<https://github.com/duanju9/yishi>

## 1. 三个候选架构

| | **A. 本地单体（现状）** | B. 前后端分离 | C. 云托管 |
|---|---|---|---|
| 形态 | Python stdlib HTTP + SQLite + 静态原生 JS，单进程 | FastAPI + React/Vite + Postgres + Redis + Celery | SaaS + 向量库/图库 + 多端同步 |
| 依赖 | Python + ffmpeg 二进制（可选 ASR/LLM） | Node 构建链、Pg、Redis、后台 worker | 云账号、对象存储、托管服务 |
| 离线 | 除拉流/LLM 外完全离线 | 需构建与数据库服务 | 不可离线 |
| 部署 | `.\start.ps1` 一条命令 | Docker Compose 起步 | 运维/账单 |
| 数据 | 一个 `.db` + 媒体目录，可整包拷走 | 数据库 + 对象存储 | 平台锁定 |
| 扩展 | 单机单人 | 多用户/团队 | 跨设备 |
| 开发速度（小团队） | 快（无构建、无迁移框架） | 中（类型/组件收益要付构建成本） | 慢（合规/权限/运维） |

（参考：[FastAPI](https://github.com/fastapi/fastapi)、[React](https://github.com/facebook/react)、[PostgreSQL](https://www.postgresql.org/)、[Redis](https://github.com/redis/redis)、[Celery](https://github.com/celery/celery)、[SQLite](https://sqlite.org/)）

## 2. 为什么选 A

1. **产品定位就是"本机单人、证据可回跳"**：视频、帧、claim 全在本地，没有跨设备诉求；上 B/C 是给不存在的需求付运维费。
2. **证据链要求"随时能点回那一秒"**：本地文件 + SQLite 单库最简单，最不容易在迁移/同步中把时间戳或帧弄丢。
3. **失败要可解释**：一条 `pip install` + 一条启动命令，出了问题能直接读代码；云方案出问题时只能看日志和账单。
4. **成本**：B 至少多 3 个常驻服务；C 每月固定成本；A 只有可选 LLM 的按量费用（实测 5 分钟视频约 $0.004）。

## 3. 好处两条（实测）

- **零运维、可离线**：除 B 站拉流与可选 LLM，全链路本机跑通；`tools/check.py` 一条命令过五道门（deps/spec/测试/选型/自审）。
- **数据可移植、可审计**：`data/yishi.db` + `data/resources/` 整包拷走即可；每条结论都能 grep 回原文与秒数；
  98 条测试 + 16/16 功能冒烟（[记录](research/FEATURE-TEST-LOG.md)）可复现。

## 4. 代价两条（同样实测）

- **没有框架红利**：路由、gzip/ETag、上传、错误处理都要手写。实测踩过两个坑：
  `log_message` 对 `HTTPStatus` 做 `in` 判断抛 `TypeError` 直接杀掉请求线程；`_safe_write` 被批量替换成自调用导致递归。
  这类问题在 FastAPI 里不会出现。
- **并发与前端扩展性弱**：长任务只能线程跑，不能多用户；前端手写 DOM，节点数上到几百时要靠
  gzip/ETag/`content-visibility` 手动优化（已做：189KB→47KB）。

## 5. 什么时候该换

| 触发条件 | 换到 | 迁移成本估计 |
|---|---|---|
| 多人协作 / 团队共享知识库 | B（FastAPI + Postgres + 对象存储） | 中：`store.py` 已隔离 SQL，API 语义稳定，主要改鉴权与并发 |
| 多设备同步、移动端为主 | C（对象存储 + 同步协议） | 高：需要冲突合并与端到端加密 |
| 单机但知识点 >5 万、要语义检索 | A + `sqlite-vec`/FAISS（仍是 A） | 低：加一个扩展，不动架构 |

**结论**：当前阶段 A 更合适——不是因为 A 更强，而是因为**当前需求（单人、本地、可回跳、可审计）恰好是 A 的主场**。

## 6. 原始项目与参考链接

- 本项目：<https://github.com/duanju9/yishi> · 分支：<https://github.com/duanju9/yishi/tree/feat/intent-recall>
- B 站公开接口：<https://api.bilibili.com/x/web-interface/view>、<https://api.bilibili.com/x/player/v2>、<https://api.bilibili.com/x/player/playurl>
- 架构备选参考：[FastAPI](https://github.com/fastapi/fastapi) · [Flask](https://github.com/pallets/flask) · [React](https://github.com/facebook/react) · [SQLite](https://sqlite.org/) · [PostgreSQL](https://www.postgresql.org/) · [Redis](https://github.com/redis/redis) · [Celery](https://github.com/celery/celery)
- 记忆/图谱备选：[Graphiti](https://github.com/getzep/graphiti) · [Mem0](https://github.com/mem0ai/mem0) · [Letta](https://github.com/letta-ai/letta) · [Neo4j](https://github.com/neo4j/neo4j) · [Kuzu](https://github.com/kuzudb/kuzu)
