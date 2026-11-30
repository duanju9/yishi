# 章节切分（chapterize） 规格

实现：`app/pipeline/chapters.py`（`build` / `snap` / `_title` / `_summary`）、`app/pipeline/run.py::_demo_chapters` 与 `run._run` 的调用顺序；切点来自 `app/pipeline/vision.py::probe`。

## 目标

把带时间戳的字幕切成有起止时间、标题、摘要、关键词的章节：靠停顿 / 时长 / 话题漂移切分，边界吸附到镜头切点，合并 <9 秒的碎片章，并把"没人说话但画面在动"的演示段单独成章。

## 非目标

- 不做语义 / LLM 切章：`chapters.build` 只用停顿、时长、字 bigram 新颖度；DeepSeek 在切完章之后才调用，只改标题 / 摘要 / 知识（顺序见 `run._run`）。
- 不做说话人分离、逐句对齐、字幕校正：`cues` 只有 `{start, end, text}`（`asr.transcribe` / 平台 CC）。
- 不把固定时长切片当主策略：`max_len=110.0` 只是兜底，不是每 N 秒一刀。
- 不做跨语言：`STOP`、`TITLE_HINTS` 与 bigram 都按中文；ASR 固定 `language="zh"`。
- 不做画面内容理解：演示段只看全画面帧间运动 `motion`，不识别"是不是在操作软件 / 写板书"。
- 不保证演示段不与父章节重叠：见"已知限制"。
- 不切分 P / 集：P 在摄入层已拆成独立资源。
- 不做章节富文本、emoji、markdown；标题是纯文本截断。

## 方案

### 切分规则（`chapters.build(cues, duration, max_len=110.0)`）

- 逐句遍历，维护当前章 `cur` 与章内 bigram 计数器 `grams`。
- 切点条件（三者任一成立，且当前章已有 ≥2 句）：
  `(gap >= 2.2 and span > 25) or span >= max_len or (nov > 0.82 and span > 20)`
  - `gap = c["start"] - prev["end"]`；`span = cur["end"] - cur["start"]`；
  - `nov = _novelty(grams, text) = 1 - 本句 bigram 在章内已出现的数量 / 本句 bigram 总数`；
  - `_bigrams` 只保留中文 / 字母 / 数字，2 字滑窗；`grams` 过滤 `STOP`（"我们 / 这个 / 然后 / 所以 / 现在 / 其实 …"）。
- `max_len` 默认 110.0；`run._run` 不传，走默认。
- 标题 `_title`：
  1. 前 6 句里找 `分为 / 分成 / 包括 / 叫做 / 指的是`，取右侧 4–18 字；
  2. 否则给 6–26 字的句子打分：章关键词命中数 + 主题词（"特点 / 区别 / 方法 / 关键 / 就是 / 原理 / 为什么"）加 1.2 − `|len-16|/30`，取最高；
  3. 否则用前两个关键词拼接（≤16 字）；
  4. 否则首句截 18 字。
- 摘要 `_summary`：前 2 条 cue 拼接，≤96 字；关键词 `keywords` 取章内 top 6 bigram（过滤 `STOP` 与纯数字）。
- 全章 `text` = 所有 cue 文本直接拼接（无分隔符）。
- 函数签名里的 `duration` 当前未被使用（保留参数）。

### 边界吸附（`chapters.snap(chapters, cuts, window=1.8, min_len=9.0)`）

- 从索引 1 开始处理（第 2 章起，第 1 章的 start 不动），找 `|cut - start| <= 1.8` 的最近切点 `target`。
- 仅当 `prev["end"] <= target < cur["end"]` 时同时改 `cur["start"] = target` 与 `prev["end"] = target`——只往后挪，不吃掉上一章。
- 无切点时仍执行碎片合并（这是 AUDIT 记录过的静默 bug：早期实现无 cut 直接 `return`，合并永远不跑）。
- 合并：`ch["end"] - ch["start"] < 9.0` 的章并入前一章（延长 `prev["end"]`、拼 `cues`）；最后一章 <9 秒时并入倒数第二章（前提 `len(merged) >= 2`）。
- 合并后 `title / summary / keywords` 不重算（保留被并入章之前那一章的字段），只更新 `end / cues`。

### 演示段（`run._demo_chapters(chs, pb, cues, min_gap=5.0)`）

- 前置：`chs` 非空且 `len(cues) >= 3`。
- 找相邻 cue 的空档 `gap = cur["start"] - prev["end"] >= 5.0`，记 `(prev["end"], cur["start"])`。
- `idle = max(0.8, (pb["motion_p95"] or 1.0) * 0.25)`；空档内若有 motion 且平均 `y >= idle` → 新增一章：
  `{"idx": -1, "kind": "demo", "title": "演示（无讲解）", "start": a, "end": b, "summary": "这一段没有讲解，但画面一直在变——多半是操作或演示。", "text": "", "keywords": [], "knowledge": [], "cues": []}`。
