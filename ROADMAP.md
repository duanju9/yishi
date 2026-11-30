# ROADMAP · 我们希望做到什么

> 一句话：**你收藏过的东西，在你需要的那一刻出现。**
>
> 现在只打通了一个平台（B 站），但记忆体系的骨架是通用的。下面写清楚：
> 已经做到哪、希望做到哪、以及为什么按这个顺序。

---

## 三个阶段

### 现在（已跑通，可演示）

**一个平台 + 一套记忆体系。**

| 能力 | 证据 |
|---|---|
| B 站摄入：链接 → 30 秒 → 章节 / 关键帧 / claim | `python tools\ingest_cli.py <链接>` |
| 无字幕时本地 ASR，秒级时间戳 | SenseVoice，80 秒音频 5 秒 |
| 章节按停顿与话题漂移切分 | 5m40s 视频 → 5 章 |
| claim 抽取（DeepSeek），失败自动回退规则 | 养鱼视频 3 章 / 8 条 |
| claim 级归并：同一件事只加来源 | 重灌 → 新增 0 / 并入 8 |
| 冲突判定：两条都留，人来裁决 | 底砂案例，2 条真实矛盾 |
| 掌握度 / 沉淀 / 场景检索 | 表层·中层·深层 + 实战检索 |

规模：107 个来源 / 69 个主题 / 241 条 claim。

---

### 下一步（这是最想找人一起做的）

**把记忆从"能查"变成"能带走、能对比"。**

1. **导出 Markdown**（issue #7，P0）
   每个 topic 一个 `.md`，claim 是带块引用的列表项，来源是带秒数链接。
   做完之后，弈识就从"另一个库"变成"进料口"——直接落进 Obsidian 那套生态。

2. **人物视图**（issue #8，P1）
   从一个博主的输出倒推他的知识树：覆盖什么、密度如何、盲区在哪。
   两个博主并排，能看到他们真正对撞的地方。现在已经有用真实数据生成的离线样例。

3. **订阅 = 增量差分**（未提 issue）
   新内容进来只回答四种情况：**新的 / 我已经有 / 和我冲突 / 让我的旧知识过时**。
   第四种是这类产品真正的壁垒——知识不是越积越多，是要被替换的。

4. **检索排序接入质量分**（issue #4，P1）
   现在只用相关性和掌握度，`quality` 还没进排序。

---

### 以后（方向明确，但要有语料才能验证）

5. **多平台适配层**（issue #11，P1）
   视频、图文、长文、代码的"定位方式"不一样（秒数 / 图序 / 段号 / 文件行），
   但理解层完全复用。先做公众号（最容易、合规风险最低）。

6. **关键帧 OCR**（issue #6，P2）
   现在模型只"听"不"看"，板书、参数表、软件界面全丢了。

7. **时间轴**（issue #9，P2）
   同一个人两年前说 A、今年说 B，这是最有价值的信息之一。

8. **证据类型**（issue #10，P2）
   区分"给案例""给数据""只给结论"——决定一条 claim 可信到什么程度。

9. **平台扩张**：小红书 → 视频号 / 抖音 → X / GitHub。

---

## 我们希望成为什么

- **进料口**，不是笔记软件。写作去 Obsidian / Notion，我们负责把没消化的变成能用的。
- **可解释的记忆**，不是黑盒推荐。每条 claim 都能点回那一秒，每次归并都有理由。
- **本地优先**，不是又一个云端账号。不碰登录态，模型可换，数据能导出。

## 我们不做什么

- ❌ 不做笔记编辑器
- ❌ 不做通用聊天：所有对话必须落在 claim 上，答完要能指回来源
- ❌ 不做刷不完的信息流：订阅只在有增量时通知
- ❌ 不做"博主评分"：只给结构，判断留给人
- ❌ 不碰登录态：拿不到就说拿不到，不用标题编内容

---

## 全部需求（20 条，都带验收标准）

| # | 优先级 | 内容 |
|---|---|---|
| [#1](https://github.com/duanju9/yishi/issues/1) | P0 | 回溯归并 232 条历史 claim |
| [#2](https://github.com/duanju9/yishi/issues/2) | P1 | topic 聚合：同主题两派做法收拢 |
| [#3](https://github.com/duanju9/yishi/issues/3) | P1 | 跨 UP 多来源验证 |
| [#4](https://github.com/duanju9/yishi/issues/4) | P1 | 检索排序接入质量分 |
| [#5](https://github.com/duanju9/yishi/issues/5) | P2 | 文章 / PDF 接入 |
| [#6](https://github.com/duanju9/yishi/issues/6) | P2 | 关键帧 OCR |
| [#7](https://github.com/duanju9/yishi/issues/7) | **P0** | 导出 Markdown |
| [#8](https://github.com/duanju9/yishi/issues/8) | P1 | 人物视图 |
| [#9](https://github.com/duanju9/yishi/issues/9) | P2 | 时间轴 |
| [#10](https://github.com/duanju9/yishi/issues/10) | P2 | 证据类型 |
| [#11](https://github.com/duanju9/yishi/issues/11) | P1 | 平台适配层 |
| [#12](https://github.com/duanju9/yishi/issues/12) | **P1** | 通用底层 vs 特化场景（压缩/检索/缺口的关键） |
| [#13](https://github.com/duanju9/yishi/issues/13) | P1 | 主动推送与「今天该复习」入口 |
| [#14](https://github.com/duanju9/yishi/issues/14) | P1 | 摄入时顺手复习 |
| [#15](https://github.com/duanju9/yishi/issues/15) | P2 | 体系/主干落库并进检索 |
| [#16](https://github.com/duanju9/yishi/issues/16) | P2 | 枝名生成收紧（别再出「AI」「三点」） |
| [#17](https://github.com/duanju9/yishi/issues/17) | **P1** | 事件分析：用知识体系推演影响链 |
| [#18](https://github.com/duanju9/yishi/issues/18) | P1 | 写作：热点 + 我的视角，MCP 发布 |
| [#19](https://github.com/duanju9/yishi/issues/19) | **P1** | 老师形态：L0–L5 进化路线、诊断、作业、批改 |
| [#20](https://github.com/duanju9/yishi/issues/20) | **P1** | 对标博主 → 成长路径 → 补基座（防懂哥） |

---

*最后更新：2026-11-30 · v0.4 · 单平台闭环已通，记忆体系是核心*
