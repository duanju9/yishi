# 场景检索（recall） 规格

实现：`app/engine.py` 的 `Index`、`recall`、`best_timestamp`；接口 `POST /api/recall`（`app/server.py`）。

## 目标

一句中文处境描述 → 最多 8 条有序可执行的步骤，每条带出处 URL 与视频秒数；跨领域提问能通过「内核 / 可迁移」字段命中其他枝的知识点。

## 非目标

- 不生成新知识：只从已入库节点的 `moves` 里挑选、排序、截取，不改写 claim。
- 不做向量检索、embedding、分词模型：中文只按字符二元组（bigram）切，不做词性 / 句法。
- 不做多轮对话、指代消解、查询改写；一次请求只处理一句 query。
- 不检索原始字幕全文；索引只覆盖节点字段（标题 / 关键词 / 触发词 / essence / moves / 内核 / 可迁移 / 枝名）。
- 不做点击反馈学习或个性化排序；排序只由文本相似度 + 手写概念表决定。
- 无相关节点时返回 `empty: true`、`steps: []`，不编造步骤。
- 不保证覆盖所有领域；未入库的问题不猜。

## 方案

### 索引（`Index`）

- 字符 bigram TF-IDF，节点级文档；IDF = `log(1 + N / (1 + df))`，向量分量 = `(1 + ln tf) × idf`，用余弦相似度。
- 字段权重用「重复字符串」实现：
  - `core`（内核）× 3
  - `transfers`（可迁移场景）× 2
  - `title` / `keywords` / `triggers` × 2
  - `essence` / `moves[].t` / 枝名 × 1
- `b_inbox`（待分类）不进索引：没归位的知识不参与作答。
- 中文停用 bigram（`STOP`）剔除；非中文与数字不参与 bigram。

### 打分（`Index.score`）

- 相似度 × 2.6；
- 显式命中：关键词每个 +0.055，触发词（≥4 字，包含或反向包含）+0.12，标题前 6 字出现在 query +0.06；
- 手写概念表 `CONCEPTS`：命中加分 +0.16、反向惩罚 −0.15，总修正限 `[-0.32, 0.44]`；
- 总分 > 0.02 进入候选，降序返回。

跨领域命中就是靠 `core ×3` / `transfers ×2`：例如「系统故障怎么通知客户」能匹配到值班通知节点的可迁移场景「系统故障告警」。

### 从候选到步骤（`recall`）

1. 意图：取前 8 个候选按枝投票，保留票数 ≥ 最高票 42% 的枝；置信度 = `min(0.97, 该枝票占比 + 0.3)`。
2. 选点：分数 ≥ `max(0.10, 最高分 × 0.36)`，每枝最多 2 条、总数 ≤ 5。
3. 前置展开：依赖节点 `mastery < 55` 时，把它插到当前节点之前（最多 2 个额外节点）。这保证步骤顺序是「先补地基，再做动作」。
4. 动作预算：`[2, 2, 2, 1, 1, 1, 1, 1]`，最多 8 步；节点 `mastery ≥ 80` 或是他人的前置时压到 1 条。
5. 去重：与已选动作 bigram 重合 > 50% 的丢弃；无动作的节点不产出步骤。
6. 出处：优先该动作自己的 `sources`（按 `q` 取最高），否则用节点第一个来源；秒数由 `best_timestamp` 按标签与 query 的重合挑；链接补 `?t=` / `&t=`；`source.t` 是秒数。
7. 附加信息：`gaps` ≤ 2（前置掌握 < 45% 或同枝冷门节点），`links` ≤ 2（跨枝潜在关联，权重 ≥ 0.6），`stats`（来源数 / 分钟 / 节点数 / 预计秒数 `max(20, 步数 × 11)`）。

### 分层

`layer_of(mastery)`：`< 50` = surface，`50–67` = mid，`≥ 68` = deep。步骤里的 `layer` 随节点掌握度。

### 选型与被否

- 选：字符 bigram TF-IDF + 手写概念表 + 内核 / 可迁移加权。全部标准库，离线、可解释（能直接看每个 bigram 的贡献）。
- 否：embedding / 向量库。需要新依赖与模型文件，离线分发和许可证不可控；当前语料是数百节点，bigram 足够。
- 否：jieba 分词 + BM25。多一个第三方包和自定义词典维护成本，短 query 上收益不明显。
- 否：LLM 重排。联网、延迟、结果不可复现，且无法稳定给出秒级出处。
- 否：查询扩展词表。需要长期人工维护，和 `triggers` 字段职责重叠。
- 本模块无第三方选型，未跑 `gate.py oss`。

### 已知问题

- 命中徽章用 `mastery ≥ 80` 叫「复习」，而内化 / 分层阈值是 68，两个口径不一致。
- 动作自身的来源缺失时，会回落到节点级来源，秒数不一定精确到该动作。
- 中文同义词、错别字只能靠 bigram 重合，召回有限；`CONCEPTS` 目前只覆盖拍照 / 调色 / 夜景等领域。

## 验收

- [ ] `test_layer_thresholds`：`layer_of(0/49) == "surface"`、`50/67 == "mid"`、`68 == "deep"`。
- [ ] `test_index_matches_by_core_across_domains`：query「系统故障了怎么通知客户」的前 3 命中包含内核 / 可迁移节点。
- [ ] `test_index_ignores_inbox_branch`：`b_inbox` 节点不出现在 `Index.nodes`。
- [ ] `test_recall_returns_steps_with_source`：`POST /api/recall` 返回非空 `steps`，首步含 `move` / `nodeTitle` / `source`，且 `source.url` 存在。
- [ ] `test_recall_cross_domain_via_core`：跨领域 query 的步骤标题里出现「通知 / 上报 / 复述」之一。
- [ ] `steps` 数量 ≤ 8，且前置节点排在其依赖项之前（用一条含 `prereq` 的查询人工核对）。
- [ ] 每个 step 的 `source.t` 是整数，`source.at` 在有 URL 时带 `t=` 或 `&t=`。
- [ ] query 为空或无候选时返回 `empty: true`、`steps: []`、`stats: {}`。

## 依赖

无新增依赖（纯标准库）。

- 检索与状态计算：`math`、`re`、`time`、`hashlib`、`collections`。
- 状态持久化：`app/store.py` 使用标准库 `sqlite3`（`kv` 表存整棵状态树）；SQLite 不可用时回落到 `data/state.json`。
- 无网络依赖、无模型文件；`deps.allow.json` 不变。

## 变更记录

- 2026-11-30 补写历史功能 spec（原实现无 spec）
