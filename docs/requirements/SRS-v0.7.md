# 弈识 YISHI · 需求规格说明书（SRS）

> 版本 v0.7 · 2026-12-01 · 对应代码：`feat/intent-recall` 分支
> 仓库：<https://github.com/duanju9/yishi> · 分支 <https://github.com/duanju9/yishi/tree/feat/intent-recall>

## 1. 引言

### 1.1 目的

定义「把收藏的视频变成能按当下场景取用的知识」这一产品的**功能边界与验收口径**。
本文是需求基线：任何功能变更先改本文与 `docs/specs/*`，再动代码（AGENTS.md 第五条）。

### 1.2 范围

- **做**：B 站链接与本地视频的摄入、字幕/ASR、章节、关键帧、claim 抽取、入树与合并、冲突保留、
  变体保留、通用/特化分层、意图召回、黑话词典与渐进披露、复习与日历、体检。
- **不做**：登录态/付费墙绕过、多用户与权限、云端同步、跨平台（小红书/YouTube）解析、自动发布。

### 1.3 术语

| 术语 | 含义 |
|---|---|
| **claim** | 一句可独立使用的断言 + 出处（视频 id + 秒 + 帧），是检索与沉淀的最小单位 |
| **通用层 foundation** | 不绑定具体场地/姿态/主体的规律（如「机位越低越显腿长」） |
| **特化场景 scenario** | 绑定场地/姿态/主体的做法（如「咖啡店靠窗坐着拍」） |
| **变体 variant** | 同一知识点的不同说法，`claim_variants` 里保留双条，不合并 |
| **核心 core** | 去场景化的〈动作,效果,条件〉，只存在于侧车 JSON，不替换 claim |
| **vibe** | 感受标签（松弛感/氛围感…），必须绑参考帧，不能单独作为结论 |

### 1.4 参考

- 需求与设计决策：[`docs/decisions/KNOWLEDGE-SYSTEM-ADR.md`](decisions/KNOWLEDGE-SYSTEM-ADR.md)
- 架构与知识体系：[`docs/ARCHITECTURE-v0.7.md`](ARCHITECTURE-v0.7.md)
- 技术选型：[`docs/TECH-SELECTION.md`](TECH-SELECTION.md) · 架构选型：[`docs/ARCH-SELECTION.md`](ARCH-SELECTION.md)
- 测试记录：[`docs/research/FEATURE-TEST-LOG.md`](research/FEATURE-TEST-LOG.md)

## 2. 总体描述

### 2.1 产品定位

本机单人使用的**认知工作台**：视频是素材，claim 是货币，场景是检索入口，树是沉淀结构。
不追求"记住更多"，追求"已有的东西在真事上真的用得上"。

### 2.2 用户与场景

| 用户 | 场景 | 期望 |
|---|---|---|
| 摄影爱好者 | 收藏了几十条摆姿教程，出门前想问「咖啡店怎么拍」 | 一句话得到有顺序的做法，且能点回原视频那一秒 |
| 内容/剪辑学习者 | 想系统补「构图/光线」的底层规律 | 先给通用规律，再给具体参数 |
| 任何存档者 | 收藏夹越存越多，重开率趋零 | 系统能说「这条你已经会了」「这条有两种说法」 |

### 2.3 运行环境

Windows / macOS / Linux，Python 3.12，ffmpeg（`imageio-ffmpeg` 自带），可选本地 ASR 模型（约 900MB）、
可选 DeepSeek API Key。单机、无外网依赖也能跑（除 B 站拉流与可选 LLM）。

## 3. 功能需求

> 优先级：P0 必须有、P1 应该有、P2 可以以后。每条都有可判定验收。

