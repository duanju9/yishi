# 弈识 v2 架构方案：让「看得见」变成可回看的证据

> 状态：**方案 + 实测 + 待验证假设**（2026-11-30）。没有一行 `app/` 代码被改；
> 实验代码在 `exp/`，实测报告在 [v2-pose-bench.md](v2-pose-bench.md)，
> 候选池在 [REFERENCE-LIBRARY.md](REFERENCE-LIBRARY.md)。
> 本文所有数字要么标「实测」，要么标「文档」，要么标「假设」——没有第四种。

---

## 零、先给结论

**主攻方向选 B（多模态识别与成本）。**

理由不是「B 更有意思」，而是三条硬约束：

1. **B 是现网唯一的真空**。`README.md` 自己写着「DeepSeek 只读字幕，看不到画面」。抽帧已经做了（`vision.py` 零 token 量测 + 挑帧），但帧只给人看、不给模型看，所以「无旁白演示」「板书参数」「手势/姿势」这三类信息现在**根本没进知识库**。
2. **B 决定 A 与 C 的数据粒度**。A 该缓存整片还是片段、C 的证据该挂到秒还是挂到镜头，都取决于「一次视觉判定需要多大的图、多少张」。先把 B 的度量定下来，A/C 才不用返工。
3. **B 有可证伪的收敛标准**：图片数、tokens、费用、证据覆盖率，都是能一次跑出来的数。实测已经跑出来了（下面第三节）。

**B 与 A、C 的接口（先定契约，再各做各的）**

| 方向 | 对 B 的承诺 | B 对它的承诺 |
|---|---|---|
| **A 获取与拆分** | 任何 claim 都能解析到 `(resource_id, t)`；`t` 与画面差 ≤0.3s；`clip.mp4` 本地可 Range 播放 | 证据帧/证据短片按固定命名写回 `data/resources/<id>/evidence/`，不改 A 的下载与缓存逻辑 |
| **C 记忆与智慧树** | 提供 `claim_id`、来源数组、`status`（ok/conflict/variant） | 提供 `pose_evidence[]`（秒、帧路径、姿势描述、变体关系），**绝不直接写 claim**，只写证据 |

一句话：**A 负责「拿得到、定位准」，B 负责「看得见、花得起」，C 负责「记得住、改得回」。**

---

## 一、A · 视频获取与证据拆分

### 1.1 现状（实测）

| 能力 | 现状 | 实测证据 |
|---|---|---|
| B 站链接 | `bvid` / `av` / `b23.tv` / 分享文本都能解析 | `app/pipeline/bili.py::extract_url` |
| 多 P | 能列出（`view()` 返回 pages），但 `POST /api/resources` 只处理一个 page | 实测 `BV1TVctzGEQ2` 返回 **52 个分P**，每个带 cid 与时长 |
| 播放流 | 公开接口 `qn=32` → 360P mp4 | 实测 80s 分P 3.5MB；360P 码率 **28–53 KB/s** |
| 字幕 | 公开 CC 基本没有 | 本次 4 条摄影/职场视频 **0 条有 CC** |
| ASR | VAD 分段 + SenseVoice，本地 CPU | 303s 视频端到端约 60–90s（与 README 的 5 分40秒/30秒同量级） |
| 完整媒体 | 默认只抓前 420s | `run.process(rid, max_seconds=420)` |
| 本地文件 | **没有入口** | 只有 B 站路径 |
| 缓存 | `clip.mp4` + `audio16k.wav` + `frames/` 都在 `data/resources/<id>/` | 见下表 |

**缓存体积（实测，360P）**

| 资源 | 时长 | clip.mp4 | 每秒 | audio16k.wav | 结论 |
|---|---|---|---|---|---|
| V1 | 303s | 8.6MB | 28KB/s | **9.7MB** | **wav 比视频还大** |
| V4 | 61s | 3.3MB | 53KB/s | 2.0MB | 短视频码率更高 |
| V2 | 300s | 10.5MB | 34KB/s | 9.6MB | 同上 |
| 对照 | 391s | 13.7MB | 34KB/s | 12.5MB | 同上 |

⇒ **1 小时视频约 100–120MB，5 分钟约 10MB**。这是「可回看证据」的真实成本底数。

### 1.2 统一接入设计

