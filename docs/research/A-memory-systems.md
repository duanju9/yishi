# AI 记忆系统调研 · 学术与系统

> 调研对象：MemGPT / Letta、Mem0、Zep + Graphiti、A-MEM、Generative Agents、Voyager、HippoRAG（含 2）、LongMem，以及 MemoryBank、MemOS、MIRIX、LangMem。
> 资料口径：论文 arXiv HTML、官方仓库 README、官方文档；抓取日期 2026-11-30。
> 数字凡标「论文自报」均为作者在论文中给出的结果，本轮**未独立复现**；「未确认」= 论文/README/文档里没找到明确说法，或本轮没核实到实现细节。
> 名称歧义：本表的 **LongMem** 指 2023 年论文 *Augmenting Language Models with Long-Term Memory*（arXiv:2306.07174），**不是** 2025 年的评测集 **LongMemEval**（arXiv:2410.10813）；后者单独在 §1.2 说明。

---

## 一、对比表

| 方案 | 分层 | 写入闸门 | 检索方式 | 去重/冲突 | 遗忘/晋升 | 评测 | 工程代价 |
|---|---|---|---|---|---|---|---|
| **MemGPT / Letta** | main context（system + working blocks + FIFO）/ recall（全量消息）/ archival（任意文本）；FIFO 溢出即驱逐+递归摘要，recall/archival 默认永久 | 无独立闸门；agent 用 function call 自决写 working/archival，队列自动写 recall | archival 向量检索（cosine，pgvector+HNSW，分页）；recall 消息检索；当前 Letta 用 MemFS 文件 + dreaming | 无内建去重/冲突；agent 自行覆写 working context；archival 可重复写 | 70% 警告、100% flush 驱逐约 50% + 递归摘要；无 TTL；Letta dreaming 后台整合、`/doctor` 查重 | DMR（MSC 500 段）93.4%（Zep 论文复引）；MSC opener SIM；文档 QA | 论文默认 PostgreSQL+pgvector；每轮至少 1 次 LLM，memory 编辑另计；无 embedding 除非 archival insert |
| **Mem0** | 无显式四层；短期=最近 10 条消息+滚动摘要（不持久），长期=自然语言 fact 列表（可选图） | 两道 LLM 闸门：抽取候选 fact → 对 top-10 相似记忆选 ADD/UPDATE/DELETE/NOOP | dense embedding top-k（cosine）；图版可走 entity/relation | 相似 top-10 + LLM 判操作；矛盾→UPDATE/DELETE（物理改/删）；图版冲突边标 invalid | 无时间衰减/无晋升；DELETE 是唯一遗忘，由 LLM 判 | LOCOMO（10 段对话/约 26k token）：F1、BLEU-1、LLM-as-Judge；另报 token 与 p50/p95 延迟 | `pip install mem0ai`；向量库可配（README 未锁单一后端）；图版需 Neo4j；每条 message pair 2 次 LLM + embedding |
| **Zep + Graphiti** | 三层子图：episode（原始消息）/ semantic entity（实体+事实边）/ community（社区摘要）；双时态 `t_valid/t_invalid` + `t'_created/t'_expired` | 无“值不值得记”闸门，所有 episode 入图；每条触发 LLM 实体/边抽取、消解、时间抽取 | cosine（BGE-m3）+ BM25（Lucene）+ BFS；rerank 用 RRF/MMR/cross-encoder/node-distance/episode-mentions | 实体消解（embedding+全文候选→LLM 合并）；边消解限同一 entity pair；矛盾→旧边 `t_invalid`=新边 `t_valid`，不删 | 无 TTL/无淘汰；遗忘=invalidate（保留历史）；community summary 作为抽象层 | DMR 94.8% vs MemGPT 93.4%；LongMemEval_S（约 115k token）+15.2%（gpt-4o-mini）/+18.5%（gpt-4o），延迟约 -90% | graphiti-core + Neo4j 5.26/FalkorDB/Neptune/嵌入式 Relate；默认 OpenAI，可换 OpenAI-compatible；每 episode 多次 LLM + embedding |
| **A-MEM** | 单层 note（Zettelkasten 原子笔记）：content+timestamp+keywords+tags+context+links+embedding；无 working/episodic/semantic/procedural 分层 | 无闸门，每条交互都建 note；LLM 生成 keywords/tags/context → LLM 对 top-k 邻居决定建链 → LLM 更新邻居 context/tags | embedding cosine top-k（all-MiniLM-L6-v2，k=10，ChromaDB） | 无去重/无矛盾判定；evolution 只改邻居 context/tags，不改原文 | 无 TTL/无衰减/无晋升；库提供手动 update/delete API，论文无自动遗忘 | LOCOMO：F1/BLEU-1/ROUGE-2/ROUGE-L/METEOR/SBERT；检索 token 约 1,200–2,500 vs 16,900 | Python + litellm + sentence-transformers + ChromaDB；每条 note 2–3 次 LLM 调用；MIT |
| **Generative Agents** | 单条 memory stream（observation/reflection/plan 三类记录）+ reflection 树；无 working/episodic/semantic 命名分层 | 所有 observation 自动写；LLM 写入时打 importance 1–10（排序信号，非闸门）；累计 importance>150 触发 reflection | recency（0.995/游戏小时）+ importance + relevance（embedding cosine），min-max 后 α=1 相加取 top-k | 无去重/无冲突消解；矛盾记录共存 | 不删除；遗忘=recency 衰减导致排序下降；reflection 是晋升（低层 observation→高层 insight，带 evidence 指针） | 无标准 benchmark；25 agents×2 天，人工访谈 5 类问题 + 可信度（TrueSkill）；消融 | 每 observation 1 次 importance LLM + 1 次 embedding；reflection 额外多次 LLM；论文自述 2 天模拟花费数千美元 |
| **Voyager** | 单层 skill library（procedural）：可执行 JS 代码 + 描述 + embedding；无 working/episodic/semantic | self-verification（LLM critic）判成功才入库；4 轮 code gen 仍失败则换任务、不写 | 描述 embedding top-5（ada-002），query=任务计划+环境反馈；top-5 命中 96.5% | 无去重/无冲突；相似 skill 并存，靠组合而非合并 | 无遗忘、只增；成功即入库，无层级晋升 | Minecraft 科技树/独特物品/移动距离/新世界零样本；skill retrieval top-k 准确率 | GPT-4 + GPT-3.5 + ada-002 + 向量库（具体未确认）；每任务最多 4 轮生成 + 1 次验证 LLM |
| **HippoRAG（含 2）** | 单层开放 KG：短语节点+边；HippoRAG 2 加 passage 节点与 `contains` 边；无时间分层 | 无闸门，所有 passage 做 OpenIE 入图；HippoRAG 2 的 recognition memory 是检索期过滤，不是写入闸门 | query NER→节点链接（cosine）→PPR（damping 0.5）→按 passage 聚合；node specificity=1/len(P_i)；HippoRAG 2 加 query-to-triple、passage seed、LLM triple filter | 仅同义边（阈值 0.8）连接相似短语；不做矛盾检测 | 无 TTL/无衰减/无晋升，图只增 | MuSiQue/2WikiMultiHopQA/HotpotQA：R@2/R@5、EM/F1、AR@k；HippoRAG 2 加 PopQA/NQ/NarrativeQA/LV-Eval | python-igraph 跑 PPR；每 passage 1 次 OpenIE LLM（HippoRAG 2：Llama-3.3-70B 约 1.1s/passage；gpt-4o-mini 批处理 11,656 段 <$2/<24h）；无图数据库 |
| **LongMem** | 模型内部：frozen backbone（memory encoder）+ SideNet（retriever/reader）+ Cache Memory Bank（KV 对，约 65k token）；不是文本记忆库 | 无闸门；每段输入前向即缓存 KV；bank FIFO 移除最旧 sequence | token-to-chunk：attention query 与 mean-pooled key 点积，top-64 KV（16 chunks），faiss exact search | 无（KV 缓存） | FIFO 淘汰最旧；无晋升 | PG-22/ArXiv 困惑度、ChapterBreak 40.5%、5 个 NLU ICL 数据集准确率；非 QA/claim benchmark | 需训练 SideNet（26B tokens）+ GPU + faiss；检索约 15ms/1k token（论文自报）；不可在 SQLite/CPU 跑 |
| **MemoryBank** | 对话原文（带时间戳）+ event summary + user portrait；无 working/procedural 分层 | 每轮对话自动存；summary/portrait 由 LLM 逐步生成；无重要性闸门 | DPR 双塔 dense retrieval + FAISS | 无去重/无矛盾检测；portrait 覆盖式更新（细节未确认） | Ebbinghaus `R=e^{-t/S}`；S 初始 1，被召回 +1 且 t 重置；低保留记忆被“遗忘”（删除/降权机制未确认）；summary/portrait 是晋升 | SiliconFriend：15 用户/194 个人工探测问题；人工评 retrieval accuracy、共情、连贯、相关性；无 LOCOMO | FAISS + DPR encoder + LangChain；写入≈embedding；summary 需 LLM；无图数据库 |
| **MemOS** | plaintext / activation（KV-cache）/ parameter（权重）三种基底；MemCube 为最小单元（payload+metadata）；生命周期 5 态 Generated/Activated/Merged/Archived/Expired | MemReader 解析→MemScheduler 选基底→MemLifecycle 管状态；语义重叠→Merged；有 TTL/priority/权限 | MemScheduler 按语义相似度+访问频次+时间衰减+优先级调度；plaintext 按 task–concept–fact 层级；hybrid retrieval | 冲突检测、去重、版本链、回滚；重叠→合并为新版本 | TTL+频次 GC/归档；plaintext 高频→activation，稳定模板→parameter | LoCoMo、LongMemEval、PreFEval、PersonaMem；LLM judge/F1/precision；论文自报 SOTA | 服务端 Neo4j+Qdrant；另有本地 SQLite 插件（FTS5+vector）；每次写入多次 LLM/调度调用 |
| **MIRIX** | 6 类：Core（persona/human，常驻，>90% 触发 rewrite）/ Episodic / Semantic / Procedural / Resource / Knowledge Vault | Meta Memory Manager（LLM）路由到 6 个 Memory Manager；同类型内避免冗余；Auto-Dream 端点可合并 | Active Retrieval：先生成 topic，再对 6 个组件各取 top-10；embedding/BM25/string 三种匹配 | 同类型内避冗余；Auto-Dream 合并重复、解决 stale/冲突；图版合并重复 anchor | Core 90% rewrite；Auto-Dream 清理/合并；无 TTL/时间衰减（论文未描述） | ScreenshotVQA（较 RAG +35%，存储 -99.9%）；LOCOMO LLM-as-Judge 85.38% | PostgreSQL+pgvector+BM25；可选 Neo4j 超图；每次插入 1 次 meta + 0–6 次 manager 调用（多轮 function call），成本高 |
| **LangMem** | semantic（collections/profiles）/ episodic / procedural（prompt 规则）+ namespaces；无 working | LLM memory manager 决定 extract/update/remove/consolidate；hot path（对话中）或 background（对话后反思） | LangGraph BaseStore 语义检索；profiles 直接注入 | manager 负责 update/remove/consolidate/invalidate；无独立冲突检测器 | 无时间衰减；background 在对话后 consolidate；procedural 由 prompt optimizer 演化 | 无公开 benchmark（文档未给） | LangGraph + BaseStore（后端可配）；每次抽取 1 次 LLM；无图数据库必需 |

