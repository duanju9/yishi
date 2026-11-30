# claim 归并与冲突判定（claim-merge） 规格

实现：`app/pipeline/run.py`（`graft` / `_relations` / `_claim` / `_attach` / `relation` / `quality_of` / `_similar` / `_polarity` / `_numbers` / `_same_attribute`）、`app/pipeline/llm.py`（`judge_pairs` / `find_conflicts`）；数据落在 `engine.save_state()` 的 `state["nodes"][*]["moves"/"conflicts"]` 与 `store.knowledge`。

## 目标

新视频的每条 claim 先按规则在同枝找最相似的一条，再由（可选的）DeepSeek 语义裁判判 same / complement / conflict / unrelated：same 只给已有 claim 加来源并 `support++`，complement 新增一条，conflict 两条都留（新 claim 标 `status="conflict"` + `conflictWith`）；一章的 claim 全被吸收时不建节点。

## 非目标

- 不判对错：`quality_of` 只用于排序与冲突时的默认倾向，不判正确性（`run.quality_of` docstring）。
- 不自动删除 / 覆盖旧 claim：冲突只追加；没有 `outdated` 状态（`BLUEPRINT.md` 明说第四类"还没做"）。
- 不做跨枝归并：候选池只取 `n.get("branch") == home`。
- 不做全量两两比对：每条新 claim 只取最相似 top1；每批最多 8 对交 LLM；全片扫描 `old_pool[:24]` × `news[:12]`，`find_conflicts` 最多 4 对。
- 不用向量检索 / embedding：`engine.Index` 是字 bigram TF-IDF，`_similar` 是 bigram Jaccard；不引入 `sentence-transformers` 之类的新依赖。
- 不做无模型的语义冲突：没有 DeepSeek key 时只靠规则（极性 / 互斥数值），语义矛盾会漏。
- 不回填历史无 `cid` 的 claim：历史 move 只有再次被 `_attach` 命中时才补 `cid`，没有一次性回溯脚本（`DESIGN.md` 已知缺口 #1）。
- 不保证冲突条数完整：并入已有节点时 `moves` 上限 12、`conflicts` 上限 6，超出静默丢弃。

## 方案

### 规则层（`relation` / `_similar` / `_polarity` / `_numbers`）

- 归一：`_SYN = {"沙":"砂","公分":"厘米","呎":"英尺","ｆ":"f","／":"/"}`；`_grams` 去掉非字母数字后取 2 字滑窗集合；`_similar(a,b) = |A∩B| / |A∪B|`。
- `relation(a, b)` 判定顺序：
  1. `sim < 0.28`：若两边都有数值、`_same_attribute` 命中同一 kind、同 kind 取值无交集且 `sim >= 0.10` → `conflict`（如 f/2.8 vs f/8）；否则 `unrelated`。
  2. `_polarity(a) * _polarity(b) < 0` 且 `sim >= 0.35` → `conflict`。`_POS = ("要","应该","必须","建议","最好","记得","一定要","需要")`，`_NEG = ("不要","别","避免","千万别","不能","不必","禁止","慎用")`；先删 `_NEG` 再统计 `_POS`（避免"不要"里的"要"被算成肯定）。
  3. `sim >= 0.40` 且两边都有数值、同 kind 取值互斥 → `conflict`。
  4. `sim >= 0.62` → `same`；否则 `complement`。
- 数值抽取：`_APERTURE = f/(\d+(?:\.\d+)?)`（忽略大小写）、`_DIM = (\d+(?:\.\d+)?)\s*(mm|cm|米|m|档|秒|分钟|小时|天|%|倍|ev)`；"米"归一成 "m"。
- `_same_attribute` 要求同一 kind 的 `ATTR_WORDS` 在两边都出现；`ATTR_WORDS` 的键必须与 `_numbers` 的 kind 对齐（`f / mm / m / cm / 天 / 小时 / 分钟 / 秒 / ev / iso`）。
- `quality_of(meta, claims) = 0.42*传播 + 0.38*密度 + 0.20*新鲜度`：
  - 传播 `min(1, log10(max(view,1))/7)`；
  - 密度 `min(1, (claims / 分钟数) / 2.5)`，时长取 `part_duration` 或 `duration`，最小 0.5 分钟；
  - 新鲜度：一年内 1.0，之后每年 −0.18、下限 0.2；无 `pubdate` 记 0.6；兼容 ISO 日期字符串。

### 语义层（`_relations` / `llm.judge_pairs` / `llm.find_conflicts`）

