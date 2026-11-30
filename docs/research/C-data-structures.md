# AI 记忆的数据结构与算法

## 一、结论先行

在 1 万条 claim、纯 SQLite、不引入向量库/图数据库的前提下，最该用的是这一套：**以现有 `knowledge` 表为 claim 主表（不再塞在 node JSON 里）+ FTS5 BM25 做第一层召回，现有字符 bigram 本体/枝级门控只做第二层重排；冲突用「槽位规则（属性/数值/极性/型号）→ 灰区 LLM 两票」的级联，绝不自动删旧 claim；去重把自动合并阈值从现在的 0.62 抬到 0.82，并加一道「同槽位同取值」硬闸；时效用 `valid_from/valid_to + last_verified_at + freshness/ttl_days` 的双时间字段；复习仍以 node 为调度单位，等有 300–500 条复习日志后再换 FSRS；晋升看「跨天使用 + 主动确认 + 独立来源」，不看点击次数。** 这套组合的全部新依赖只有 Python 标准库里的 `sqlite3`（FTS5 本机已编译），不需要向量库、图数据库，也不需要 embedding 模型。最该先做的是 claim 主表 + FTS5；最可能被高估收益的是 FSRS——在复习日志不足时，它和固定档位的差距远小于「复习提示质量 + 到期入口」的差距。

---

## 二、逐题结论

### 1. 检索

**推荐做法**