- 所有章按 `start` 重排并重编 `idx`；`run._run` 对 `kind=="demo"` 的章不做知识抽取（`items = []`）。
- 调用顺序：`build` → `vision.probe` → `snap` → `_demo_chapters` → `vision.plan_with`（`run._run` 的 4.x 段）。

### 选型（补做，本次不改代码）

| 路线 | 结论 | 依据（2026-11-30 运行 `gate.py oss`） |
|---|---|---|
| 现状：规则切分 + ffmpeg `scdet` 切点 | 保留 | 无新依赖、可解释、失败可退 |
| `Breakthrough/PySceneDetect` | 待评估 | 综合 0.97，建议"直接用"；但它只解决"镜头切点"，不解决"按内容切章"，换库要动 `probe` 链与 `deps.allow.json` |
| 固定时长切片 | 否 | 会切断句子（`VIDEO_PIPELINE.md` 方案 A） |
| LLM 直接切章 | 否 | 成本 / 不可复现；当前 LLM 在切章之后才调用 |
| 说话人分离 / 音频事件 | 否 | 无依赖、无标注数据 |

结论：保留规则切分。若切点质量成为瓶颈，优先薄封装 PySceneDetect，而不是继续往规则里加阈值；该替换不在本次改动范围。

### 已知限制

1. 停顿分支还要求 `span > 25`：短章里的长停顿不切。`test_build_splits_on_long_pause` 的样例实际由 `nov=0.857`（`>0.82`）触发，不是停顿分支——名字与行为不符。
2. `TITLE_HINTS` 与 `turn` 在 `build` 里算出来后只有一个 `if turn and ...: pass`，不参与切章（死代码）。
3. 演示段与父章重叠：演示段来自 cue 空档，若 `build` 没在该空档切章，父章区间包含空档；`_demo_chapters` 只 append，不裁父章。实测：父章 `20–44` + demo `26–40` 同时存在。现有测试用人工构造的相邻章（0–10 / 22–40）回避了这点。
4. `snap` 合并碎片章后不重算标题 / 摘要 / 关键词，可能出现"标题只覆盖前半章"。
5. `build` 的 `duration` 参数未使用；`_summary` 只取前 2 条 cue，长章摘要可能不覆盖结论。

## 验收

- [ ] `test_build_splits_on_long_pause`：≥2 章（注意该样例实际由 `nov > 0.82` 触发）。
- [ ] `test_build_respects_max_length`：`max_len=60` 时所有章 ≤75 秒。
- [ ] `test_build_keeps_all_cues`：20 条 cue 全保留，`sum(len(ch["cues"])) == 20`。
- [ ] `test_snap_moves_boundary_to_cut`：`10.6 → 10.9`，前章 `end` 同步改为 `10.9`（`window=1.8`）。
- [ ] `test_snap_merges_short_chapter`：4 秒章并入前章，`len(out) == 2`，`out[0]["end"] == 24.0`（`min_len=9.0`）。
- [ ] `test_demo_chapters_inserted_when_silent_and_moving`：空档 10–22 且 motion=5.0 / p95=8.0 时恰好 1 个 demo 章，起止为 10.0–22.0。
- [ ] `test_demo_chapters_skipped_when_picture_still`：motion=0.2 时不产生 demo 章（`idle = max(0.8, 8.0*0.25) = 2.0`）。
- [ ] 常量核对：`gap >= 2.2`、`span > 25`、`max_len = 110.0`、`nov > 0.82`、`span > 20`、`len(cur["cues"]) >= 2`；`snap` 的 `window = 1.8`、`min_len = 9.0`。
- [ ] 无切点时合并仍生效：`chap.snap(chs, cuts=[])` 走 `test_snap_merges_short_chapter` 同款断言。
- [ ] 调用顺序：`run._run` 中 `chap.build` → `vision.probe` → `chap.snap` → `_demo_chapters` → `vision.plan_with`（可对照源码 4.x 段）。
- [ ] 重叠缺陷回归（当前无测试，待补 `tests/test_chapters.py`）：用 `build` 产出的连续章 + 空档内 motion 高于 `idle`，断言 demo 章没有落在父章区间内部；在修复前该断言应为红。

## 依赖

无新增依赖（`re` / `collections` 标准库）。镜头切点由 `media.ffmpeg()` 提供，即已登记的 `imageio_ffmpeg`（BSD-2-Clause）。

## 变更记录

- 2026-11-30 补写历史功能 spec（原实现无 spec）