- `llm.available()` 仅当 `YISHI_LLM_KEY` 或 `~/.dsh/.credentials.yaml` 里的 `DEEPSEEK_API_KEY` 存在时为真；无 key 时所有 LLM 调用跳过。
- `_relations(claims, pool)`：
  - 对每条 claim，按 `_similar` 对 `pool = [(node, move)]` 排序，保留 `sim > 0.05` 的 top1；
  - 最多 8 对交 `llm.judge_pairs`；返回 `{i: (node, move, verdict)}`，`verdict` 为 `{relation, why}`；
  - `judge_pairs` 失败 / 超时返回同长度占位 `{"relation":"","why":""}`，由 `graft` 退回 `relation()`。
- `llm.judge_pairs` 的判定口径：same / complement / conflict / unrelated；"判不准就选 complement，不要硬判冲突"。
- `llm.find_conflicts(news, olds, max_n=4)`：全片扫描用，只找"同一件事、做法 / 结论 / 数值互斥"的对；返回 `[{n, o, why}]`。
- `llm.chat` 对 429 / 500 / 502 / 503 重试 3 次（间隔 2 + 2i 秒），其余异常直接抛给调用方兜底。

### claim 结构（`_claim` / `_attach`）

- `_claim(k, meta, src, why="", status="ok")` 返回：
  `{cid, t, why, t_sec, from, q, status, sources, support}`；`cid = "c_" + md5(statement)[:8]`，`t_sec = k["t"]`，`sources` 初始 1 条 `{up, url, t, q}`。
- `_attach(move, meta, src, t)` 只对已有 claim 追加 `sources`，`support = len(sources)`，`q` / `from` 取更高质量来源；不新建 claim。
- 冲突 claim 额外带 `conflictWith: [旧 claim 的 cid]`；冲突记录 `node["conflicts"]` 另有 `{a, aFrom, aQuality, aUrl, b, bFrom, bQuality, bNode, why}`。

### 落地（`graft`）

- 先定整条视频的枝：`home, score = engine.detect_branch(state, res_text)`；`home == "b_inbox"` 或 `score < 0.3` 时用 `meta.tname` / top 关键词 `ensure_branch` 开新枝（名称截 8 字，颜色从 `PALETTE` 里取未用的）。
- 每章：
  - `claims` = `store.knowledge_of(rid)` 中 `segment_id == ch["sid"]` 的条目；
  - `src.quality = quality_of(meta, len(claims))`，`src.url = {url}?p={page}&t={int(ch.start)}`；
  - `best, best_score = idx.score(ch.title + summary + keywords)` 的最高分；
  - `best_score >= 0.55` → 并入已有节点；否则新建节点。
- 并入已有节点：
  - 候选池 = 同枝其它节点的 moves + `best` 自己的 moves；
  - `rel = _relations(claims, pool)`；
  - `same` → `_attach(move, meta, src, k["t"])`：`sources.append(...)`、`support = len(sources)`、`q` 取更大值、`from` 跟随更高质量来源；`merged++`；
  - `conflict` → `_claim(k, meta, src, why=v.get("why") or "", status="conflict")` + `conflictWith=[_cid(旧文本)]`，压入 `best.moves`（<12），并 append `best.conflicts`（<6）；`conflict_n++`；
  - 其余（complement / unrelated / 无 LLM 判定）→ `_claim` 入 `best.moves`（<12），`merged++`。
- 新建节点：
  - 先对同枝全量 `pool` 判一遍：`same` → attach；`conflict` → 保留为 `status="conflict"` 的 claim；其它 → 保留；
  - `kept` 为空（一章的 claim 全被 same 吸收）→ 不建节点（真压缩）；
  - 节点 `id = md5(rid+idx)[:8]`，`branch=home`，`keywords` = 章关键词 + `tags` + 标题词（去重，≤10），`triggers` 含 `ch.title` 与标题前 12 字，`moves = kept or [{t: summary}]`，`sources=[src]`，`layer="surface"`，`mastery=0`，`added++`。
- 全片扫描（仅 `llm.available()`）：
  - 旧池 = 同枝、且 `sources` 里不含本片 URL 的节点 moves，`[:24]`；新 claim 文本 `[:12]`；
  - `llm.find_conflicts` 最多 4 对；命中只 append `node["conflicts"]`（<6），**不新增 `status="conflict"` 的 claim**。
- 跨枝链接：本章节点标题对其它枝 `idx.score` 前 3、`s > 0.42` 且分支不同时，在 `state.links` 加一条（`w = round(min(0.9, s), 2)`，`why="同一个动作在另一个领域里出现过"`）。
- 最后 `engine.save_state(state)`；返回 `{"added", "merged", "conflicts"}`（函数注解写 `-> int`，实际是 dict）。

### 选型（补做）