- **主检索用 SQLite FTS5 的 BM25，索引到 claim 级，不是 node 级。** 现在 `engine.Index` 索引的是 node（`app/engine.py:274-340`），claim 只是 node 文本的一部分；一条 claim 所在的 node 打分低，它就永远出不来。1 万条 claim 的正确粒度是：一行 claim 一个 FTS 文档，node 只作为过滤/加权字段。
- **中文先切字符 bigram，再用 FTS5 的 `unicode61`。** 不要直接用 `unicode61` 吃整句中文（它不会分词），也不要用 `trigram` 接 2 字查询（trigram 需要 ≥3 字符，2 字 query 会直接空）。把 `"拍人像要用大光圈"` 写成 `"拍人 人像 像要 要用 用大 大光 光圈"` 再入 FTS，查询侧用同一个函数切。现有的 `engine.bigrams()`（`app/engine.py:98`）和 `run._grams()`（`app/pipeline/run.py:307`）已经是这个思路，抽成一个 `app/retrieval.py:fts_tokens()` 供写入/查询共用，避免两套切法漂移。
- **BM25 只取 top 50，再用现有逻辑重排。** FTS5 的 `bm25()` 返回负值、越小越相关，`k1=1.2 / b=0.75` 是硬编码的；用 `ORDER BY rank` 比 `ORDER BY bm25(fts)` 更快，尤其带 `LIMIT` 时（SQLite FTS5 文档 5.2 节）。取回 top 50 后，join 回 `knowledge.node_id` 和 node 元数据，把现有的 `concept_adjust()`、trigger 命中、枝级门控、`mastery/quality` 先验按原样叠上去；这些是业务判断，不该塞进 SQL。
- **图遍历只做「扩展」，不做「召回」。** 从 BM25 top 10 出发，沿 `relations` 走 1 跳，只取 `prereq / complement / conflict` 三类边，用来补前置和展示冲突；不要让图遍历直接决定排序。1 万 claim 的图很小，SQLite 递归 CTE 足够。
- **向量暂缓，但不是因为「1 万条跑不动」。** 用 numpy 暴力扫 10k×1024 维 float32 只要约 4 ms、矩阵约 41 MB；真正缺的是中文 embedding 模型（体积、离线分发、许可证、冷启动），不是向量数据库。等 50–100 条场景 query 的评测显示 BM25 召回明显不够，再考虑 embedding；即便上，也用「SQLite BLOB + numpy 暴力扫」，不要上向量库。BEIR 的结论也支持这个顺序：BM25 是稳健基线，重排/晚交互平均最好但计算代价高，dense 在跨域上常掉点（[BEIR](https://arxiv.org/abs/2104.08663)）。

**代价**

本机合成 10k claim 实测（Python 3.12.14 / SQLite 3.53.1，仅用于方案比较，不是生产 SLA；FTS5 的 0.39 ms 是内存库 30 次查询平均，落盘/真实 query 会略慢，但量级不变）：

| 方案 | 建索引 | 单 query | 存储 | 依赖 |
|---|---:|---:|---:|---|
| 现在的 `engine.Index`（2,500 node / 10k claim） | 190 ms | 145 ms | 随 JSON 膨胀 | 纯标准库 |
| 现在的 `engine.Index`（10k node / 10k claim） | 234 ms | 188 ms | 随 JSON 膨胀 | 纯标准库 |
| FTS5 BM25（10k claim，bigram 预切） | 386 ms（一次性灌入） | **0.39 ms** | **3.6 MB** | 标准库 `sqlite3` |
| 向量暴力扫（10k×1024） | 不建索引 | 4 ms | 41 MB | 需要 embedding 模型 |
| 混合（BM25 + 向量） | 需 embedding，未测 | 4 ms+ | 41 MB+ | 需要 embedding 模型 |
| 递归 CTE 2 跳（10k 节点/30k 边） | — | 0.05 ms | 随边数 | 标准库 `sqlite3` |

FTS5 把单次查询从「百毫秒级」压到「亚毫秒级」，大约 300–500 倍；代价是 1.5–2.5 人日的 schema/迁移/测试，而不是新依赖。注意：现在 `engine.recall()` 每次请求都 `Index(state)` 重建，所以上表的 190 ms 建索引也是每次查询的真实成本；即使只加缓存，145 ms 的全量打分仍在。另外，当前真实库只有 **41 个 node / 164 条 move / 95 条 knowledge**；1 万 claim 约是现在的 60 倍，不能靠现状的 JSON 结构外推。

**落地改动点**

- `app/store.py:38` 扩展 `knowledge`（claim 主表）：补 `cid/status/valid_from/valid_to/last_verified_at/freshness/ttl_days/superseded_by/superseded_at` 等列，新增 `claim_sources`（把 `sources` JSON 拆成行）和 `claim_fts`；**不要再建第三张 `claims` 表**，否则 `state.moves`、`knowledge`、`claims` 会变成三套真相。
- `claim_fts` 用独立 FTS5 表（`statement, keywords, title, branch, claim_id UNINDEXED`），不接 external content；1 万条多存一份约 3.6 MB，换掉 external content 的删除/更新坑是值得的。`claim_fts.rowid` 与 `knowledge.rowid` 对齐，查询 join 回 `knowledge.id`。
- `app/pipeline/run.py:507` 的 `graft()`：不再把 claim 只写进 `node["moves"]`，而是 `store.add_knowledge()` + `claim_sources` + `claim_fts` 同步；`moves` 退化为兼容视图或缓存，不再作为真相。
- `app/engine.py:274` 的 `Index`：保留为 FTS5 不可用时的 fallback；`app/engine.py:392` 的 `recall()` 改成「FTS top 50 → 现有重排 → 现有 steps 组装」。
- `app/store.py:186` 的 `add_knowledge()` 与 `app/store.py:199` 的 `knowledge_of()` 是现成的写入/读取口，先复用它们做双写，再切读 `knowledge` + `claim_sources`。
- 新增 `tests/test_retrieval.py`：FTS5 可用性自检、写入/查询分词一致、`h265` 这类含数字 token 不丢、FTS 不可用回退 `Index`。

最小 schema（以现有 `knowledge` 为 claim 主表，不另起炉灶）：

```sql
-- knowledge 补列（老库用 PRAGMA table_info 判断后再 ALTER）
ALTER TABLE knowledge ADD COLUMN cid TEXT;                 -- 跨视频稳定 id，唯一索引
ALTER TABLE knowledge ADD COLUMN status TEXT DEFAULT 'ok'; -- ok|conflict|needs_review|superseded
ALTER TABLE knowledge ADD COLUMN valid_from TEXT;
ALTER TABLE knowledge ADD COLUMN valid_to TEXT;
ALTER TABLE knowledge ADD COLUMN recorded_at TEXT;
ALTER TABLE knowledge ADD COLUMN last_verified_at TEXT;
ALTER TABLE knowledge ADD COLUMN freshness TEXT DEFAULT 'evergreen'; -- evergreen|volatile|dated
ALTER TABLE knowledge ADD COLUMN ttl_days INTEGER;
ALTER TABLE knowledge ADD COLUMN superseded_by TEXT;
ALTER TABLE knowledge ADD COLUMN superseded_at TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS idx_k_cid ON knowledge(cid);

CREATE TABLE IF NOT EXISTS claim_sources(
  id INTEGER PRIMARY KEY, claim_id TEXT, up TEXT, url TEXT, t REAL, q REAL,
  UNIQUE(claim_id, url, t)
);

-- 独立 FTS5 表；写入时显式带 knowledge.rowid，保证 join 不回错行
CREATE VIRTUAL TABLE IF NOT EXISTS claim_fts USING fts5(
  statement, keywords, title, branch, claim_id UNINDEXED
);
```

`claim_events` / `claim_reviews` 的字段见第 5、6 节；它们都以 `knowledge.id` 为外键，不复制 claim 文本。

### 2. 去重

**推荐做法**

- **先做三层便宜闸门，再考虑模型：**
  1. **精确层**：`cid = md5(statement)` 已存在（`run.py:446`）；同 `cid` 直接 attach，O(1)。
  2. **来源层**：同一 URL + 同一秒数，直接判定同一条；同一条视频内部先去重，跨视频才做相似度。
  3. **槽位层**：抽 `(属性, 取值, 极性, 单位)`。例如 `(光圈, f/2.8, +, f)`、`(码率, 1.5, +, 倍)`、`(编码, H.265, +, codec)`、`(时长, 50, +, 分钟)`。同属性且取值互斥 → 冲突；同属性同取值 → same；属性相同但值未解析 → 灰区。**数字必须绑定到最近属性词**，不能像现在 `_numbers()`（`run.py:332`）那样只做集合交集——这就是「每50分钟起身2分钟」vs「每90分钟起身2分钟」会漏判的原因：两条都含 `2分钟`，集合交集非空，规则以为不互斥。
  4. **词面层**：字符 bigram Jaccard（现有 `_similar`，`run.py:315`）。
- **阈值改成三段，而不是现在的单一 `same >= 0.62`（`run.py:367`）：**

| 字符 bigram Jaccard | 动作 | 说明 |
|---|---|---|
| ≥ 0.82，且槽位兼容、无极性/型号冲突 | 自动 same，只挂来源 | 近乎逐字重复；仍要过槽位硬闸 |
| 0.55 ≤ sim < 0.82，或槽位解析失败 | LLM 两票 / 人工抽查 | 换述、反义、型号差异都在这一段 |
| < 0.55 | complement / unrelated | 不花模型钱；同义换述会漏，靠槽位和关键词补 |

  现在的 0.62 太低：实测 `"导出用h265"` vs `"导出用h264"` 的 Jaccard 是 **0.71**，`relation()` 直接判 `same`（`run.py:367`），两条互斥的编码建议会被合并成一条。0.82 不是万能值，但能把这类「只差一个型号/数字」的 pair 推进灰区，交给槽位或模型，而不是自动合并。
- **如果将来上 embedding，语义去重的常见阈值是 cosine ≥0.95 自动合并、0.85–0.95 灰区；但阈值强依赖模型，不能照搬。** SemDeDup 把「语义重复」定义为 cosine ≥ 1-ε，并明确阈值要按向量空间/数据分布选（[SemDeDup](https://arxiv.org/abs/2303.09540)）；把 0.9 当通用定律，误合并率会随模型漂移。正确做法是在我们的 100 对中文 claim 上画 precision-recall 曲线，按「误合并 1 条 ≈ 丢 1 条来源」定阈值，而不是抄一个数。当前没有 embedding，先用上面的字符 Jaccard + 槽位。
- **误合并的代价不是磁盘，是「少数派消失」。** 1 万条里 1% 误合并 = 100 条 claim 被吸收；它们原本带着自己的时间戳和来源，合并后 `support` 变成 2，看起来「更可信」，但两条可能互相矛盾。更糟的是冲突检测从此看不到被吸收的那条，`health()` 的压缩率（`engine.py:1084`）还会上升——指标奖励了错误。恢复只能重新摄入或翻字幕。**所以自动合并必须可逆**：被合并的原文进 `merged_from`，保留 `merge_method`，提供 split。
- **比「相似度 + 模型」更便宜的做法，就是上面的槽位精确键。** 对参数类 claim（光圈、焦段、ISO、时长、码率、编码、分辨率），槽位键是确定性的，成本接近 0，准确率高于任何相似度阈值；只有「建议/观点类」claim 才需要模型。另一个便宜办法是 SimHash/MinHash 做候选分桶，但 1 万条规模下，按同枝 + 稀有 bigram 倒排取候选已经够，没必要上 LSH。

**代价**

- 槽位抽取 + 阈值调整 + 100 对标注：约 1.5–2 人日；不新增依赖。
- 误合并风险：阈值抬高后，重复会变多，压缩率会下降；这是用「少量重复」换「不丢 claim」，方向是对的，但要在 UI 上让用户能合并，而不是默默合并。
- LLM 只处理灰区：按 10k claim、20% 进灰区、每对两票估算，约 4,000 次 pair 判断；按 8 对/调用约 500 次调用，成本约 **$0.36**（按 2026-11 `deepseek-flash` 峰价，见下节），可接受。

**落地改动点**

- `app/pipeline/run.py:315` `_similar`、`:343` `relation`、`:477` `_relations`、`:507` `graft`：加 `_slot()` / `_slot_conflict()`，把 `same` 的自动合并改成「≥0.82 + 槽位兼容」；`_attach` 增加 `merged_from`。
- `app/pipeline/run.py:561/574/579` 的 `moves < 12` 上限：1 万 claim 下，一个热门 topic 很容易超过 12 条，现在会静默丢弃新 claim；claim 表化后这个上限必须去掉，改成按 `created_at` 分页。
- `app/pipeline/llm.py:189` `judge_pairs`：增加 `confidence` 或「两票一致」；只有两票都 `same` 才自动合并，否则 `needs_review`。
- 新增 `tests/test_claim_merge.py`：`h265/h264` 不得判 same；`50/90 分钟` 必须判 conflict；`暖/冷`、`大/小光圈` 必须进灰区；同 `cid` 只 attach；`merged_from` 可还原。

### 3. 冲突

**推荐做法**

- **规则法负责「高精度、低召回」的明显冲突，模型只负责灰区。** 现有 `relation()`（`run.py:343`）的极性分支（`_POS/_NEG`，`:298-299`）和数值分支（`_APERTURE/_DIM`，`:300-301`）在它们认识的模式上是可靠的；不要用模型替代它们，而要用它们把「明显 same / 明显 conflict」先分走。
- **串行顺序：**
  1. 精确 `cid` / 同来源 → same。
  2. 槽位：同属性、值互斥 → conflict；同属性同值 → same；极性相反 → conflict。
  3. 槽位解析失败或值不可比 → 词面 Jaccard 0.55–0.82 → LLM 两票（`judge_pairs`）。
  4. LLM 两票一致 `conflict` → 写 `status="conflict"` + `conflictWith`；不一致 → `needs_review`，不阻塞入库。
  5. 用户裁决写 `evidence`；**任何情况下都不删旧 claim**。
- **「准确率与成本」要分开看：**
  - 规则法：本机在 12 组手写对（7 冲突 / 5 非冲突）上跑 `run.relation`，得到 **TP=3, FN=4, FP=0, TN=5 → precision 1.00, recall 0.43**。漏的 4 条分别是：多数字同单位（50/90 分钟）、反义形容词（暖/冷）、顺序颠倒（先构图/先快门）、型号（H.265/H.264，且被误判 `same`）。这不是随机样本，但足以说明：规则能守住精度，守不住召回。
  - 模型裁判：公开证据里最接近的是 [Countercheck](https://github.com/nicia-ai/countercheck/blob/main/EVALUATION.md) 的 880 对、5 领域评测（claim vs evidence，不是中文 claim vs claim）：**没有模型同时达到 95% precision / 90% recall / 85% negative coverage；按模型调阈值后最好的约 96.7% precision / 69.8% recall，多数模型 recall 不到 55%**。所以对 DeepSeek 级通用裁判的合理预期是 **precision 0.9–0.97、recall 0.5–0.7**，不要期待 0.9 召回；这是「宁可漏，不可误报」的取舍，和我们的产品语义一致（冲突是「两种说法，你来定」，不是自动判错）。
  - 成本：按 `judge_pairs` 8 对/调用、输入约 1,200 token、输出约 300 token 估算，单次约 $0.00072；1 万对约 **$0.9**（峰价），灰区只走 20% 且两票约 **$0.36**。如果全量两两比对，10k²/2 = 5,000 万对 ≈ 625 万次调用、约 **$4,500**，且延迟不可接受——这是「模型裁判」真正的成本陷阱，不是单价。
  - 价格口径：2026-11 DeepSeek `deepseek-flash` 峰价输入 $0.30/M、输出 $1.20/M，非峰半价（[DeepSeek 定价](https://api-docs.deepseek.com/quick_start/pricing)）。注意 `app/pipeline/llm.py:18` 默认模型是 `deepseek-chat`，这个旧名是否仍映射到当前模型需要核对；否则成本/可用性都会变。
- **两者怎么串：规则先判、模型只判灰区、用户终裁。** 规则给「确定性」，模型给「语义覆盖」，用户给「领域判断」；三层的输出都落成同一条 `relation` 记录（`method: rule|llm|user`，`confidence`），而不是三套真相。

**代价**

- 槽位 + 级联 + 两票：约 1.5 人日（与去重共用候选/裁判管线，不重复计）。
- 需要 100 对中文 claim 标注做验收；没有这个集，任何「准确率」都是借来的。
- 风险：模型两票会把灰区延迟翻倍；用缓存（pair hash）和批量调用抵消。规则槽位误判会制造假冲突；所有 `conflict` 先进 `needs_review`，不直接展示为「已确认冲突」。

**落地改动点**

- `app/pipeline/run.py:343` `relation()`：保留为规则层；新增 `_slot_conflict()` 在 `_polarity` 前调用；`relation()` 不再单独决定 `same`，只返回候选。
- `app/pipeline/run.py:477` `_relations()`：先跑槽位，余下才 `llm.judge_pairs`；`graft()` 的 `final = v.get("relation") or relation(...)` 改成「两票一致才采信，否则 `needs_review`」。
- `app/pipeline/llm.py:189` `judge_pairs()`：prompt 增加 `confidence`，或同一批跑两次取一致；`find_conflicts()`（`:152`）保留全片扫描，但只写 `needs_review`，不直接写 `conflict`。
- 新增 `tests/test_claim_conflict.py`：极性、光圈数值、50/90 分钟、H.265/H.264、暖/冷、顺序颠倒；断言「冲突两条都留」「不自动删」「两票不一致进 needs_review」。

### 4. 时效

**推荐做法**

- **双时间（bitemporal）字段，而不是一个 `updated_at`：**
  - `valid_from / valid_to`：这条知识在**现实世界**什么时候成立/失效；
  - `recorded_at / superseded_at`：系统**什么时候知道**它、什么时候被替代。
  这正是 Zep/Graphiti 的做法：`valid_at/invalid_at` 和 `created_at/expired_at` 分开（[Zep 论文](https://arxiv.org/abs/2501.13956)）。只有一套时间，无法回答「2023 年时我们信什么」和「现在我们知道它过时了吗」这两个不同问题。
- **「2023 年成立、现在可能不成立」不要用 `valid_to=2023` 硬切。** 如果不知道失效日，就存：
  - `valid_from='2023-01-01'`、`valid_to=NULL`
  - `last_verified_at='2023-xx-xx'`、`freshness='volatile'`、`ttl_days=365`
  - `status='ok'`，检索时计算 `stale = now - last_verified_at > ttl_days`，返回 `stale: true` 并降权，UI 标「2023 年的说法，可能已过时」。
  知道明确失效日才写 `valid_to`；不要把「可能过时」误写成「已失效」。
- **新 claim 与旧 claim 冲突时，默认「并存 + 待确认」，只在两种情况下自动 supersede：**
  1. 新 claim 是明确的更正/更新（「现在/已改为/新版/不再」等 cue），且来源质量分高于旧 claim；
  2. 用户点「这条已过时」。
  其余情况写 `relation='conflict'`、`status='needs_review'`，两条都保留；旧 claim 的 `valid_to` 不自动改。
- **按知识类型设 TTL，而不是一个全局 365 天：** 软件/器材/平台规则 `volatile` 365 天；具体技法 `volatile` 730 天；原理/审美 `evergreen` 不自动过期；有时效的新闻/价格 `dated` 必须带 `valid_to`。TTL 存在 claim 上，允许按 domain 覆盖。
- **查询默认 `asof = today`，提供 `asof` 参数做历史回看。** SQL 形态：
  ```sql
  SELECT * FROM knowledge
  WHERE (valid_from IS NULL OR valid_from <= :asof)
    AND (valid_to   IS NULL OR valid_to   >  :asof)
    AND COALESCE(status, 'ok') <> 'superseded';
  ```
  历史回看是「只读视图」，不改变当前库；不要把旧 claim 删掉。如果要回答「我们在 2023 年时相信什么」，再加一条 `recorded_at <= :known_asof`——世界时间（valid_*）和系统时间（recorded_at）是两个 as-of，不要混。

**代价**

- schema + 迁移 + `asof` 查询 + UI 标记：约 1.5 人日（schema 0.5、查询/UI 0.5、迁移/测试 0.5）。
- 风险：`valid_from` 的历史 claim 大多没有，迁移时只能填 `recorded_at` 或 `created_at`，并标 `inferred=true`；`asof` 是接口语义变更，按 AGENTS 第三条/第五条要先写 spec（例如 `docs/specs/claim-temporal.md`）再改 `server.py`。

**落地改动点**

- `app/store.py:38` 的 `knowledge` 表：加 `valid_from/valid_to/recorded_at/last_verified_at/freshness/ttl_days/superseded_by/superseded_at/status` 列；`app/store.py:46` 的 `relations` 加 `confidence/method/status`。
- `app/engine.py:392` `recall()`：默认过滤 `valid_to`，把 `stale` 作为返回字段和降权因子；`app/engine.py:1076` `health()` 增加「过期/待确认」计数。
- `app/pipeline/run.py:507` `graft()`：新 claim 写 `valid_from = 来源发布时间`（近似；拿不到就 `recorded_at`）；冲突时只写 relation，不自动改旧 `valid_to`。
- `app/server.py:223` `/api/recall`：加可选 `asof`；`app/web/app.js` 加「按 2023 年看」开关。接口变更先补 spec。
- 新增 `tests/test_temporal.py`：as-of 2023 能查到旧 claim、当前查不到已 supersede 的旧 claim、`stale` 只降权不隐藏、`valid_to=NULL` 不被误判过期。

### 5. 遗忘曲线

**推荐做法**

- **现在别换算法，先换「记录粒度」。** 现有 `REVIEW_SCHEDULE`（`app/engine.py:891`）是固定档位：practical `[1,3,7,15,30]`、curiosity `[7,30,90]`，反馈只有「记得/忘了」二值（`review()`，`:948`）。这套东西简单、可测，但信息量不足以支撑任何自适应算法。先做三件事：
  1. 每次复习写一条 `claim_reviews`：`reviewed_at, grade, elapsed_days, scheduled_days, stability, difficulty`；
  2. UI 从二值改成三档 `again / hard / good`（映射 FSRS 的 1/2/3；不提供 Easy，避免用户为了省事全点 Easy；三档足够，用户负担小）；
  3. 到期清单加每日上限（建议 20 条），否则 1 万 claim 会把人淹没。
- **有 300–500 条复习日志后，再上 FSRS，调度单位是 node（知识单元组），不是单条 claim。** 理由：
  - 1 万条 claim 如果每条一张卡，按平均间隔 30 天粗算就是 **300+ 次/天**；即使平均 100 天也有 100 次/天，个人产品不可能承受。按 node 聚合（现在约 4 条 claim/node，2,500 个 node）是 25–80 次/天，再加每日上限才可用。
  - 复习应该以「场景 → 一组动作」出现，而不是「这句话对不对」；node 级调度才能带场景和前置。
  - 现有 `commitment` 本来就挂在 node 上（`set_commitment()`，`:905`），保持 `/api/commitment`、`/api/review` 的语义不变，改动面最小。
- **FSRS 比 SM-2 适合「知识单元」，但不是因为它更准，而是因为它把「难度」和「稳定性」分开了。** SM-2 只有一个 per-card EF（0–5 评分，[sm-2](https://github.com/open-spaced-repetition/sm-2) 的接口就是 0–5），假设每张卡难度固定、复习间隔按 EF 线性增长；FSRS 用 D/S/R 三个量，成功回忆会提高稳定性、难度高的材料增长更慢，并且有 `desired_retention`（默认 0.9）。对「这条 claim 很难但我已经稳了」和「这条很简单但很容易忘」这两种情况，SM-2 表达不了，FSRS 可以。
- **但 FSRS 的收益在冷启动阶段很小。** FSRS 官方 benchmark 里，默认参数（FSRS-7）log loss 0.3620，按用户优化后（FSRS-6）0.3460（10k 用户、3.5 亿次复习；[srs-benchmark](https://github.com/open-spaced-repetition/fsrs-benchmark)）；两者相差约 0.016，且还是不同版本，足以说明「没有足够个人日志时，优化参数的收益有限」。Anki 官方只说「同留存下复习次数更少」，没有给具体百分比；不要拿二手数字当硬指标（[Anki FAQ](https://docs.ankiweb.net/faqs/what-spaced-repetition-algorithm)）。
- **不要用 SM-2 作为目标方案。** 0–5 评分对用户太重；EF 会把「难」和「易忘」混成一个因子；而且我们已经有 node 级 `mastery` 语义，再引入一套 EF 会制造第二套真相。

**代价**

- 先做日志 + 三档 + 每日上限：约 1 人日（schema 0.5 + engine/UI 0.5）。
- 之后 FSRS：约 1.5 人日（移植 FSRS-6 的 21 参数公式或引入 `py-fsrs`，MIT；FSRS-7 是 34 参数，先别追新；接入 node 调度 + 测试）。FSRS 公式是公开的，标准库能实现（约 80–120 行），所以 `py-fsrs` 不是必须；引入它只是为了少写公式/少踩数值坑，需先按 AGENTS 跑 `gate.py oss`。
- 风险：FSRS 默认参数不是为「知识单元」调的；先用默认值跑 8 周，和固定档位做 A/B（同留存率下比较复习次数/到期完成率），不要一上来做参数优化。另一个风险是「复习变成刷卡片」；必须保留场景提示，否则算法越准，学习越浅。

**落地改动点**

- `app/store.py:38`：新增 `claim_reviews(id, claim_id, node_id, reviewed_at, grade, elapsed_days, scheduled_days, stability, difficulty, retrievability)`；`node` 上存 FSRS 状态（`stability/difficulty/due/reps/lapses`）。
- `app/engine.py:891` `REVIEW_SCHEDULE`、`:905` `set_commitment`、`:948` `review`、`:998` `due_reminders`：保留接口，内部换成「读 node 的 FSRS 状态 → 算下次 due」；`mastery` 继续作为展示/检索先验，不再作为唯一调度状态。
- `app/server.py:242` `/api/commitment`、`:251` `/api/review`：请求体加 `grade`（again/hard/good），响应保持 `{ok,node,msg}` 兼容；按 AGENTS 先写 spec。
- `tests/test_engine.py:95-123` 现有复习测试要保留；新增 `tests/test_review_fsrs.py`：三档单调、again 后 due 不晚于 hard、每日上限、node 级调度不被 claim 数放大。

### 6. 晋升

**推荐做法**

- **晋升信号按「是否真的用过」排序，不按「被检索到」排序：**

| 信号 | 数据来源 | 权重 | 说明 |
|---|---|---:|---|
| 跨天使用（≥2 个不同日期） | `claim_events(type='use', at, session_id)` | 0.35 | 最强；同一 session 点 20 次只算 1 天 |
| 主动确认（agree=yes/partial） | `set_commitment()` 的 `commitment.agree` | 0.25 | 强，但自报可被高估；要求 30 天内有使用 |
| 独立来源数（≥2 个不同 UP） | `claim_sources.up` 去重 | 0.20 | 交叉验证；同 UP 两遍不算 |
| 跨枝召回命中 | recall query 的 branch ≠ claim branch 且用户点了「用过」 | 0.10 | 迁移能力的证据 |
| 近期性 | `last_used` 30 天内 | 0.10 | 只做小幅加权 |
| 未解决冲突 | `relations(type='conflict', status='open')` | −0.30 | 冲突未裁决不晋升 |
| 过时 | `stale=true` | −0.20 | 先验证再晋升 |

- **不要用 `usedCount` 直接晋升。** 现在 `mark_use()`（`app/engine.py:834`）每调用一次 `usedCount += 1`、`lastUsed = today()`；一次演示里点 20 次就能把一条 claim 推到 mid/deep。改成从 `claim_events` 算「不同日期数 + 不同 query 数」，原始点击只作为弱信号。
- **「召回命中」要定义成「召回后用户确认用过」，不是「被召回」。** 被检索到不等于学会；否则热门 claim 会自我强化，冷门但重要的 claim 永远上不去。把 `POST /api/use` 的调用点和 recall 返回的 `query` 一起写事件，才能算「召回命中」。
- **晋升公式（先用可解释的线性式，别上模型）：**
  ```
  score = 0.35*min(1, use_days/3)
        + 0.25*confirmed
        + 0.20*min(1, independent_sources/3)
        + 0.10*min(1, cross_branch_hits/2)
        + 0.10*recency_30d
        - 0.30*open_conflict
        - 0.20*stale
  ```
  `surface → mid`：score ≥ 0.55 且 use_days ≥ 2；`mid → deep`：score ≥ 0.75 且 use_days ≥ 3 且 30 天无未解决冲突。降层用滞回：promote 0.55 / demote 0.40，避免在阈值附近抖动。
- **晋升是「可撤销」的。** 每次晋升写 `claim_events(type='promote', reason, score)`；用户说「这条其实没用」时降层并记录，不删 claim。

**代价**

- 事件表 + 打分 + 夜间任务 + UI：约 1.5 人日（事件表 0.5、打分/夜间任务 0.5、UI/测试 0.5）。
- 风险：公式权重是拍的，先用 100 条人工标注校准；`agree=yes` 自报偏差大，必须用「30 天内使用」约束；跨枝命中要排除同义枝，否则会虚高。
- 收益：把「收藏/点击」与「真会用」分开，减少 deep 层被噪声占据；这是检索质量和复习负载的上游。

**落地改动点**

- `app/store.py:38`：`claim_events(id, claim_id, type, at, query, session_id, meta)`；`knowledge` 加 `layer/promotion_score/promoted_at/demoted_at`。
- `app/engine.py:834` `mark_use()`：写事件而不是只加 `usedCount`；`app/engine.py:866` `decay()` 扩展成 `promote_and_decay()`，夜间跑；`layer_of()`（`:264`）保持阈值不变。
- `app/engine.py:905` `set_commitment()`：把 `agree` 写进事件，作为主动确认信号；`app/engine.py:392` `recall()` 返回 `query_id`，供 `/api/use` 关联。
- `app/server.py:226` `/api/use`：请求体加 `queryId/sessionId`；`app/server.py:168` `/api/reminders` 可按 layer 过滤。
- 新增 `tests/test_promotion.py`：同一天点 20 次不晋升；跨 2 天使用才晋升；冲突未解决不晋升；stale 不晋升；降层滞回。

---

## 三、不推荐的做法及原因

1. **向量库（Chroma/LanceDB/FAISS server 等）。** 1 万条 claim 的向量矩阵 10k×1024 float32 只有 41 MB，numpy 暴力扫 4 ms；引入一个向量库要多一个进程、备份、版本、故障面，收益是 0。真正缺的是 embedding 模型，不是库。
2. **图数据库（Neo4j 等）。** 1 万节点/3 万边的 2 跳递归 CTE 只要 0.05 ms；图数据库解决的是亿级边/复杂图算法，不是我们的规模。`relations` 表 + 递归 CTE 足够。
3. **现在就上 embedding 模型。** `sentence-transformers`/BGE 不在 `deps.allow.json`，模型体积、离线分发、许可证、冷启动都要处理；标准库没有神经网络推理，`numpy` 也不带模型，这是唯一真正需要新依赖的路线。在 50–100 条中文 query 的评测证明 BM25 召回不够之前，这是用工程复杂度换不确定收益。如果将来要上，先跑 `python tools/gate.py oss UKPLab/sentence-transformers --purpose "中文 claim 语义召回"`，再写 spec。
4. **全量两两 LLM 冲突扫描。** 1 万条两两是 5,000 万对，约 625 万次调用、$3,000–5,000，且延迟不可接受；正确做法是「同枝 + 槽位/稀有词候选 + top1/top3」，把模型调用压到千级。
5. **每条 claim 一张 FSRS 卡。** 1 万张卡按平均 30 天间隔就是 300+ 次/天；个人用户不可能完成。调度单位必须是 node/知识单元组，claim 只是组内条目。
6. **把 1 万条 claim 继续塞在 `state.json` 的 `nodes[].moves` 里。** 合成 10k 约 2.5 MB，`json.dumps/loads` 各 22/23 ms；真实带来源会更大，而且每次 `save_state()` 重写整棵树，并发请求会丢更新，`moves` 12 条上限还会静默丢 claim。claim 必须是表，不是大 JSON 里的数组。
7. **自动删除/覆盖旧 claim。** 冲突和过时都是「两种说法」，删掉就失去出处和少数派；正确状态是 `conflict / needs_review / superseded`，保留 + 链接 + 用户裁决。
8. **拿压缩率/`support` 当质量指标。** `health()` 的 `compression = 1 - nodes/sources`（`engine.py:1084`）会奖励过度合并；`support` 只说明「有几个来源说了类似的话」，不说明它们一致。把「重复率」「冲突未裁决数」「过期未验证数」分开看。
9. **FTS5 的 `trigram` 分词器接中文短 query。** trigram 需要 ≥3 字符，2 字 query 会空；用 bigram 预切 + `unicode61` 才是稳的。
10. **SM-2 作为目标方案。** 0–5 评分太重，EF 把难度和易忘混在一起；它适合单词卡，不适合带场景和前置的知识单元。SM-2 只作为「固定档位」的历史对照。

---

## 四、对我们的三条建议

### 建议一（P0，最该先做）：claim 表 + FTS5 BM25，替换 `engine.Index` 的主检索

**做什么（带文件指向）**

- `app/store.py:38` 扩展 `knowledge`（claim 主表），新增 `claim_sources` / `claim_fts`（FTS5）/ `claim_events`；用 `knowledge.rowid`（SQLite 隐式整型）对齐 FTS，`knowledge.id` 保留 `kn_` 主键，`cid` 建唯一索引用于跨视频稳定标识。
- 新增 `app/retrieval.py`：`fts_tokens()`（bigram 预切，写入/查询共用）、`search_claims(query, topk=50)`、`fts_available()` 自检；FTS5 不可用时回退 `engine.Index`。
- `app/pipeline/run.py:507` `graft()` 改为写 `store.add_knowledge()` + `claim_sources` + `claim_fts`；`app/store.py:186` `add_knowledge()` 先双写，`app/store.py:199` `knowledge_of()` 逐步切读 `knowledge` + `claim_sources`。
- `app/engine.py:392` `recall()` 改成「FTS top 50 → 现有 `concept_adjust`/trigger/枝级门控/`mastery`/`quality` 重排 → 现有 steps 组装」；`app/engine.py:274` `Index` 只留 fallback。
- 新增 `tests/test_retrieval.py`：FTS5 可用性、分词一致、10k 灌入/查询 smoke、fallback、`h265` 不丢 token。

**为什么需要**

- 这是唯一一个「不改产品语义、只改索引」的改动，收益立刻可测：10k claim 查询 145–188 ms → 0.39 ms，存储 3.6 MB；不做这一步，后面所有 claim 级去重/冲突/时效都没有承载点。
- 现在检索是 node 级，claim 是 node 的附属；1 万条 claim 下，这条结构会先坏，而不是算法先坏。

**代价（人日）与风险**

- 2.5 人日：schema 0.5、迁移/双写 0.5、FTS + 重排 1.0、测试 0.5。
- 风险：目标 Python 的 SQLite 可能没编译 FTS5（本机 3.53.1 有 `ENABLE_FTS5`；上线前用 `CREATE VIRTUAL TABLE ... USING fts5` 自检，失败回退）；写入/查询分词必须同一函数，否则会出现「入库能查、查询查不到」；迁移期双写要允许回滚。
- 先写 `docs/specs/claim-retrieval.md`（目标/非目标/方案/验收/依赖），按 AGENTS 过 `python tools/gate.py spec claim-retrieval`；不新增依赖，`deps.allow.json` 不变。

### 建议二（P1）：去重/冲突的「槽位硬闸 + 灰区两票」，先止血

**做什么（带文件指向）**

- `app/pipeline/run.py:315` `_similar`、`:343` `relation`、`:477` `_relations`、`:507` `graft`：加 `_slot()` / `_slot_conflict()`；`same` 自动合并改为「Jaccard ≥0.82 + 同槽位同值 + 无极性/型号冲突」；`0.55–0.82` 进 LLM 两票；`_attach` 写 `merged_from`。
- `app/pipeline/run.py:561/574/579` 去掉 `moves < 12` 的静默丢弃；claim 表化后按 `created_at` 分页。
- `app/pipeline/llm.py:189` `judge_pairs` 加两票/`confidence`；`find_conflicts`（`:152`）只写 `needs_review`，不直接写 `conflict`。
- 新增 `tests/test_claim_merge.py`、`tests/test_claim_conflict.py`：H.265/H.264 不得 same；50/90 分钟必须 conflict；暖/冷、大/小光圈进灰区；两票不一致进 needs_review；冲突两条都留。

**为什么需要**

- 现在 0.62 的 `same` 阈值会合并互斥型号（实测 0.71 的 H.265/H.264 被判 same）；规则冲突召回只有 0.43（12 组手写对），且「50/90 分钟」这种多数字场景会漏。1 万条下，1% 误合并就是 100 条 claim 消失，且冲突检测从此看不到它们。
- 这是数据正确性问题，越晚修，历史库越脏；先加槽位硬闸，成本低、可解释、可回滚。

**代价（人日）与风险**

- 2 人日：槽位 1.0、阈值/两票 0.5、100 对标注与测试 0.5。
- 风险：阈值抬高后重复变多、压缩率下降；槽位词表误判会制造假冲突；LLM 两票增加延迟和成本（灰区约 **$0.36**/万条）。所有自动判定都要可回滚，冲突先 `needs_review`。
- 先写 `docs/specs/claim-merge-v2.md`；依赖不变，DeepSeek 走现有 `urllib`，不新增包。

### 建议三（P2）：时效字段 + 复习/使用事件，先埋数据，后换算法

**做什么（带文件指向）**

- `app/store.py:38` `knowledge` 加 `valid_from/valid_to/recorded_at/last_verified_at/freshness/ttl_days/superseded_by/superseded_at/status`；`app/store.py:46` `relations` 加 `confidence/method/status`；新增 `claim_reviews`、`claim_events`。
- `app/engine.py:392` `recall` 默认过滤 `valid_to`、返回 `stale` 并降权；`app/engine.py:834` `mark_use` 写 `claim_events`；`app/engine.py:905` `set_commitment` 写 `agree` 事件；`app/engine.py:948` `review` 写 `claim_reviews` + 三档；`app/engine.py:866` `decay` 扩展为 `promote_and_decay`。
- `app/server.py:223` `/api/recall` 加可选 `asof`；`app/server.py:251` `/api/review` 加 `grade`；`app/web/app.js` 加「按年份看 / 已过时」标记。接口语义变更先写 spec。
- 新增 `tests/test_temporal.py`、`tests/test_promotion.py`、`tests/test_review_fsrs.py`（FSRS 可后补）。

**为什么需要**

- 没有 `valid_from/valid_to`，「2023 年成立、现在可能不成立」只能靠 `quality_of` 的新鲜度分（`run.py:395`）暗示，无法查询、无法回看、无法标注过期；没有 `claim_events`，「使用次数/召回命中/主动确认」都只能靠 `usedCount` 一个计数器，无法区分「一天点 20 次」和「跨三周用过三次」。
- 这三类数据是后续 FSRS、晋升、时效 UI 的共同地基；先埋数据，算法可以慢慢换。

**代价（人日）与风险**

- 3.5 人日：时效 1.5、事件/复习/晋升 2.0；FSRS 另外 1.5 人日（等 300–500 条日志后再做）。
- 风险：历史 claim 没有真实 `valid_from`，只能 `recorded_at` 推断并标 `inferred`；`asof` 和 `grade` 是接口语义变更，必须走 spec；晋升公式权重需要 100 条标注校准；FSRS 冷启动收益小，别把它当第一优先级。
- 依赖不变；如果最终选择 `py-fsrs` 而不是自己移植，先跑 `python tools/gate.py oss open-spaced-repetition/py-fsrs --purpose "知识单元间隔重复调度"`，再写进 spec 的「依赖」段。