```
source = {kind:"bili",  bvid, page, cid}          # 一条分P = 一条资源（现状已如此）
       | {kind:"file",  path, sha256, origin}      # 授权本地文件，新增
```

**契约**（写进 spec，Flash 不得改）：

1. `resource.id` 只由 `(kind, 天然键)` 决定：bili → `bvid+page`，file → `sha256`。**同一文件拖两次不重复建资源。**
2. **多 P 一律拆成独立资源**，`resources.page/part` 保留，`url` 拼 `?p=N`；批量导入 = 对 pages 循环入队，不做「合集资源」这种新实体。
3. **完整媒体是开关，不是默认**：`max_seconds=null` 时整片拉取；因 CPU 转写慢，默认仍是 420s，但 UI 上明确写「只处理前 N 分钟」，与现状文案一致。
4. **字幕三级降级**：公开 CC → 本地 ASR → 用户 SRT；每级失败都写 `transcript_source`，UI 如实显示。
5. **时间轴校准**：VAD 段落边界 → 吸附到最近镜头切点（±1.8s，已有 `chapters` 逻辑）→ 证据片段的起止各留 0.4s 余量。验收标准是「点 claim 跳过去，画面里确实是那句话对应的姿势/演示」，抽样 20 条人工核。
6. **失败回退**：付费/试看只拿到 50s → `status=partial` + `availability` 字段，不假装完整；无字幕且 ASR 失败 → `status=failed` + 原因，B 侧不产证据。

### 1.3 低成本保存可回看证据（推荐做法）

依据 1.1 的实测体积，**证据存储分三档，不做整片转码**：

| 档 | 存什么 | 体积（实测外推） | 用途 |
|---|---|---|---|
| E0 | `clip.mp4` 原片（已有） | 28–53KB/s | 任意时刻回看、重新分析 |
| E1 | 每条 claim 的 **6–10 秒证据短片**（`-c copy` 切） | 60–500KB | 分享/导出/邮件，不依赖原片 |
| E2 | 证据帧 JPEG 640×360 | 55–115KB/张（实测） | 抽屉里的缩略图、发给模型 |

两条硬结论：