### 1.1 逐方案 7 问

#### 1) MemGPT / Letta

来源：[arXiv:2310.08560](https://arxiv.org/abs/2310.08560)、[letta-ai/letta README](https://github.com/letta-ai/letta)、[Letta Memory & dreaming 文档](https://docs.letta.com/configuration/memory)。

1. **记忆分层**：main context = 只读 system instructions + 固定大小可读写 working context + FIFO 消息队列；external context = recall storage（完整消息库）+ archival storage（任意长度文本）。working context 放用户事实/偏好，FIFO 放滚动历史；recall/archival 默认可永久保存（论文原话是 stored indefinitely）。
2. **写入策略**：没有“值不值得记”的独立闸门。新消息由 queue manager 自动写 recall；哪些进 working context / archival 由 LLM 自己通过 function call 决定（self-directed memory editing），论文强调 memory edits and retrieval are entirely self-directed。
3. **检索**：archival 用向量检索，论文实验是 pgvector + HNSW、cosine、top-k，并做分页避免撑爆上下文；recall 通过消息搜索把旧消息重新插回 FIFO 尾部。当前 Letta 改为 MemFS（git-backed 文件系统），检索细节本轮未核实。
4. **去重与冲突**：没有内建去重或矛盾判定。working context 由 agent 覆写，archival 允许重复写入；冲突靠模型自己“改口”。
5. **遗忘与晋升**：上下文到 70% 触发 memory pressure 警告，到 100% flush 约 50% 的 FIFO 并生成递归摘要；recall/archival 不淘汰。没有 TTL、没有自动晋升，agent 可手动把 recall 内容拉回上下文。Letta 现在用 dreaming（后台 subagent）定期整合记忆，`/doctor` 审计错位/重复/占用的 system-prompt token。
6. **评测**：DMR（Deep Memory Retrieval，MSC 的 500 段对话）准确率 93.4%（该数字来自 Zep 论文的复引，非 MemGPT 原文主表）；MSC conversation opener 用 SIM-1/SIM-3/SIM-H 相似度；文档 QA 用 Wikipedia 多文档。
7. **工程代价**：论文实验依赖 PostgreSQL + pgvector；对话每轮至少 1 次 LLM 调用，内存编辑是额外的 function call；写入不需要 embedding，除非主动 insert 到 archival。Letta 自托管支持哪些数据库后端，本轮未逐条核实。

**未确认**：Letta 当前版本的 MemFS 检索实现、默认存储后端、dreaming 的触发频率与成本。

#### 2) Mem0

来源：[arXiv:2504.19413](https://arxiv.org/abs/2504.19413)、[mem0ai/mem0 README](https://github.com/mem0ai/mem0)。

1. **记忆分层**：没有 working/episodic/semantic/procedural 的显式分层。短期是最近 `m=10` 条消息 + 异步刷新的 conversation summary（只作抽取上下文，不持久）；长期是自然语言 fact 列表，`Mem0^g` 额外建 entity/relation 图。fact 默认一直存在，直到被 UPDATE/DELETE。
2. **写入策略**：两道 LLM 闸门。第一道 extraction：把新 message pair 连同 summary 和最近消息交给 LLM，产出候选 fact；第二道 update：对每条候选取 top-`s=10` 相似记忆，LLM 以 tool call 选 ADD/UPDATE/DELETE/NOOP。论文明确说不用单独分类器，直接让 LLM 选操作。
3. **检索**：dense embedding 相似度 top-k；图版可先定位实体/关系再扩展。排序信号是向量相似度，没有时间/重要性加权。
4. **去重与冲突**：靠“top-10 相似 + LLM 选操作”合并重复：语义等价→NOOP，补充→UPDATE，矛盾→DELETE 或 UPDATE。图版的冲突检测把旧关系标为 invalid，而不是物理删除，以保留时间推理能力。
5. **遗忘与晋升**：没有时间衰减、没有分层晋升；DELETE 是唯一的遗忘路径，由 LLM 在写入时判定。`Mem0^g` 的 invalid 关系仍留在图里。
6. **评测**：LOCOMO，10 段长对话、每段约 600 轮/26k token、约 200 题；指标 F1、BLEU-1、LLM-as-Judge（J），并统计 token consumption 与 p50/p95 延迟。论文自报：J 比 OpenAI memory 相对提升 26%；相对 full-context p95 延迟 -91%、token 省 90%+。
7. **工程代价**：`pip install mem0ai`，Apache-2.0；向量库可配（README 没有锁定单一后端），图版依赖 Neo4j；每条 message pair 约 2 次 LLM 调用 + 每条 fact 1 次 embedding + top-10 检索。单条写入的 token 数论文未给。

**未确认**：OSS 默认向量库、单条记忆写入的平均 token/费用。

#### 3) Zep + Graphiti

来源：[arXiv:2501.13956](https://arxiv.org/abs/2501.13956)、[getzep/graphiti README](https://github.com/getzep/graphiti)。

1. **记忆分层**：三层子图——episode（原始 message/text/JSON，非有损）、semantic entity（实体节点 + 事实边）、community（强连通实体簇的摘要）。双时态：`t_valid/t_invalid` 记事实在现实时间里的有效区间，`t'_created/t'_expired` 记系统写入/失效的事务时间。episode 永久保留；边被 invalidate 但历史仍在；community 动态扩展 + 周期性全量刷新。
2. **写入策略**：没有“值不值得记”的闸门，所有 episode 都入图。每条 episode 触发一串 LLM 工作：实体抽取（带最近 `n=4` 条消息上下文 + reflection）、实体摘要、实体消解、边抽取、边消解、时间抽取。
3. **检索**：三种搜索并行——cosine（BGE-m3，1024 维）、Okapi BM25（Neo4j Lucene）、BFS 图遍历；rerank 支持 RRF、MMR、episode-mentions、node-distance、cross-encoder。论文强调三种搜索分别覆盖词面/语义/上下文相似。
4. **去重与冲突**：实体消解：候选 = 向量相似 + 全文检索，交 LLM 判是否同一实体，重复则生成合并后的 name/summary。边消解只在同一 entity pair 之间做，降低组合复杂度。矛盾：LLM 比较新边与语义相关旧边，时间重叠则把旧边 `t_invalid` 设为新边 `t_valid`，**不物理删除**。
5. **遗忘与晋升**：没有 TTL/淘汰；“遗忘”就是 invalidate（保留历史，可做 as-of 查询）。community summary 是唯一的抽象/晋升层，动态把新实体并入邻居多数社区。
6. **评测**：DMR 94.8% vs MemGPT 93.4%；LongMemEval_S（约 115k token/题）上准确率 +15.2%（gpt-4o-mini）/+18.5%（gpt-4o），延迟约 -90%（论文自报）。
7. **工程代价**：`graphiti-core`，图库支持 Neo4j 5.26 / FalkorDB 1.1.2 / Amazon Neptune / 嵌入式 Relate（Python 3.11+，无需 server）；默认 OpenAI 做 LLM+embedding，可换 Anthropic/Gemini/Groq 或 OpenAI-compatible（DeepSeek、Ollama、vLLM）。每 episode 多次 LLM + embedding；单条 token 未公开。

另：Mem0 论文报告 Zep 写入后立即检索常失败、数小时后才准（异步图构建），Zep 侧未给官方回应。

**未确认**：单条 episode 的平均 LLM 调用次数与 token。

#### 4) A-MEM

来源：[arXiv:2502.12110](https://arxiv.org/abs/2502.12110)、[agiresearch/A-mem README](https://github.com/agiresearch/A-mem)。

1. **记忆分层**：没有四层。每条记忆是一张 Zettelkasten 式 note：原文 `c_i`、时间戳 `t_i`、LLM 生成的 keywords `K_i`、tags `G_i`、context `X_i`、链接集合 `L_i`，外加一条稠密向量。note 之间靠链接组成网络，没有 working/episodic/semantic/procedural 的角色划分。
2. **写入策略**：没有闸门，每条交互都建 note。写入时 LLM 做三件事：生成 keywords/tags/context（note construction）；用 embedding 取 top-k 邻居后由 LLM 判断建哪些链接（link generation）；再让 LLM 更新邻居的 context/tags（memory evolution）。论文没有“这条不值得记”的判定。
3. **检索**：query 与所有 note 的 embedding 算 cosine，取 top-k（实验 k=10，all-MiniLM-L6-v2，ChromaDB 存向量）。
4. **去重与冲突**：没有去重、没有矛盾检测。memory evolution 只改邻居的上下文/标签，不改原文、不删 note；重复说法可以并存。
5. **遗忘与晋升**：没有 TTL、没有衰减、没有晋升。实现库暴露 `update`/`delete` 手动 API，但论文没有自动遗忘策略。
6. **评测**：LOCOMO，F1、BLEU-1、ROUGE-2/ROUGE-L、METEOR、SBERT similarity；论文自报 multi-hop 明显优于 LoCoMo/ReadAgent/MemGPT 等基线，检索上下文约 1,200–2,500 token（对比 16,900）。
7. **工程代价**：Python + litellm + sentence-transformers + ChromaDB；每条 note 约 2–3 次 LLM 调用（按 note/link/evolution 三个模块推算）；MIT 许可；无需图数据库。

**未确认**：memory evolution 的 LLM 调用是否对每个邻居都单独一次（论文只给算法，未给精确调用数）。

#### 5) Generative Agents（斯坦福小镇）

来源：[arXiv:2304.03442](https://arxiv.org/abs/2304.03442)、[joonspk-research/generative_agents README](https://github.com/joonspk-research/generative_agents)。

1. **记忆分层**：一条 memory stream，记录三类对象——observation（直接感知的事件）、reflection（高层推断）、plan（计划）；reflection 还能引用别的 reflection，形成树。没有 working/episodic/semantic/procedural 的命名分层，但 observation≈episodic、reflection≈semantic、plan≈procedural 的雏形。
2. **写入策略**：所有 observation 自动写入；importance 由 LLM 在写入时打 1–10 分（“cleaning up the room”=2，“asking your crush out”=8）。importance 只用于检索排序，不是写入闸门。reflection 在最近事件的 importance 累计超过 150 时触发（实测约每天 2–3 次）。
3. **检索**：三个信号——recency（按 last retrieved 的游戏小时数做指数衰减，系数 0.995）、importance（LLM 分）、relevance（记忆描述与 query 的 embedding cosine）；三者 min-max 归一后按 α=1 相加，取能塞进上下文的 top-k。
4. **去重与冲突**：没有去重、没有冲突消解；矛盾记忆共存，靠检索排序决定谁被看到。
5. **遗忘与晋升**：不删除任何记忆；“遗忘”只是 recency 衰减导致排序下降。reflection 是晋升机制：从 100 条最近记录生成 3 个高层问题，检索相关记忆后让 LLM 写出带 evidence 指针的 insight，再写回 memory stream。
6. **评测**：没有标准 benchmark。25 个 agent 跑 2 天，用 5 类访谈问题（self-knowledge/memory/planning/reaction/reflection）让人类评分，用 TrueSkill 算 believability；另做消融（去 reflection、去 planning、去 memory）。论文自述模拟花费数千美元 token。
7. **工程代价**：每条 observation 1 次 importance LLM 调用 + 1 次 embedding；每次 reflection 需要多次 LLM；25 agents×2 天成本高。向量存储的具体实现论文未点名（未确认）。

**未确认**：embedding 模型/向量库的具体选型；importance 与 recency 的权重是否做过敏感性分析。

#### 6) Voyager

来源：[arXiv:2305.16291](https://arxiv.org/abs/2305.16291)、[MineDojo/Voyager README](https://github.com/MineDojo/Voyager)。

1. **记忆分层**：只有一层 skill library，属于 procedural memory：每个 skill = 可执行 JavaScript 代码 + GPT-3.5 生成的描述 + 描述 embedding。没有 working/episodic/semantic 层；automatic curriculum 是任务生成器，不是记忆。
2. **写入策略**：有明确的成功闸门。生成代码→执行→把环境反馈/报错喂回 GPT-4 迭代（最多 4 轮）→self-verification（另一个 GPT-4 agent）判任务是否完成；只有成功才把代码加入 skill library，失败则换任务。这是本调研里少见的“先验证再写”系统。
3. **检索**：用任务计划 + 环境反馈拼成 query，取描述 embedding 的 top-5 skill 注入 prompt（text-embedding-ada-002）。论文报告 top-5 检索准确率 96.5%。
4. **去重与冲突**：没有去重/冲突处理。相似 skill 可以并存，靠“组合简单 skill 成复杂 skill”而不是合并。
5. **遗忘与晋升**：没有遗忘，skill 只增不减；没有层级晋升；成功即入库就是唯一晋升。
6. **评测**：Minecraft 科技树解锁、独特物品数、移动距离、新世界零样本任务；skill retrieval 的 top-1..top-5 准确率；没有 LOCOMO 这类对话记忆 benchmark。
7. **工程代价**：GPT-4-0314 + GPT-3.5-turbo-0301 + text-embedding-ada-002；需要一个向量库（论文只说 vector database，具体未确认）；每个任务最多 4 轮代码生成 + 1 次 self-verification LLM 调用。

**未确认**：skill library 的向量库实现；单条 skill 的写入 token。

#### 7) HippoRAG（v1 与 HippoRAG 2）

来源：[arXiv:2405.14831](https://arxiv.org/abs/2405.14831)、[arXiv:2502.14802](https://arxiv.org/abs/2502.14802)、[OSU-NLP-Group/HippoRAG README](https://github.com/OSU-NLP-Group/HippoRAG)。

1. **记忆分层**：没有时间/认知分层。v1 是一张无 schema 的开放 KG：短语节点 + OpenIE 三元组边 + 同义边；HippoRAG 2 增加 passage 节点（passage 与它包含的短语之间连 `contains` 边），形成“稀疏短语 + 稠密 passage”的双层图。离线索引、在线检索两阶段。
2. **写入策略**：没有闸门，所有 passage 都做 NER + OpenIE 入图。HippoRAG 2 的 recognition memory 用 LLM 过滤 top-5 triples，但发生在**检索期**，不是写入闸门。
3. **检索**：v1：query NER → 用 embedding cosine 找 query 节点 → 在 KG 上跑 Personalized PageRank（damping 0.5）→ 把节点概率按 passage 聚合排序；node specificity=`1/|P_i|` 作为 IDF 替代。HippoRAG 2：query-to-triple 先取 top-k triples，LLM 过滤后取最多 5 个 phrase 节点 + 全部 passage 节点作 seed，再跑 PPR。
4. **去重与冲突**：没有去重/冲突处理。只做同义边（cosine 阈值 0.8）把相似短语连起来；事实矛盾不会失效，只会同时留在图里。
5. **遗忘与晋升**：没有 TTL、没有衰减、没有晋升；图只增。论文的卖点正是“continually integrate new knowledge by simply adding edges”。
6. **评测**：v1 在 MuSiQue、2WikiMultiHopQA、HotpotQA 上报 R@2/R@5、EM/F1、AR@k（all-recall）；HippoRAG 2 加 PopQA、NaturalQuestions、NarrativeQA、LV-Eval，报 passage recall@5 与 F1。本轮未见 LOCOMO/LongMemEval 结果。
7. **工程代价**：v1 需要 `python-igraph` 跑 PPR、一个检索 encoder（Contriever/ColBERTv2）；离线 OpenIE 每 passage 1 次 LLM（GPT-3.5-turbo-1106）。HippoRAG 2 论文自报：Llama-3.3-70B 处理每 passage 约 1.1 秒；gpt-4o-mini batch 处理 11,656 段 < 24 小时、成本 < $2。无需图数据库（内存图）。

**未确认**：HippoRAG 仓库当前默认后端与是否支持增量更新（论文说加边即可，但没给工程实现细节）。

#### 8) LongMem

来源：[arXiv:2306.07174](https://arxiv.org/abs/2306.07174)。

1. **记忆分层**：不是文本记忆库，而是模型内部三层——冻结的 backbone LLM 作 memory encoder、可训练的 SideNet 作 memory retriever/reader、Cache Memory Bank 存 attention 的 key/value 对（默认约 65k token 容量）。没有 working/episodic/semantic/procedural。
2. **写入策略**：没有闸门。每段历史输入过一次 backbone，就把第 18 层的 KV 对缓存进 bank；bank 按 FIFO 移除最旧 sequence，保证序列级因果。
3. **检索**：token-to-chunk：当前 token 的 attention query 与 chunk 内 mean-pooled key 做点积，取 top-K（K=64，chunk size 4 → 16 个 chunk），faiss 做 exact search；检索结果进 SideNet 的 memory-augmented layer 与本地上下文联合 attention。
4. **去重与冲突**：无（KV 缓存没有语义去重/冲突概念）。
5. **遗忘与晋升**：只有 FIFO 淘汰最旧；没有晋升。训练时禁用全局 shuffle，保证同一文档的段按顺序进 bank。
6. **评测**：PG-22 / ArXiv 的 token-level perplexity、ChapterBreak 后缀识别（40.5% accuracy）、5 个 NLU 数据集 + SQuAD 的 in-context learning accuracy；不是 QA/claim 级 benchmark。
7. **工程代价**：需要训练 SideNet（26B tokens、256 batch、1024 长度）、GPU、faiss；论文自报检索约 15ms/1k token（约 backbone 前向的 55%）。无法在 SQLite/CPU 上跑。

**未确认**：完整训练算力（GPU 型号/卡数/时长）论文未在正文给。

#### 9) MemoryBank

来源：[arXiv:2305.10250](https://arxiv.org/abs/2305.10250)。

1. **记忆分层**：三层角色——对话原文（逐轮、带时间戳）、event summary（跨轮事件摘要）、user portrait（用户画像）；没有 working/procedural 的显式分层。
2. **写入策略**：每轮对话自动存；summary/portrait 由 LLM 逐步生成；没有重要性闸门，也没有“不值得记”的丢弃。
3. **检索**：DPR 式双塔 dense retrieval，FAISS 建索引，按向量相似度取记忆；检索时把相关记忆 + 全局 user portrait + 全局 event summary 一起拼进 prompt。
4. **去重与冲突**：没有去重/冲突检测；portrait 是覆盖式更新（具体合并规则未确认）。
5. **遗忘与晋升**：核心是 Ebbinghaus 遗忘曲线 `R=e^{-t/S}`；S 初始化为 1，记忆每次被召回就 `S+=1` 且 `t` 重置，于是“越用越难忘”。保留率低的记忆会被“遗忘”，但论文只给了曲线与“selectively forget”的描述，**具体是删除、降权还是采样，未确认**。event summary / user portrait 是晋升层。
6. **评测**：SiliconFriend，15 个用户、194 个人工探测问题（规模数字来自 LongMemEval 论文对 MemoryBank 的描述）；人工评 memory retrieval accuracy、empathy、contextual coherence、relevancy 等；没有 LOCOMO。
7. **工程代价**：FAISS + DPR encoder + LangChain；写入主要是 embedding 成本，summary/portrait 另需 LLM；无图数据库。

**未确认**：遗忘的具体实现（删除/降权/采样）、S 的更新是否只发生在对话召回时。

#### 10) MemOS

来源：[arXiv:2507.03724](https://arxiv.org/abs/2507.03724)、[MemTensor/MemOS README](https://github.com/MemTensor/MemOS)。

1. **记忆分层**：三种基底——plaintext（可编辑的外部知识）、activation（KV-cache 等推理中间态）、parameter（模型权重/LoRA）；最小单元是 MemCube（payload + metadata：时间戳、来源、语义类型、访问权限、lifespan、priority、版本）。生命周期 5 态：Generated → Activated → Merged → Archived → Expired。这是本调研里生命周期定义较完整的系统。
2. **写入策略**：MemReader 解析输入 → MemScheduler 选合适基底 → MemLifecycle 管状态。没有单一“值不值得记”的 LLM 闸门；语义重叠会触发合并（Merged），TTL/priority/权限决定保留。参数记忆通过 LoRA/adapter 写入，成本最高。
3. **检索**：MemScheduler 按 contextual similarity、access frequency、temporal decay、priority 综合调度；plaintext 按 task–concept–fact 层级组织；论文提到 hybrid semantic retrieval，但没给具体融合公式。
4. **去重与冲突**：支持 conflict detection、deduplication、version chain、rollback；语义重叠的条目合并成新版本并标 Merged；过期/被撤回的条目可归档而不是删除。
5. **遗忘与晋升**：TTL + 访问频次 GC/归档；生命周期状态迁移；plaintext 高频→activation（KV 缓存），稳定模板→parameter（蒸馏/adapter）。这是“晋升”定义最明确的系统。
6. **评测**：LoCoMo、LongMemEval、PreFEval、PersonaMem；指标包括 LLM judge、F1、precision、personalized response rate；论文自报在这些 benchmark 上 SOTA。
7. **工程代价**：服务端部署需 Neo4j + Qdrant（README 的 docker compose）；另有一个本地 SQLite 插件形态（README 称 FTS5+vector、L1/L2/L3 分层）。每次写入涉及 MemReader/MemScheduler/MemLifecycle 多步，单条成本论文未给。

**未确认**：单条 MemCube 写入的 token/延迟；本地 SQLite 插件与论文主系统是否同一套调度逻辑。

#### 11) MIRIX

来源：[arXiv:2507.07957](https://arxiv.org/abs/2507.07957)、[Mirix-AI/MIRIX README](https://github.com/Mirix-AI/MIRIX)。

1. **记忆分层**：6 类显式分层——Core（persona/human，常驻上下文，超过 90% 容量触发受控 rewrite）、Episodic（event_type/summary/details/actor/timestamp）、Semantic（name/summary/details/source）、Procedural（entry_type/description/steps）、Resource（文档/图片/转录）、Knowledge Vault（凭证/地址/API key，高敏内容访问控制）。是本调研里分层最接近 working/episodic/semantic/procedural 四分的系统。
2. **写入策略**：Meta Memory Manager（LLM）先做一次全库粗检索，再判断该路由到哪几个 Memory Manager；6 个 manager 并行更新、同类型内避免冗余；Chat Agent 也能直接调用 manager 改记忆。另有 Auto-Dream 端点（README）做显式清理/合并。
3. **检索**：Active Retrieval——先让 agent 生成当前 topic，再用 topic 对 6 个组件各取 top-10；匹配方式有 embedding_match、bm25_match、string_match；结果按来源打 `<episodic_memory>` 这类标签注入 system prompt。
4. **去重与冲突**：同类型内由 manager 避免冗余；Auto-Dream 审查并合并重复、尽量解决 stale/conflicting 条目；开启图记忆时在超图上合并重复 anchor，而不是重写记忆行。
5. **遗忘与晋升**：Core 超 90% 触发 rewrite；Auto-Dream 做清理/合并；论文没有描述 TTL、时间衰减或跨类型晋升（README 的 Auto-Dream 是产品侧补充）。
6. **评测**：ScreenshotVQA（近 20,000 张高分辨率截图/序列；较 RAG +35% 准确率、存储 -99.9%）和 LOCOMO（LLM-as-Judge 85.38%，gpt-4.1-mini）。
7. **工程代价**：PostgreSQL + pgvector + 原生 BM25；可选 Neo4j 存 provenance hypergraph；实验里用 SQLite 存抽取结果。每次插入要 1 次 meta manager + 0–6 次 memory manager 调用，function call 轮次多，成本高。

**未确认**：Auto-Dream 的触发条件/频率；Core rewrite 的具体 prompt 与丢失率。

#### 12) LangMem

来源：[LangMem Conceptual Guide](https://langchain-ai.github.io/langmem/concepts/conceptual_guide/)。

1. **记忆分层**：semantic（collections 无界知识 / profiles 单文档当前状态）、episodic（成功交互的完整情境+思路+原因）、procedural（system prompt 规则，随反馈演化）；用 namespace 做组织。没有 working memory 层（working 就是当前对话上下文）。
2. **写入策略**：由 LLM memory manager 决定 extract/update/remove/consolidate/invalidate；两种时机——hot path（对话中主动写，延迟可见）和 background（对话后/闲置时反思，召回更高但非实时）。文档明确说 over-extract 会降精度、under-extract 会降召回。
3. **检索**：LangGraph BaseStore 的语义检索；profiles 是单文档，直接注入；collections 按相似度取。文档还建议 recall 应结合 similarity + importance + strength（最近/频率），但 SDK 默认是否实现未确认。
4. **去重与冲突**：memory manager 负责 update/remove/consolidate/invalidate；没有独立冲突检测器，也没有双时态。
5. **遗忘与晋升**：没有时间衰减/TTL；background 周期性 consolidate；procedural 由 prompt optimizer 根据反馈演化。没有“短期→长期”的自动晋升。
6. **评测**：文档没有给公开 benchmark 或数字（未确认）。
7. **工程代价**：LangGraph + BaseStore（后端可配，具体后端清单未确认）；每次抽取 1 次 LLM；无图数据库必需。

**未确认**：SDK 默认 store 后端、单次抽取 token、是否有内部评测。

### 1.2 评测基准说明（回答第 6 问的公共背景）

- **LOCOMO**（[arXiv:2402.17753](https://arxiv.org/abs/2402.17753)）：50 段极长对话，每段平均 300 轮/9k token/最多 35 个 session；QA 分 single-hop、multi-hop、temporal、open-domain、adversarial 五类；指标是 F1（部分匹配）+ recall@k，另有 event summarization（ROUGE/FactScore）和多模态对话生成（BLEU/ROUGE/BERTScore/MMRelevance）。Mem0/A-MEM/MIRIX/MemOS 都用了它，但多数只取 10 段对话、排除 adversarial，**跨论文数字不可直接比**。
- **LongMemEval**（[arXiv:2410.10813](https://arxiv.org/abs/2410.10813)）：500 道人工题，测 5 种能力——information extraction、multi-session reasoning、temporal reasoning、knowledge updates、abstention；7 种题型；标准设置 S≈115k token/题、M=500 sessions≈1.5M token。指标：QA accuracy（GPT-4o judge）、Recall@k、NDCG@k。它明确测“知识更新”和“拒答”，这两项最贴近我们的“过时/被替换”。
- **DMR**：MemGPT 提出的 Deep Memory Retrieval，MSC 的 500 段对话，单轮事实召回，指标 accuracy；Zep 论文批评它太简单、全上下文基线也能高分。
- **MuSiQue / 2WikiMultiHopQA / HotpotQA**：HippoRAG 系列用的多跳 QA，指标 R@2/R@5、EM/F1、AR@k（所有支撑 passage 是否都召回）。
- **ScreenshotVQA**：MIRIX 自建的多模态屏幕历史 benchmark，指标 accuracy + storage；不可与文本记忆 benchmark 直接比。

### 1.3 本轮没能确认的清单

- **单条写入成本**：Mem0、Zep/Graphiti、MemOS 都只给了检索/总延迟或整体 token 节省，**没有给“写入一条记忆平均多少 token/多少钱”**；只能按“每条 1–3 次 LLM 调用 + 1 次 embedding”估，不能当事实引用。
- **Letta 现状**：MemFS 的检索实现、默认数据库后端、dreaming 的触发频率与成本，官方文档没有逐条给。
- **A-MEM / HippoRAG 实现细节**：memory evolution 是否对每个邻居各调一次 LLM；HippoRAG 仓库的默认后端与增量更新实现。
- **Generative Agents**：embedding 模型与向量库的具体选型；importance/recency 权重是否做过敏感性分析。
- **MemoryBank**：保留率低的记忆到底是删除、降权还是按概率采样；“selectively forget”只有一句描述，**未确认**。
- **MIRIX**：Auto-Dream 的触发条件/频率；Core rewrite 的 prompt 与信息丢失率。
- **LangMem**：默认 store 后端、单次抽取 token、是否有内部评测（文档没有公开 benchmark）。
- **Voyager / LongMem**：Voyager 的向量库实现；LongMem 完整训练算力（GPU 型号/卡数/时长）。
- **没找到**：本轮调研的 12 个系统里，**没有一个把“视频秒级出处”作为记忆的一等字段**。它们要么存文本/图/向量，要么存 KV；出处最多是 `source`/episode 级，不是“哪一秒”。这不是说学术界没有相关工作，而是本轮在官方论文/README 里**未找到**同粒度实现——这恰好是我们的差异点，也意味着“claim + 秒级溯源”的分层/遗忘机制没有现成方案可抄，只能借机制自己拼。

---

## 二、三个可复用的机制

### 机制 1：把“写入”拆成带语义的操作，而不是存/不存

- **机制是什么**：新事实进来时，先取 top-s 相似旧记忆，再让 LLM 在“新增 / 补全 / 删除 / 失效 / 不动”之间选一个。Mem0 的 ADD/UPDATE/DELETE/NOOP 是定义最明确的版本；LangMem 的 memory manager 是同一思路，MIRIX 的 Auto-Dream 承担了部分合并/失效职责。
- **在哪个方案里**：Mem0（[arXiv:2504.19413](https://arxiv.org/abs/2504.19413)）第 2 节；Mem0^g 对矛盾关系只标 invalid 不删；LangMem 文档的 “update or remove outdated memories, consolidate”。
- **我们的哪条约束会受益**：“允许遗忘：知识会下沉、会过时、会被替换” + “成本敏感” + “库会脏”。只对 top-s 判，不做全量两两，正好压住 LLM 成本；`DELETE` 不能照抄（会破坏溯源），要改成“软失效”。

### 机制 2：双时态失效，旧 claim 不删除

- **机制是什么**：每条事实带两个时间轴——事实在现实里何时成立（`valid_from/valid_to`）、系统何时写入/失效（`created/expired`）；新事实与旧事实矛盾时，把旧事实的 `valid_to` 设为新事实的 `valid_from`，旧记录保留，可做 as-of 查询。Zep/Graphiti 把这套做进了图边；MemOS 的 version chain/rollback、MIRIX 的 Auto-Dream 是存储层/清理层的近似实现。
- **在哪个方案里**：Zep + Graphiti（[arXiv:2501.13956](https://arxiv.org/abs/2501.13956)）的 edge invalidation。
- **我们的哪条约束会受益**：“任何记忆都必须能点回原文那一秒” + “允许遗忘/替换”。旧 claim 不删，出处链不断；新 claim 指回旧 claim，形成“被谁更新”的可审计路径。

### 机制 3：多信号检索排序（recency × importance × relevance）

- **机制是什么**：检索分不是单一文本相似度，而是“时效衰减 + 重要度 + 相关性”的加权和。Generative Agents 用 recency（0.995/小时指数衰减）+ importance（LLM 1–10）+ relevance（embedding cosine），min-max 后 α=1 相加；Zep 用 hybrid 检索 + RRF/MMR rerank；LangMem 文档也明确说 recall 应结合 similarity、importance、strength（最近/频率）。
- **在哪个方案里**：Generative Agents（[arXiv:2304.03442](https://arxiv.org/abs/2304.03442)）4.1 节；Zep 的 reranker。
- **我们的哪条约束会受益**：“成本敏感”（这些信号都能从已有字段/规则算，不需要新模型）+ 当前 `Index.score` 只有 bigram 相似度 + 手写概念表，`quality_of` 算了却只用于来源归属，排序确实还没用上质量/时效。

---

## 三、三个不适用的机制

### 1) LongMem 的 KV-cache / SideNet 参数化记忆

- **为什么不适用**：它把记忆编码进 attention 的 key/value，需要训练 SideNet（26B tokens）、GPU 和 faiss；记忆内容不可读、不可定位到视频秒数；memory bank 固定约 65k token 且 FIFO 淘汰，长视频后半段会丢。它解决的是“长上下文语言建模”，不是“可检索、可溯源的知识单元”。
- **对应我们哪条约束**：本地优先（SQLite/CPU 起步）、单条视频理解 ≤ 几千 token、必须点回原文那一秒。三条全冲突。

### 2) MemGPT 的 self-editing memory + 全量上下文注入/递归摘要

- **为什么不适用**：MemGPT 假设有一个多轮交互的 agent，让 LLM 在每轮自己决定把什么写进 working context/archival；我们是离线批处理，没有“回合”让它自我编辑。每轮额外 LLM 管理内存会把单视频成本推高；递归摘要是 lossy，摘要里的 claim 无法逐字回原文，会直接过不了我们 `quote` 必须在字幕里逐字出现的校验。
- **对应我们哪条约束**：成本 ≤ 几千 token/视频、claim 粒度、100% 可溯源。可以借它的“分层 + 压力驱逐”思想，但不能借它的执行形态。

### 3) Voyager 的 skill library

- **为什么不适用**：Voyager 记的是可执行代码，靠 Minecraft 的确定性执行器和 self-verification 判成功；我们的记忆是陈述性 claim（一句话 + 出处），没有便宜、可靠的成功信号，也没有执行环境。把 claim 写成“可执行技能”会强行改变知识形态，且 procedural memory 不是视频知识的主形态。
- **对应我们哪条约束**：最小单位是 claim（不是代码/技能）、成本敏感（每次写入都要跑执行+验证不现实）、本地优先（要引入游戏/执行沙箱）。

> 附：HippoRAG 的 OpenIE + PPR 不是“不适用”，而是“现在不划算”——每 passage 一次 LLM 抽三元组、还要维护图跑 PPR；我们的 claim 已经是原子断言，再抽一层三元组是重复劳动。等 claim 过万、跨视频多跳检索成为瓶颈时再评估。

---

## 四、对我们的三条建议

> 前置：按 AGENTS.md 第一条，动数据模型前先补 `docs/specs/claim-lifecycle.md`（目标/非目标/方案/验收/依赖五段），跑 `python tools/gate.py spec claim-lifecycle`；本轮建议不新增任何 Python 包，`deps.allow.json` 不变。

### 建议 1：给 claim 加“生命周期 + 失效不删除”，先补上第四类“已更新/过时”

1. **具体做什么**（带文件/模块指向）
   - `app/store.py`：`knowledge` 表复用当前**未被读写**的 `activation` 列承载生命周期状态（`active / superseded / conflict / archived`），新增 `cid TEXT`（与 state 里的 `c_xxxxxxxx` 对齐）、`valid_from TEXT`、`valid_to TEXT`、`superseded_by TEXT`、`last_seen TEXT`；照 `_ensure_segment_columns()` 的写法加一个 `_ensure_knowledge_columns()` 做幂等迁移；`add_knowledge()` 增两个可选参数 `cid`、`valid_from`；新增 `set_last_seen(kid)` 和 `set_validity(kid, valid_to, superseded_by)` 两个小函数。
   - `app/pipeline/run.py`：抽 claim 的循环（约 282 行 `store.add_knowledge(...)`）传入 `cid=_cid(k["statement"])`、`valid_from=meta.get("pubdate") or store.now()`；`_claim()` 从 `k` 里带出 `kid`（knowledge 主键）、`cid`（为 NULL 时回退 `_cid(k["statement"])`）、`activation`、`valid_from`、`valid_to` 写进 move；`_attach()` 用 `store.set_last_seen(move["kid"])` 更新 `last_seen`（旧 move 没有 `kid` 时跳过，等回填后补）；`graft()` 的 `conflict` 分支保持“两条都留”，只把新 claim 标 `conflict`，旧 claim 仍是 `active`（冲突不等于失效）。
   - `app/engine.py`：`recall()` 默认跳过 move 里 `activation != "active"` 或 `valid_to` 非空的 claim；新增可选 `as_of` 参数（按 move 里的 `valid_from <= as_of < valid_to` 过滤），给“我去年学的时候是怎么说的”留口。
   - `app/server.py`：`/api/recall` 透传 `as_of`；`/api/health` 加 `superseded`、`archived`、`needs_review` 三个计数。
   - `tools/backfill_claim_lifecycle.py`（新脚本，只读旧库、写新列）：先给 `knowledge` 回填 `cid`（`run._cid(statement)`，与 state 里已有的 `c_xxxxxxxx` 对齐），再按 `resources.pubdate` 回填 `valid_from`；历史 232 条无 `cid` 的缺口（`DESIGN.md` 已知缺口 #1）在同一脚本里处理。
   - `tests/test_claim_lifecycle.py`：迁移幂等、`add_knowledge` 带 `cid/valid_from`、`_claim` 带出 `kid/cid`、`recall` 默认过滤 `superseded`、`as_of` 能查回旧 claim。
2. **为什么是我们需要的（对应哪个痛点）**
   - `docs/BLUEPRINT.md` 第 5 节把“这条让我的旧知识过时 → 旧 claim 标 outdated”列为第四类，并明说“**还没做**”；`docs/specs/claim-merge.md` 的「非目标」也写着“不自动删除/覆盖旧 claim；没有 `outdated` 状态”。
   - 现在 `recall()` 会把过时 claim 当步骤返回，用户点开还是旧那一秒；这是“知识不是越积越多，是要被替换的”这条产品主张的硬缺口。
   - 复用 `activation` 列而不是加一堆新列，能让迁移面最小；`store.knowledge` 与 `state["nodes"][*]["moves"]` 两套存储的 `cid` 也能借这次回填对齐。
3. **代价（人日）与风险**
   - 约 **2 人日**：schema+迁移 0.5、写入路径 0.5、recall 过滤 0.3、回填脚本 0.4、测试 0.3。
   - 风险：① 历史 claim 缺 `cid`/来源，回填只能部分成功，必须允许“回填失败保持 `active` 并记事件”；② `activation` 原本语义不明，复用要在 spec 写明，避免下一个人误读；③ SQLite 的 `activation` 与 state move 的 `activation` 会双写，必须约定以 SQLite 为准、`load_state()` 后用 SQLite 覆盖 move 状态，否则同一 claim 两个状态。

### 建议 2：把 `judge_pairs` 的四分类扩成“写入操作”，新增 `supersede` 与 `noop`

1. **具体做什么**（带文件/模块指向）
   - `app/pipeline/llm.py`：`judge_pairs` 的返回 schema 从 `same / complement / conflict / unrelated` 扩为 `same / complement / conflict / supersede / noop / unrelated`；`supersede` 必须带 `supersedes`（旧 claim 在同批候选里的序号）和 `why`（一句话理由），`noop` 表示“已有等价说法，不需要新 claim”。`find_conflicts` 同样加 `supersede` 选项。
   - `app/pipeline/run.py`：`_relations()` 把 top-1 候选和 verdict 一起返回；`graft()` 消费：`same`→`_attach`（已有）；`complement`→新 claim（已有）；`conflict`→新 claim + `conflictWith`（已有）；`supersede`→新 claim 正常入树，旧 claim 的 `kid` 从候选 move 取（建议 1 已把 `kid` 写进 move），调 `store.set_validity(kid, now, 新 cid)` 并把该 move 标 `activation="superseded"`、`valid_to=now`；`noop`→不写、只 `last_seen=now`。
   - 无 LLM key 的降级路径：只在“同属性数值互斥”或“极性相反且 `sim >= 0.35`”时生成 `supersede` **候选**，标 `needs_review=True`，不自动失效；其余仍走 `relation()` 的 same/complement/conflict。
   - `app/server.py`：`POST /api/claim/<cid>/restore` 把 `superseded` 改回 `active`、清 `valid_to/superseded_by`，给人工纠错留口。
   - `tests/test_judge_supersede.py`：stub LLM 返回 `supersede` → 旧 claim 失效、新 claim 带 `superseded_by` 反向指针；无 key 时只标 `needs_review`，不改状态；`noop` 不新增 claim。
2. **为什么是我们需要的（对应哪个痛点）**
   - 现在的四分类没有“新说法让旧说法过时”这个动作：`conflict` 是两条都留、永不失效；`complement` 是再加一条；结果库里同一件事可以有 5 条都“有效”的说法，检索时谁排前面全看 bigram。
   - Mem0 用 DELETE、Zep 用 invalidate，我们只能二选一：DELETE 直接破坏“点回原文”，所以必须选 invalidate，这正好落在建议 1 的字段上。
   - `noop` 的作用不是省 LLM 调用（它和 other verdict 在同一次调用里），而是给模型一个“不该新建”的出口：现在判不出“完全等价”时容易硬选 `complement` 新建一条，`noop` 能减少重复 claim。
3. **代价（人日）与风险**
   - 约 **1.5 人日**：prompt/schema 0.3、解析与落库 0.5、无 key 降级 0.3、测试 0.4。
   - 风险：① 模型过度 `supersede`，把“补充”误判成“替换”，导致旧知识被误杀；缓解是要求 `supersedes` 必须指向同枝已有 `cid`、`why` 非空、同属性（复用 `_same_attribute`），并提供 restore 接口；② 与 `conflict` 的边界模糊（“两种说法都留”vs“新说法替换旧说法”），需要在 prompt 里写死判据：**能同时成立→conflict；不能同时成立且新证据更强→supersede**；③ 无 key 时的规则候选会漏语义替换，只能标 `needs_review`，不能假装判准。

### 建议 3：检索排序接入时效/来源/掌握度，不再只靠 bigram

1. **具体做什么**（带文件/模块指向）
   - `app/engine.py` 的 `Index.score()`：保留现有 `sim * 2.6` 和关键词/触发词/标题/CONCEPTS 修正，另加三个**加法项**（不改主相似度）：
     - `recency = exp(-days_since(pubdate)/180)`，无 `pubdate` 用 0.6（与 `run.quality_of` 的新鲜度口径一致）；
     - `support = min(1, log2(1 + len(sources)) / 3)`，来源越多越靠前；
     - `mastery = node.mastery / 100`，已沉淀的知识优先。
   - 权重先放 `app/constants.py`（如 `W_RECENCY=0.10`、`W_SUPPORT=0.08`、`W_MASTERY=0.06`），默认值可整体置 0 复现旧行为；`recall()` 的候选过滤与步骤排序用这个新分，`gaps` 的判定逻辑不动。
   - `app/engine.py` 的 `recall()` 输出里加 `scoreParts`（sim/recency/support/mastery 各多少），`/api/health` 汇总均值，方便调参和解释“为什么这条排第一”。
   - `tests/test_index_signals.py`：同文本、不同 `pubdate`/`support`/`mastery` 时排序变化符合预期；三个权重置 0 时结果与旧实现逐条一致（防回归）。
2. **为什么是我们需要的（对应哪个痛点）**
   - `docs/BLUEPRINT.md` 第 3 节验收表自己写着“⑤ 调用 ✅ 但排序还没用上质量分”；`docs/specs/recall.md` 的「非目标」也承认“排序只由文本相似度 + 手写概念表决定”。
   - `run.quality_of()` 已经算了传播/密度/新鲜度，但只用于来源归属（`_attach` 时 `q` 取更大值），没进检索排序——这是现成的、零新依赖的信号。
   - Generative Agents 和 Zep 都证明 recency/importance 是有效排序信号；我们不需要 embedding，只要把已有字段接进 `score()`。
3. **代价（人日）与风险**
   - 约 **1 人日**：打分 0.3、权重与常量 0.2、离线对比 0.3、测试 0.2。
   - 风险：① 小样本（现有 116 条来源）上调权重容易过拟合，先只加 `recency` 一项、观察一周再决定是否加 `support/mastery`；② 时效项会压过文本相关性，导致“新但无关”排前面，所以权重必须远小于 `sim * 2.6`，且保留置 0 开关；③ `pubdate` 缺失的历史资源统一记 0.6，会让老资源整体吃亏，需在报告里标注口径。

**落地顺序与总代价**：建议 1 → 2 → 3（2 依赖 1 的字段，3 独立但最后做）。合计约 **4.5 人日**，单条均 < 3 人日，符合 `docs/MEMORY-RESEARCH.md` 的“> 3 人日进 v0.8”规则。三条都**不新增 per-claim 的 LLM 调用**（`supersede` 复用现有 `judge_pairs`/`find_conflicts` 的那一次调用，`noop` 只是多一个枚举值），也不新增依赖，`python tools/gate.py deps` 应保持通过；每条都要有对应测试从红变绿，`python -m pytest tests -q` 全绿后才允许提交（AGENTS.md 第四条）。