| 路线 | 结论 | 理由 |
|---|---|---|
| 纯规则 | 否 | `DESIGN.md` 实测「底砂全部捞出」vs「推荐火山石」字面相似度 0.12 → unrelated；规则判不了语义矛盾 |
| 纯 LLM 两两判定 | 否 | 组合爆炸、成本与延迟不可控；无 key 时链路必须能退化 |
| embedding 向量召回 | 否 | `sentence-transformers` 等不在 `deps.allow.json`，模型体积 / 离线成本高，且仍需要 LLM 判"是否矛盾" |
| 规则预筛 + LLM 裁判（现状） | 保留 | 便宜的一层挡掉大量候选，语义层只处理 top1；无 key 时退规则 |

这是流程编排 + 业务判定，没有可直接替换的同类库，未跑 `gate.py oss`。

### 已知限制

1. `_relations` 每条只对 top1（`tops[:1]`），跨章 / 跨枝的"第二个相似 claim"不会被判；`DESIGN.md` 写的"同枝各取前 20"未实现。
2. 全片扫描只写 `node["conflicts"]`，不产生 `status="conflict"` 的 claim；`conflictWith` 只在单条判定路径写。与 `DESIGN.md` "conflict → 新增一条 status=conflict 的 claim"不完全一致。
3. **新建节点路径同一冲突被计两次**：`conflict_n += 1` 在 kept 构建循环和随后的 node.conflicts 循环各执行一次。实测一条冲突返回 `conflicts=2`、`conflicts` 只有 1 条，导致 `resources.conflicts` 虚高。
4. 并入已有节点时 `best.moves` 满 12 后，新 claim 被静默丢弃（`if len(best["moves"]) < 12` 的 `continue`）；`conflicts` 满 6 同样丢弃。
5. `_attach` 不做来源去重：同一 URL 被重复 attach 会重复计入 `support`。
6. 规则的 `sim` 是字面 Jaccard，换述 / 同义召回差；`_SYN` 只有 5 组。
7. 质量分不是正确性；`view` 为 0 时传播项为 0。
8. 历史 move 无 `cid` 时只有再次 `_attach` 才补，未回填。

## 验收

- [ ] `test_relation_same_for_identical`：完全相同 → `same`。
- [ ] `test_relation_conflict_on_opposite_polarity`：`要…` vs `不要…` → `conflict`。
- [ ] `test_relation_conflict_on_mutually_exclusive_numbers`：`f/2.8` vs `f/8` → `conflict`（走 `sim < 0.28` 的数值分支）。
- [ ] `test_relation_unrelated_for_different_topics`：不同主题 → `unrelated`。
- [ ] `test_polarity_negation_not_counted_as_positive`：`_polarity("不要这么做") < 0`，`_polarity("要这么做") > 0`。
- [ ] `test_claim_has_cid_and_single_source`：`cid` 以 `c_` 开头、`support == 1`、`sources` 1 条、`status == "ok"`。
- [ ] `test_attach_adds_source_instead_of_new_claim`：`support == 2`、`sources` 2 条、`q == 0.9`。
- [ ] `test_attach_keeps_best_quality_attribution`：`from` 变为更高质量来源的 UP。
- [ ] `test_quality_monotonic_in_views` / `test_quality_monotonic_in_claim_density` / `test_quality_decays_with_age` 通过。
- [ ] 阈值：`graft` 只在 `best_score >= 0.55` 时并入已有节点；`detect_branch` 的 `home == "b_inbox"` 或 `score < 0.3` 才开新枝（可对照源码常量）。
- [ ] 冲突两条都留：stub `llm.judge_pairs` 返回 `[{"relation":"conflict","why":"..."}]` 后调 `graft`，新节点 `moves` 里存在 `status == "conflict"` 的 claim，且旧节点的旧 move 仍在（可用 `tools/debug_conflict.py` 或临时脚本复核）。
- [ ] 真压缩：stub 返回 `{"relation":"same"}` 时，`graft` 返回 `added == 0`、`merged >= 1`，且不新增节点。
- [ ] 无 key 降级：`llm.available() == False` 时 `run._relations(...)` 每个 claim 的值为 `(node, move, {})` 且不抛错，`graft` 用 `relation()` 兜底。
- [ ] 上限：并入已有节点时 `moves` 超过 12、`conflicts` 超过 6 后不再 append。
- [ ] 计数一致性（**当前红灯**）：`graft` 新建节点路径一条冲突应只记 1 次；实测返回 `conflicts == 2`、节点只有 1 条 `conflicts` 记录，修复前该条不得勾选。

## 依赖

无新增依赖（`hashlib` / `json` / `re` 标准库；DeepSeek 走 `urllib`，不是 Python 包）。`deps.allow.json` 不变。

## 变更记录

- 2026-11-30 补写历史功能 spec（原实现无 spec）
