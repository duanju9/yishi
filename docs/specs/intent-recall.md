# spec · intent-recall

> 目标场景：用户收藏夹里的「拍摄」内容（姿势 / 语言归纳 / 动作），要能按**当下的个人意图**取回来，
> 并且区分**通用层**（放之四海皆准的规律）与**特化场景**（咖啡店/地铁/雪山的具体做法），
> 同一知识点的**不同变体要保留、不合并**。

## 目标

一条真实摄入的视频，其 claim 在入库后被自动标注：
`level`（foundation / scenario）、`scene_tags`（场地/光线/风格/姿态/部位/主体/器材）、`uses`（特化依赖的通用层），
跨视频的同义与近似关系落进 `claim_variants`（same / near），
并新增一个 `POST /api/intent`：输入一句人话（个人意图），返回**有顺序的行动路径**——
先补它依赖且掌握度低的通用层，再给特化场景的具体做法；每一步都带真实证据（秒、帧、本地回跳链接）和变体说明。

验收口径：给定 12 条真实意图 query，至少 9 条的首条命中「人工预先标注的期望 claim 集合」；
分层分类在 30 条真实 claim 的人工标注上 ≥80% 一致。

## 非目标

- **不引入向量库 / 图数据库 / 新依赖**：全部用 SQLite + 标准库，`app/` 零新增依赖。
- **不改现有表的主键与层级**：只允许给 `knowledge` **追加列**，并新增 `claim_variants` 表。
- **不改 `/api/recall` 的返回语义**：意图召回是新端点 `/api/intent`，旧端点行为不变。
- **不做四档写入规则**（收藏/推断/辅助/独立）：留 v2.1。
- **不做姿态自动判同**：沿用 `REFERENCE-LIBRARY.md` 的结论（跨视频关键点距离 > 同视频近姿），
  变体判定这次只走**文本 + 场景标签**，姿态证据只作为展示与证据，不参与合并。
- **不做多用户**：仍假设单人本地库。

## 方案

**选型结论：规则分层 + 文本/场景判变体 + 意图检索排序，全部在现有 SQLite 上做。**

1. `app/pipeline/stratify.py`（新，纯标准库）
   - `SCENES` 词表：场地 / 环境光 / 风格 / 姿态 / 部位 / 主体 / 器材；
   - `classify(text)`：有具体场地标签 → scenario；有因果/规律词且无场景 → foundation；
     有姿态/环境但无因果 → scenario；其余 → foundation（附 `reason` 供人工复核）；
   - `pair_kind(a,b)`：字 bigram 余弦 + 场景标签重叠 → same(≥0.75) / near(0.42–0.75 且共享标签) / different；
   - `apply(rid)`：给该资源的 claim 写 level/scene_tags/uses（uses = 同标签的 foundation，取前 2）；
   - `link_variants()`：全库两两比对，幂等重建 `claim_variants`。
2. `app/store.py`：`knowledge` 追加 `level / scene_tags / uses / variant_of` 四列（沿用现有 ALTER 迁移模式）；
   新增 `claim_variants(id, a, b, kind, score, diff, created_at)`；新增 `knowledge_all()`（JOIN 章节取帧与资源）。
3. `app/engine.py`：
   - `parse_intent(query)` → 场景/风格/主体/目标；
   - `recall_intent(state, query, rows=None)` → 打分（场景 0.45 / 文本 0.35 / 风格 0.15 / 掌握度加成），
     特化命中后把它的 `uses` 通用层**提前**，低掌握度的通用层再前移；变体不参与主排序但随步展示；
   - 缺口提示：特化命中而其通用层不在库里或掌握度低 → `gaps: ["你在背答案…"]`。
4. `app/pipeline/run.py`：`graft()` 之后调用 `stratify.apply(rid)` + `link_variants()`，失败只记事件不中断。
5. `app/server.py`：新增 `POST /api/intent`、`GET /api/variants`（只读）。
6. `tools/ingest_fav.py`：读公开收藏夹接口（`x/v3/fav/resource/list`），按关键词/时长筛选后批量入队。

**被否掉的方案**

| 方案 | 否掉理由 |
|---|---|
| 用 LLM 直接给 level/scene_tags | 每次摄入多一次调用、不可复现、测试无法离线；先用规则，LLM 只做增量润色（v2.1） |
| 上 sqlite-vec / faiss 做意图召回 | 现有库 <1000 条 claim，字 bigram + 场景标签足够；上线向量反而引入新依赖与精度黑盒 |
| 变体合并成一条（Mem0 式 UPDATE） | 实测同姿/近姿边界不稳（三分类 1/4），合并即丢信息；改为 `claim_variants` 保留双条 |
| 把通用层做成树的父节点 | 改动树结构（数据模型变更），且一个通用层会被多个特化复用（多对多），树表达不了，用 `uses` 引用 |

## 验收

- [ ] `tests/test_stratify.py`：30 条真实 claim 的分层标注与期望一致率 ≥80%（用例内固化标注）
- [ ] `tests/test_stratify.py`：same / near / different 三组变体 pair 判定全部正确
- [ ] `tests/test_intent_recall.py`：同一 query 的返回顺序里，通用层一定出现在它依赖的特化之前
- [ ] `tests/test_intent_recall.py`：命中特化而通用层缺失时返回 `gaps`，且不静默补一条假 claim
- [ ] `tests/test_intent_recall.py`：变体在步骤里以 `variants` 出现，且主排序只用规范条
- [ ] `python -m pytest tests -q` 全绿（现有 66 条不得倒退）
- [ ] 真库评测：12 条真实意图 query，首条命中期望集合 ≥9 条（`exp/intent_eval.py` 输出 recall@1 / recall@3）
- [ ] `POST /api/intent` 在真实库上返回 ≤8 步、每步有 `evidence.frame` 且文件存在
- [ ] 幂等：同一视频重跑 `stratify.apply` 不产生重复 `claim_variants`

## 依赖

- **无新增**：只用标准库（`re`/`json`/`sqlite3`/`urllib`）；现有依赖 `Pillow`（报告配图）与 `imageio_ffmpeg`（抽帧）已登记，无需改动 `deps.allow.json`。

## 变更记录

- 2026-11-30 初版。依据：`docs/research/V2-PLAN.md` 第二、三节；实测变体边界不稳（1/4），故变体只做「记录 + 展示」，不做自动合并。
- 2026-11-30 实现期补充（不改目标，只补规则）：
  1. 新增 `level=noise`（ASR 口令/数拍子），噪声 claim 不进知识层、不参与变体、不被召回；
  2. 场景标签支持**上下文补全**（章节标题 + 视频标题），否则"咖啡店"这类场景连不上；
  3. 加轻度同义归一（拍照/拍摄→拍，动作/摆姿→姿势，人物→人像），不碰语义方向；
  4. 通用层可被**直接召回**（场景标签命中或字面相近时），不再只作为特化的前置；
  5. 变体每条 claim 最多保留 2 个最近邻（避免同场景全连接成网）。
  实测：recall@1 0.67、recall@3 0.75（有源 11 条为 0.73 / 0.82），**首条命中目标未达成**，如实记录。
