# 弈识 YISHI · 技术选型设计

> 2026-12-01 · 每项都写：**选了什么 / 备选 / 为什么 / 代价**。依赖白名单见 [`deps.allow.json`](https://github.com/duanju9/yishi/blob/main/deps.allow.json)，
> 第三方出处见 [`THIRD_PARTY.md`](THIRD_PARTY.md)。

## 1. 总表

| 层 | 选型 | 备选 | 为什么选它 | 代价 |
|---|---|---|---|---|
| HTTP 服务 | Python `http.server` | FastAPI / Flask / Express | 零依赖、单文件可审计、`python app/server.py` 就能跑 | 无路由/校验中间件，gzip/ETag/上传要手写 |
| 存储 | SQLite 单库 | PostgreSQL / DuckDB / JSON 文件 | 单文件可备份、事务够用、SQL 可查 | 无并发写；中文全文检索要自己做 bigram |
| 检索 | 字 bigram + 场景标签 + 权重 | SQLite FTS5 / sqlite-vec / FAISS | 千级 claim 够用；零依赖；每条可解释 | 语义召回弱（12 条 query recall@1 0.67） |
| 媒体 | ffmpeg（imageio-ffmpeg 自带） | 系统 ffmpeg / PyAV / decord / moviepy | 免装系统依赖、跨平台、场景检测/抽帧命令成熟 | 自带二进制要遵守 LGPL 分发；版本随包固定 |
| ASR | FunASR + SenseVoiceSmall | faster-whisper / whisper.cpp / 云 ASR | 中文短句 CPU 快、MIT、离线；VAD 给真时间戳 | 模型约 900MB；多语种弱；强 BGM 下会吐噪声 |
| 理解 | DeepSeek `deepseek-chat`（文本） | 本地 Qwen / GLM / 云大模型 | 中文好、便宜（5 分钟视频约 $0.004）、失败可回退规则 | 需 Key；**只读字幕，看不见画面** |
| 视觉（v2） | DeepSeek 视觉接口 | 本地 MiniCPM-V / Qwen3-VL / ollama | 按图计费、无需 GPU；实测单图 ≈180 token | 门控召回 0.65，裁切反而更差（实测） |
| 姿态 | MediaPipe Pose（Apache-2.0） | MMPose/RTMPose / YOLO-pose(AGPL) / OpenPose(非商用) | 纯 CPU、装完即用、33 点够做触发 | 多人/小目标弱；中文路径打不开模型（实测坑） |
| 前端 | 原生 JS + SVG + CSS | React / Svelte / Vue | 无构建、页面直出、改一行就见效 | 手写状态管理；长列表要手动优化 |
| 知识表示 | claim（SQLite）+ 侧车 JSON（核/黑话/拆解） | 图库（Neo4j/Kuzu）/ 向量库 | 保持"每条可回跳视频秒"；侧车可随时丢弃不影响主库 | 跨视频聚合弱；变体需人工确认 |
| 测试/门禁 | pytest + 自建 `tools/check.py` | pre-commit / tox / CI 云 | 贴合本项目五道门（spec/deps/测试/选型/自审） | 生态弱、无并行/分布式测试 |

## 2. 逐项展开（只列有争议的四个）

### 2.1 为什么不用 FastAPI

- 好处：自动校验、OpenAPI、异步、中间件（gzip/ETag 一行）。
- 但代价：给"本机单人、离线优先"的产品引入一层构建/依赖，用户 `pip install` 变多，排障要跨框架。
- 结论：**现在不用**；若上多用户/团队（见架构选型第 5 节），FastAPI 是首选迁移目标。

### 2.2 为什么不上向量库

- 实测：字 bigram + 场景标签在 12 条 query 上 recall@1 0.67；库只有 180 条 claim，向量召回提升有限但会引入
  embedding 模型（几百 MB）与不可解释的相似度。
- 触发条件（写进 ADR）：20 条场景 query 人工评测召回 <80% 时，先上 **SQLite FTS5**，再考虑 `sqlite-vec`。
- 链接：[SQLite FTS5](https://sqlite.org/fts5.html) · [sqlite-vec](https://github.com/asg017/sqlite-vec) · [FAISS](https://github.com/facebookresearch/faiss)

### 2.3 为什么不上图数据库

- Graphiti（Apache-2.0）实测**没有 SQLite 后端**（全 Cypher，必须 Neo4j/FalkorDB/Kuzu）；Kuzu 已归档；Neo4j 是 GPL-3.0。
- 我们的"联系"只需要三类边：前置（uses）、潜在关联（links）、变体（claim_variants），SQLite 两列 + 一张表就够。
- 链接：[Graphiti](https://github.com/getzep/graphiti) · [Mem0](https://github.com/mem0ai/mem0) · [Letta](https://github.com/letta-ai/letta) · [Kuzu](https://github.com/kuzudb/kuzu) · [Neo4j](https://github.com/neo4j/neo4j)

### 2.4 为什么前端不换框架

- 103 个节点、19 根枝的 SVG 树，React 也要自己做布局；收益在组件复用，而我们只有一个 SPA。
- 已经用手写方式解决了卡顿：gzip（189KB→47KB）、ETag 304、`:hidden` 暂停轮询、`content-visibility` 延迟屏外卡片。
- 触发条件：页面数 >8 或需要多人协作开发前端时再换。

## 3. 这套方案的两条好处

1. **可解释、可回跳**：每个结论都能落到"哪条视频、哪一秒、哪一帧"；LLM 只负责"说什么"，时间轴永远由本地 VAD 决定。
2. **便宜且离线可用**：除拉流与可选 LLM，全链路本机；5 分钟视频理解成本约 $0.004，ASR 本地 CPU 即可。

## 4. 这套方案的两条不好

1. **"看不见"是硬伤**：DeepSeek 只读字幕，板书/演示/姿势只能靠给人看关键帧；v2 才补视觉复核（且实测门控召回只有 0.65）。
2. **手写基础设施的债**：gzip/ETag/上传/错误处理都是自己写的，已经踩过两个真实崩溃（`log_message` 类型错误、`_safe_write` 递归）；
   前端没有框架兜底，长列表性能要靠手动优化。

## 5. 依赖与出处

- 运行时依赖白名单：[`deps.allow.json`](https://github.com/duanju9/yishi/blob/main/deps.allow.json)
  （Pillow / funasr / imageio-ffmpeg / modelscope / numpy，逐个写了理由与许可证）
- 第三方清单与数据来源边界：[`THIRD_PARTY.md`](THIRD_PARTY.md)
- 参考实现：[video-watch-plus](https://github.com/xinhailaopo/video-watch-plus)（MIT）·
  [dsh-watch-along](https://github.com/YSBGQAQ/dsh-watch-along)（MIT）·
  [BiliSum](https://github.com/lycohana/BiliSum)（MIT）·
  [yt-dlp](https://github.com/yt-dlp/yt-dlp)（Unlicense）·
  [PySceneDetect](https://github.com/Breakthrough/PySceneDetect)（BSD-3）
- 模型与 API：[FunASR](https://github.com/modelscope/FunASR)（MIT）· [SenseVoice](https://www.modelscope.cn/models/iic/SenseVoiceSmall)（Apache-2.0）·
  [MediaPipe](https://github.com/google-ai-edge/mediapipe)（Apache-2.0）·
  [DeepSeek 定价](https://api-docs.deepseek.com/quick_start/pricing/) · [DeepSeek 视觉](https://api-docs.deepseek.com/guides/vision/)