- **不要留 `audio16k.wav`**：它比 360P 视频还大（实测 9.7MB vs 8.6MB）。ASR 完就删，需要重跑就再从 `clip.mp4` 抽音轨（<1s）。若必须留，存 **Opus 32kbps ≈ 4KB/s**（比 wav 小 8 倍）。
- **「可回看」= 文件路径 + 时间码，不是把图塞进模型上下文**。第三方实现（`dsh-see-now`）给过一个数字：图以 base64 进会话后，一张 798×450 ≈173KB，撞到 20MiB 上限后最老的图会被替换成路径占位、**前缀缓存失效、后面全部重新计费**（文档，[README](https://github.com/SAOS-3624/dsh-see-now)）。弈识的结论相同：证据落盘，模型只看「这一次要判的那几张」。

### 1.4 同一份媒体支持后续重新分析

这是选 B 作为主攻的隐藏收益：**媒体缓存在本地，重分析只要重扫，不要重下。**

实测（本机 CPU）：

| 动作 | 成本 |
|---|---|
| 姿态扫描整片（2fps） | 303s 视频 25.2s，≈ **12× 实时**；61s 视频 5.2s |
| `vision.probe` 全片量测（ffmpeg，零 token） | 秒级 |
| 抽指定秒的帧 | 0.2–0.4s/张 |
| 重跑一次 ASR | 与首次相同（可跳过，字幕已存 `transcript.json`） |

⇒ **「重新分析」的成本上限是「重扫一次」，不是「重新摄入」**。因此 v2 允许「先粗后细」：第一次只跑零 token 量测 + 少量送图，用户真去用的时候再按需补证据（分层送图的 Tier 3）。

### 1.5 可复用模块与许可（逐个核过）

> 完整候选池（视频/视觉/姿态/ASR/OCR/本地 VLM/记忆/图谱/检索/复习共 47 个项目，含星数、许可、存储依赖、可替换点、复核触发条件）
> 见 [REFERENCE-LIBRARY.md](REFERENCE-LIBRARY.md)。下面只列本方向**这次真的要碰**的。

| 项目 | 许可 | 可复用什么（文件级） | 不复用什么 |
|---|---|---|---|
| [xinhailaopo/video-watch-plus](https://github.com/xinhailaopo/video-watch-plus) | **MIT**（LICENSE 正文 MIT + 上游归属；GitHub 标 NOASSERTION） | `vendor/vw.py`（已打 Windows 补丁）、`patches/vw-windows-fixes.patch`（IM7 `magick convert` 被当文件名、`drawtext fontfile` 冒号转义——**弈识同样在 Windows + ffmpeg 上，这两处直接受益**）、`scripts/audio_probe.py` | 交付形态（skill+CLI，无 B 站入口、无多 P、无证据片段） |
| [CFITCorporation/video-watch-skill](https://github.com/CFITCorporation/video-watch-skill) | **MIT** | `vw.py`、`SKILL.md`（「量测给候选、眼睛给命名」的方法论、manifest 口径「第几行第几列=第几秒」） | 同上 |
| [YSBGQAQ/dsh-watch-along](https://github.com/YSBGQAQ/dsh-watch-along) | **MIT**（`vendor/` 另按 Apache-2.0/MIT） | `src/events.mjs` 的队列语义（`staleSince`=你落后了、`quiet`=真没动静、长轮询超时不报错）、`src/tools.mjs` 的「帧只留最近 120 张」预算判断 | 实时抓屏本体、Windows 独占、把图塞进上下文 |
| [SAOS-3624/dsh-see-now](https://github.com/SAOS-3624/dsh-see-now) | **Apache-2.0** | `source:{kind:"file"}` 离线回放 + `scene:true` 一镜一图（**唯一同时满足离线/可复现/省 token 的现成件**）、变化分网格（64×36 HSV） | 屏幕/摄像头采集路径 |
| [lycohana/BiliSum](https://github.com/lycohana/BiliSum) | **MIT** | `packages/infra/src/video_sum_infra/prompt_library.py`（章节/摘要提示词）、`llm_response.py`（结构化解析）、`transcribe_funasr_subprocess.py` | 整体架构（Electron+FastAPI 桌面端）；它把 B 站登录态当一等公民，与弈识「不读 Cookie」相反 |
| [yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp) | **Unlicense** | `yt_dlp/extractor/bilibili.py`（分P/合集建模为 `multi_video` playlist；字幕走 `x/player/v2`） | 整包引入（本项目已有 `bili.py`，只借鉴多 P 建模，不新增依赖） |
| [nilaoda/BBDown](https://github.com/nilaoda/BBDown) | MIT，但**仓库已归档、默认分支被删** | 只作参考 | 不引入 |
| [Nemo2011/bilibili-api](https://github.com/Nemo2011/bilibili-api) | **GPL-3.0**，**2026-07-06 起停止维护并永久关停**（README 附律师函） | 无 | **不引入**（GPL + 已关停） |
| [HFrost0/bilix](https://github.com/HFrost0/bilix) | Apache-2.0，2024-09 后未提交 | 无 | 不引入（易随站方改动失效） |

**取舍**：A 方向**不新增任何下载依赖**。现有 `bili.py`（公开接口、无 Cookie）已经跑通元数据/分P/播放流，缺的是「多 P 批量 + 本地文件 + 整片开关 + 证据切片」这四件薄胶水。引入 yt-dlp 会把「公开接口不可用时的静默回退」带进来，与项目「拿不到就明说拿不到」的原则冲突。

---

## 二、C · AI 记忆与智慧树

### 2.1 国际实现核对（文档，逐个查过原仓库/论文）

| 系统 | 论文 | 真正在用的机制 | 存储依赖 | 许可 | 对弈识可用/不可用 |
|---|---|---|---|---|---|
| **MemGPT / Letta** | [2310.08560](https://arxiv.org/abs/2310.08560) | main context ↔ recall/archival 两级；LLM 用函数调用自编辑记忆；memory pressure 触发落盘 | 论文实验 PostgreSQL+pgvector | **Apache-2.0** | 可用：**「小常驻核心 + 大库按需分页」**；不可用：需要 LLM 自编辑 + 多轮推理，本地 SQLite 单机太贵 |
| **Zep / Graphiti** | [2501.13956](https://arxiv.org/abs/2501.13956)（论文 CC BY-NC-SA） | episode → entity → community 三层子图；**双时态**（事件时间 + 摄入时间）；矛盾时把旧边 `invalid_at` 置为新边 `valid_at`，**不删除** | **必须有图库**（Neo4j/FalkorDB/Neptune/Relate）；Zep CE 已停止维护 | **Apache-2.0**（代码） | 可用：**双时态 4 字段 + 失效不删除 + episode 溯源**；不可用：图库依赖，与「仅 SQLite」冲突 |
| **Mem0** | [2504.19413](https://arxiv.org/abs/2504.19413) | v1：抽取 → 与 top-10 相似记忆比对 → ADD/UPDATE/DELETE/**NONE**；2026-04 改为 **ADD-only**（「memories accumulate; nothing is overwritten」） | 向量库（+Neo4j 可选） | **Apache-2.0** | 可用：**冲突处理的 prompt 写法**（「总量不同才 UPDATE」「同义但更全 → UPDATE」「矛盾 → 不静默覆盖」）；不可用：向量检索依赖、ADD-only 后没有撤销合并 |
| **A-MEM** | [2502.12110](https://arxiv.org/abs/2502.12110) | Zettelkasten：每条笔记带 context/keywords/tags，新增时检索历史笔记建链并「演化」旧笔记 | 向量库 | **MIT** | 可用：**结构化 note 字段 + 反向链接**；不可用：依赖 embedding |
| **HippoRAG** | [2405.14831](https://arxiv.org/abs/2405.14831) | KG + Personalized PageRank 做单步多跳检索 | 图 | **MIT** | 可用：**PPR 的直觉**（从命中实体向邻域扩散）；不可用：纯 SQL 递归代价高 |
| **MemoryBank** | [2305.10250](https://arxiv.org/abs/2305.10250) | 艾宾浩斯式强度衰减 + 回忆强化 | 无官方仓库 | 未确认 | 可用：**强度 = 时衰 × 重要性 × 相关性** |
| **Generative Agents** | [2304.03442](https://arxiv.org/abs/2304.03442) | memory stream + `α·recency + α·importance + α·relevance` 检索 | 内存 | 未确认 | 可用：三因子加权的复激活打分 |

**两个必须知道的变动**（否则会按旧论文写出错方案）：

> 记忆/图谱/检索/复习这一侧的完整候选池（graphiti、mem0、letta、cognee、A-MEM、HippoRAG、kuzu、neo4j、sqlite-vec、faiss、py-fsrs 等）
> 连同「存储依赖 / 关键字段 / 硬否决原因」见 [REFERENCE-LIBRARY.md](REFERENCE-LIBRARY.md) 第四节与第六节。

- **Zep Community Edition 已停止维护**，Graphiti 仍活跃（Apache-2.0）；官方明确「自托管要自己管图库」。
- **Mem0 主线已从「四操作」改成 ADD-only**，论文里那套 UPDATE/DELETE 不再是默认路径。**只要「可撤销合并」，就不能照抄 Mem0 的现行实现。**

### 2.2 两个可落地方案（都能在纯 SQLite 上跑）

**方案 C1（推荐）：双时态区间行 + 部分唯一索引**（SCD2 式）

```sql
CREATE TABLE claim_period(
  id INTEGER PRIMARY KEY,
  claim_id TEXT, subject TEXT, predicate TEXT, object TEXT,
  valid_from INTEGER NOT NULL, valid_to INTEGER,   -- 事件时间（视频里说的时刻/发布时刻）
  tx_from INTEGER NOT NULL, tx_to INTEGER,         -- 系统时间（我们何时记下）
  level TEXT,            -- foundation | scenario
  source_json TEXT,      -- [{rid, t, kind, quality}]
  state TEXT             -- observed | inferred | variant | conflict | retired
);
CREATE UNIQUE INDEX ux_one_current
  ON claim_period(subject, predicate)
  WHERE valid_to IS NULL AND tx_to IS NULL;        -- 每条事实只能有一个"当前"
```

- 「T 时刻为真」查询与 Graphiti 的 `true_on` 同构：`valid_from<=T AND (valid_to IS NULL OR valid_to>T)`。
- **冲突不删**：新事实把旧行的 `valid_to` 截到新事实的 `valid_from`，旧行仍在；用户裁决后把 `state` 改成 `retired` 或 `conflict`。
- **撤销合并 = 把 `valid_to/tx_to` 置回 NULL 的一条补偿写入**，而不是 UPDATE 掉历史。
- SQLite 官方支持**带 WHERE 的 UNIQUE 部分索引**，把「当前唯一」变成数据库级约束（[文档](https://sqlite.org/partialindex.html)）。

**方案 C2（备选/叠加）：追加日志 + 投影**（event sourcing / Datomic 式）

```sql
CREATE TABLE mem_log(seq INTEGER PRIMARY KEY AUTOINCREMENT,
  op TEXT,            -- ingest | attach | merge | unmerge | variant | conflict | promote | decay
  claim_id TEXT, payload TEXT, actor TEXT, recorded_at INTEGER);
CREATE TABLE claim_now(...);   -- 幂等投影，任何时候可由 mem_log 重放
```

- **合并、撤销合并、变体、晋升、衰减，全部是追加一条事件**；`claim_now` 可随时重建。
- Datomic 的 `as-of / since / history` 三种视图对应「看某时刻的知识树 / 看某时刻之后的变化 / 看完整历史」（[文档](https://docs.datomic.com/reference/filters.html)）。
- 代价：查询要过投影表；收益：**任何一次合并都可撤销，且能解释"为什么合并"**。

**推荐组合：C1 存「事实区间」，C2 存「操作意图」。** 两者都在同一 `yishi.db` 里，不引入新依赖。
被否掉的方案：Graphiti/Neo4j（多一个服务，违背本地优先）、Mem0 向量库（semantic chunk 化会毁掉「claim+出处」这个单位，且 ADD-only 无法撤销合并）。

### 2.3 映射到弈识的四层

| 层 | 是什么 | 存哪 | 生命周期 |
|---|---|---|---|
| **原始证据** episode | 一条视频的一段（含秒、帧、证据短片） | `resources/<id>/` + `segments` | 永久（除非用户删资源） |
| **可复用知识** claim | 一句可独立使用的断言 + N 个来源 | `claim_period`（C1）+ `knowledge` | 长期，可下沉/可过期 |
| **场景召回** scene | 场景标签 → 依赖的 claim | `sceneTags` + `uses[]`（已有设计，issue #12） | 长期 |
| **个人能力状态** mastery | 看过/懂了/在练/做出来了 | `evidence` 事件 + `mastery` | 随实践变化，会衰减 |

### 2.4 同义合并 / 相似变体 / 矛盾说明 / 合并撤销 / 沉淀与复激活

| 动作 | 触发 | 写入 | 界面 | 可撤销 |
|---|---|---|---|---|
| 同义合并 | 规则预筛 + 语义裁判判 `same` | 已有 claim `support++`，新来源 append；**别名表**记下被合并的表述 | 「N 个来源说同一件事」 | ✅ 追加 `unmerge` 事件 |
| 相似变体 | 判 `near`，或姿态证据距离落在中间带（实测 0.10–0.45） | **新建 `state=variant` 行**，`variant_of` 指向主 claim，带 `diff` 字段（哪里不同） | 「近似说法 · 保留变体」 | ✅ 直接 retired |
| 矛盾 | 判 `conflict` | **两条都留**，旧行 `valid_to` 截断，`state=conflict`，`conflictWith` 双向 | 「两种说法 · 你来定」 | ✅ 用户裁决改 `state` |
| 合并撤销 | 用户点「撤销合并」 | `mem_log` 追加 `unmerge`，重放投影 | 来源回到各自章节 | ✅ 可再合并 |
| 沉淀 | 连续 N 次被检索命中 + 被采纳 | `mastery` 上调，`layer` 下沉 | 树上节点变大 | ✅ 有事件可回滚 |
| 复激活 | 深层 claim 再次被场景命中 | `mem_log` 记 `reactivate`，检索分加 recency 权重 | 「这条你两年前存过」 | ✅ |

**注意**：`near` 与 `same` 的边界不能交给单次视觉判定（实测三分类只对 1/4，见 [v2-pose-bench.md](v2-pose-bench.md) 第六节）。所以流程是**文本 claim 对齐 → 视觉复核 → 人确认**，`near` 一律先落变体。

### 2.5 四种写入等级（不同规则，这是弈识自己的设计，论文里没有）

| 写入源 | 记什么 | 能否新建 claim | 能否参与合并 | 能否覆盖别人 | 对 mastery | 置信度 |
|---|---|---|---|---|---|---|
| **收藏**（用户点了收藏/存入） | 只记 episode（视频+秒+原话），**不抽 claim** | ❌ | ❌（只做来源） | ❌ | 最高升到 `exposed` | 1.0（"我见过这句话"） |
| **模型推断**（ASR→LLM 抽取） | claim，`state=observed`，`attributed_to=model` | ✅ | ✅ 只能并入 `observed` | ❌ 不能覆盖实践/收藏 | 不动 | 由抽取置信度给 |
| **辅助实践**（看着教程做，成功） | `evidence(kind=assisted)` + 指向被用的 claim | ❌（只加证据） | ✅ 可让 claim `support++` | ✅ 可把 `observed` 提到 `practicing` | +1 档，封顶 `practicing` | 带时间戳的结果事件 |
| **独立实践**（没看教程也做成了） | `evidence(kind=independent)` + 可新建**用户原创 claim** | ✅（`attributed_to=user`） | ✅ 优先级最高 | ✅ 可判旧 claim 过时 | 可到 `demonstrated` | 带时间戳的结果事件 |

**仲裁优先级：独立实践 > 辅助实践 > 模型推断；收藏不参与仲裁（它只是"我保存过"，不是"这是对的"）。**
这条序关系**没有任何论文支持**，是弈识自己的产品判断，必须用 2.7 的验证集证伪/证实。

对应到现有代码：`store.set_mastery()` 的 `kind` 参数（`auto`/`manual`）要扩成四档；`engine.mark_use()` 的 `used/forgot` 两档也要扩。**这是数据模型变更，必须先改 spec（`docs/specs/v2-pose-evidence.md` 里已列为非目标，留到 v2.1）。**

### 2.6 与现有网页版的最小集成（不改 schema、不改接口语义）

1. **侧车文件**：`data/resources/<id>/pose.json`（姿态扫描 + 证据实例），由新工具 `tools/pose_scan.py` 生成。**不加表、不加列。**
2. **现有接口加只读字段**：`GET /api/resources/<id>` 的返回体加 `"pose": {...}`（additive，不删不改已有字段）。
3. **阅读器**：章节卡片下加一行「姿态证据 · N」，点开抽屉看帧 + 回跳（复用现有 `/media/<rid>/clip.mp4` 的 Range 流与 `?t=` 跳转）。
4. **智慧树抽屉**：claim 下加「N 条证据 / 1 条变体」，点「撤销合并」走 C2 的 `unmerge` 事件。
5. **依赖**：MediaPipe 只在 `tools/pose_scan.py` 里 import → 必须登记进 `deps.allow.json`（Apache-2.0），**不能进 `app/`**（保持 app 零新增依赖）。

### 2.7 验证样本与通过条件

**Demo 验收（现在就能过）**

| 项 | 通过条件 | 现状 |
|---|---|---|
| 两条同姿视频聚合 | 同一个 claim 下 2 条来源（V2@150.5s、V4@40.0s），`support=2` | ✅ 已复现 |
| 保留变体 | 近似姿势（V4@54s 膝盖微曲）单独成变体，不并入主 claim | ✅ |
| 真实截图 | 每张图来自 `data/resources/<id>/clip.mp4` 的真实抽帧 | ✅ |
| 回跳原始片段 | 点截图 → 视频从该秒起播（HTTP 206 Range 实测通过） | ✅ |
| 撤销合并 | 点按钮 → 来源回到各自章节，claim 不删 | ✅（Demo 为前端演示，未写库） |

**v2 指标验收（现在**没**过，必须写出来）**

| 指标 | 目标 | 实测 | 结论 |
|---|---|---|---|
| 图片量 ≤ 均匀的 40% | ≤40% | R2：49%（V1）/93%（V4）/72%（V2）/81%（对照） | ❌ 未达标 |
| 同时 D 点覆盖 ≥0.8（±2s） | ≥0.8 | R2：0.33（V1）/0.83（V4） | ❌ 未达标 |
| 视觉门控召回 | ≥0.85 | 0.652–0.696 | ❌ 未达标 |
| same/near 三分类 | ≥0.8 | 1/4（4 组） | ❌ 未达标（样本太小） |
| 单资源 10 分钟成本 | ≤$0.02 | 约 $0.009（由 $0.0044/5min 外推） | ✅ |
| 重分析 5 分钟视频 | ≤30s | 25.2s | ✅ |

**结论：v2 的「便宜」已经证明了，「准」没有。** 所以下一步不该继续做抽帧，而该做**读图**（分辨率、多图对比、给模型看原话+帧的联合判断）。

---

## 三、B · 推荐架构：三层证据管

```
Tier 0  零 token 量测（本地，免费）
        ffmpeg probe: 切点 / 冻结 / 逐秒运动      ← 已有 vision.probe
        MediaPipe 2fps: 33 点姿态 / 主体出现段     ← 实测 12× 实时
        ↓ 产出：occurrence 列表 + 场景切点 + 运动曲线

Tier 1  候选选择（本地，免费）
        每个 occurrence 取 1–2 张；每 30s 兜底 1 张
        预算器：默认 ≤6 图/分钟、单资源 ≤120 图；超了自动降到 1 张/12s
        ↓ 产出：candidate 列表（带 why：pose_change / hold / floor / scene）

Tier 2  视觉复核（付费，唯一花钱的地方）
        deepseek-flash，整帧 640×360、detail:low（≈300 tok/图）
        输出结构化：{subject, full_body, static, desc}
        不确定时（subject=true 但 full_body=false）才升级：**整帧高分辨率**重送
        （实测：裁切到人体框反而让召回从 0.65 掉到 0.35）
        ↓ 产出：evidence（t, frame, desc, ok）

Tier 3  按需回看（用户触发，近乎免费）
        点 claim → 现切 ±6s 证据短片 + 该秒帧；本地有 clip，不用重下
```

**分级送图 + 停止条件（可执行）**

| 条件 | 动作 |
|---|---|
| 连续 5 张门控判「无主体」 | 该段停止送图，跳到下一个 occurrence |
| 该资源所有 occurrence 都有 ≥1 张证据 | 停止 |
| 预算用尽（默认 6 图/分钟） | 降到 1 张/12s，只保兜底 |
| 最近 20 张只新增 1 个新证据（边际收益 <5%） | 停止 |
| 用户点「这些都对」/「这条不对」 | 把门控结果落成 few-shot 样例，下次同 UP 先用 |

**为什么不是「直接上更强的多模态模型」**：实测天花板在门控召回 0.65，而成本只有 $0.004/5min。**现在加钱买准确率的边际收益，低于先把「送什么图」修对**。等 Tier 1/2 的召回上到 0.85 再谈换模型。

**备选方案与取舍**

| 方案 | 做法 | 优点 | 代价 | 结论 |
|---|---|---|---|---|
| **B1（推荐）** | 上述三层证据管 | 便宜、可解释、可回跳；与 A/C 解耦 | 需要门控 + 预算器两段代码 | ✅ |
| B2 | 整片交给长上下文视频模型 | 一次搞定 | 成本不可控、不可复现、给不回「哪一秒」 | ❌（与 DESIGN 既有判断一致） |
| B3 | 均匀抽帧 + 只给模型看 | 最稳的覆盖 | 实测 $0.0044/5min、100% 覆盖但 74% 的图是废帧 | 作为**兜底**保留（U），不作为主路径 |
| B4 | 纯姿态关键点做同姿判定 | 零 token | **实测跨视频同姿距离 0.377 > 同视频近姿 0.104**，判不了 | ❌ 只做触发，不做判定 |

---

## 四、一个真实数据示例（Demo 用这一条）

**聚合关系**（人工确认后写进 Demo；v2 由关系判定产出）

```
claim  站姿显瘦：重心偏到一侧，一只脚微微向前
├── 来源 1  V4《万能显瘦拍照法》 t=40.0s
│          「站姿拍照让拍摄者离两米、手机放胸前、脚底贴边，再膝盖微屈斜侧向前」
│          证据帧 t=44s（现场示范，叉腰站姿）
├── 来源 2  V2《如何在照片中摆出优雅女士的姿势？》 t=150.5s
│          「不要把重心平均压在两只脚上，而是把重心转到一侧，再让一只脚微微向前」
│          证据帧 t=164s（白裙叉腰站姿，样张，画面里烧着同一句话）
└── 变体    V4 t=54s 「膝盖微曲、重心更低」
           姿态距离 0.104（近），单独保留，不并入
```

**真实姿态距离**（`exp/demo_build.py` 实算，髋中心归一 + 髋线转正 + 12 关节平均欧氏）：

| 比较 | 距离 |
|---|---|
| V4@44（叉腰站姿）× V2@164（白裙叉腰） | **0.377** ← 跨视频「同姿」 |
| V4@44 × V4@54（膝盖微曲） | **0.104** ← 同视频「近姿」 |
| V4@44 × V4@38（坐姿） | 0.595 ← 明显不同 |

这组数字就是「为什么变体要单独留」的直接证据：**如果按关键点阈值 0.2 合并，跨视频的同姿（0.377）会被判成不同、而同视频的近姿（0.104）会被误合并。**

Demo 页：`exp/demo/index.html`（数据内联，图片与视频指向本机 `http://127.0.0.1:8902/media/...` 的真实文件）。

---

## 五、最小集成方案（版本化，按风险从低到高）

| 步 | 改什么 | 风险 | 门禁 |
|---|---|---|---|
| 1 | 新增 `tools/pose_scan.py`（读 `clip.mp4`，写 `pose.json`） | 零（不碰 app） | `gate.py deps` 登记 mediapipe |
| 2 | `/api/resources/<id>` 返回体**追加** `pose` 字段 | 低（additive） | 现有 API 测试不破 |
| 3 | 阅读器加「姿态证据」行 + 抽屉 | 中（前端） | 手动回归 3 条片子 |
| 4 | `claim_period` 双时态表 + `mem_log` | **高（数据模型）** | 必须先改 spec 并重跑选型 |
| 5 | 四档写入规则（收藏/推断/辅助/独立） | 高（语义） | 20 条用例 |

**第 4、5 步不在 v2 范围**（spec 的非目标里写死），因为它们是数据模型变更，按 `AGENTS.md` 第三条必须走完整的 spec 评审 + 选型校验。

---

## 六、实测 / 文档 / 假设（三栏分开）

**实测（本机跑过，可复现）**
- 4 条真实 B 站视频端到端摄入（ASR→章节→claim），36 个人工标注点。
- 6 种送图策略的图片数 / tokens / 费用 / 延迟（`exp/bench/*.json`）。
- 视觉门控 vs 人工标注：准确率 0.78–0.81、召回 0.65–0.70、特异度 1.00。
- 裁切送图召回下降（0.65 → 0.35）。
- 跨视频同姿距离 0.377 > 同视频近姿 0.104。
- 配对三分类 1/4（4 组，样本极小；换一个证据帧结论就变）。
- 姿态扫描 12× 实时；360P 码率 28–53KB/s；wav 比视频大。
- 中文路径导致 MediaPipe 打不开模型。

**文档（别人写的，我引用了但没复现）**
- 各仓库许可与活跃度（GitHub/LICENSE，2026-11-30）。
- DeepSeek 定价与视觉 token 上限（官方文档，2026-11-30）。
- Graphiti `valid_at/invalid_at/created_at/expired_at` 字段与失效规则；Mem0 的 ADD/UPDATE/DELETE/NONE 与 2026-04 ADD-only 变更。
- Zep CE 停止维护；bilibili-api 关停；BBDown 归档。
- MediaPipe Apache-2.0 / RTMPose Apache-2.0 / Ultralytics AGPL-3.0 / OpenPose 非商用。
- 论文机制：VideoAgent（平均 8.4 帧）、AKS（固定预算选帧）、Frame-Voyager（一半帧数）、QVHighlights（IoU 指标）。

**假设（未验证，别当结论用）**
- 提高到 1280 宽、`detail:high` 能把门控召回从 0.65 拉到 0.85 —— 未测。
- 20 组配对能把三分类稳定到 0.8 —— 未测。
- 姿态关键点用 **world 坐标**（MediaPipe 33 点带 z/米制）跨机位后距离会收敛 —— 未测（本次只用了 2D + 归一）。
- 「独立实践 > 辅助实践 > 推断」的仲裁序 —— 没有任何论文支持，纯产品假设。
- 6–10 秒证据短片够用 —— 未做用户测试。
- 收藏不参与矛盾仲裁 —— 产品假设。

---

## 七、下一步（如果只做一件事）

**把「读图」修对，而不是把「抽帧」修复杂。**

具体三条：
1. 门控提示词加「原话上下文」：把该时刻的 ASR 原话一起给模型（实测里从没给过），看召回能不能从 0.65 抬起来——这是最便宜的一次实验。
2. 分辨率对照：640×360 vs 1280×720、`low` vs `high`，在同一批 23 个正样本上量召回与 token。
3. 20 组配对的同姿/近姿判定，并试「两张图 + 两句原话」的四元组输入。

三条都做完，再决定要不要动数据模型。