| 编号 | 需求 | 优先级 | 验收口径 |
|---|---|---|---|
| FR-01 | 解析 B 站链接（BV/av/b23.tv/分享文本） | P0 | 返回标题/UP/时长/分P；非法链接给可读错误 |
| FR-02 | 多 P 视频按分P 独立建资源 | P0 | 同一 BV 的不同 P 是两条资源，互不覆盖 |
| FR-03 | 字幕三级降级：公开 CC → 本地 ASR → 用户 SRT | P0 | 每级失败写 `transcript_source` 并如实展示 |
| FR-04 | 本地 ASR 带真实时间戳（VAD 分段） | P0 | 每条 cue 有起止秒；点时间戳能跳到对应画面 |
| FR-05 | 按停顿与话题切章节，并吸附镜头切点 | P0 | 章节首尾相接无空洞；边界与画面内容一致（抽检 20 条） |
| FR-06 | 从画面真抽关键帧与分镜图 | P0 | 帧文件存在且可回放；分镜按镜头时长成比例 |
| FR-07 | 用 LLM 抽 claim（不可用时规则回退） | P0 | 每条 claim 有原文、秒数、类型；失败不中断流水线 |
| FR-08 | claim 入树：能合并就合并，不新增重复节点 | P0 | 重灌同一视频「新增 0 · 并入 N」 |
| FR-09 | 冲突保留双条，交给用户裁决 | P0 | `status=conflict` + `conflictWith` 双向；界面写「两种说法」 |
| FR-10 | 通用层 / 特化场景自动分层 | P1 | 每条 claim 有 `level` 与场景标签；噪声进 `noise` |
| FR-11 | 同一知识点的变体保留（不合并） | P1 | `claim_variants` 有 same/near；召回时变体只展示不排序 |
| FR-12 | 意图召回：一句话 → 有顺序的行动路径 | P0 | 返回 ≤8 步；通用层在依赖它的特化之前；每步有证据秒与回跳 |
| FR-13 | 本地视频上传并走同一条流水线 | P0 | 拖入 mp4 → 入队 → 完成；失败给可读原因 |
| FR-14 | 黑话词典（多领域）+ 渐进披露 | P1 | 词典字段齐全；接口返回本视频命中 + 全局置灰项 |
| FR-15 | 知识状态与实践证据 | P0 | 五档状态可写；每次变更落 `evidence` 事件 |
| FR-16 | 复习提醒 + 日历导出 | P1 | `/api/reminders` 有到期项；`.ics` 可被日历导入 |
| FR-17 | 收藏夹体检（冗余/降温/覆盖率） | P2 | 给出「可以不必再存」「在降温」清单 |
| FR-18 | 所有接口与页面在失败时如实报错 | P0 | 404/4xx 不静默；前端弹出可读错误（限次防刷屏） |
| FR-19 | 大响应压缩与条件请求 | P1 | `/api/state` gzip 后 <60KB；带 ETag 返回 304 |
| FR-20 | 媒体按 Range 回放、可拖动 | P0 | `/media/<rid>/clip.mp4` 支持 206 分段 |

## 4. 非功能需求

| 类别 | 要求 | 现状证据 |
|---|---|---|
| 性能 | 首屏可交互 <2s；大列表不卡顿 | `/api/state` 189KB→gzip 46.9KB；ETag 304；卡片 `content-visibility`；后台暂停轮询 |
| 可靠性 | 失败不假装成功；可重跑 | 失败写 `status=error` + `error` 原因；上传中断清理临时文件 |
| 隐私 | 不读 Cookie、不绕访问控制 | `bili.py` 只用公开接口；README 明示边界 |
| 可维护 | 五道门禁：spec/deps/tests/oss/自审 | `tools/check.py` 全过；98 条测试 |
| 可移植 | 不依赖系统 ffmpeg、不依赖云 | `imageio-ffmpeg` 自带二进制；纯 stdlib 服务 |
| 可解释 | 每条结论可回溯到秒与帧 | 抽屉里「原始来源」+ 播放器跳转 |

## 5. 外部接口

| 接口 | 方法 | 说明 |
|---|---|---|
| `/api/state` | GET | 树 + 枝 + 关联 + 事件（gzip/ETag） |
| `/api/resources` / `/api/resources/<id>` | GET/POST | 资源列表 / 详情 / 新建（B 站） |
| `/api/upload` | POST | 本地视频（原始字节 + `X-Filename`） |
| `/api/intent` | POST | 意图召回（返回 steps + evidence + gaps） |
| `/api/variants` · `/api/strata` | GET | 变体对 / 分层计数 |
| `/api/jargon` | GET | 黑话（`?domain=`/`?rid=`） |
| `/api/reminders` · `/api/calendar.ics` | GET | 复习 / 日历 |
| `/media/<rid>/…` | GET | 视频/帧（支持 Range） |

## 6. 验收与测试

- 功能冒烟：`exp/feature_smoke.py` → **16/16 通过**，记录见 [FEATURE-TEST-LOG.md](research/FEATURE-TEST-LOG.md)。
- 单元测试：`python -m pytest tests -q` → **98 passed**。
- 页面截图：`docs/research/shot-*.png`（知识树/调用/资源/收藏夹/自评/阅读器）。

## 7. 不在范围（明确不做）

1. 登录态、付费墙、DRM、私密视频——拿不到就明说拿不到。
2. 多用户/权限/云同步。
3. 自动发布、自动评论等对外动作。
4. 通用视频大模型"整片吞"（成本不可控、不可复现、给不回秒）。
5. 自动把核写进主库（等盲测通过，见 ADR D4）。
