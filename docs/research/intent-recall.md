# 意图召回 · 实现与实测（分支 `feat/intent-recall`）

> 一句话：**收藏夹里的拍摄视频，按一句人话取回来；先给规律，再给这个场景里的做法；
> 同一个知识点的不同变体单独留着，不合并。**

## 1. 做了哪些东西

| 文件 | 作用 |
|---|---|
| `app/pipeline/stratify.py` | 规则分层：foundation（通用层）/ scenario（特化场景）/ noise（ASR 噪声）；场景词表；`uses` 依赖；`pair_kind` 变体判定；`apply()` / `link_variants()` |
| `app/intent.py` | `parse_intent()`（场景/风格/主体）+ `recall_intent()`（打分、通用层前置、缺口提示、证据与变体挂载） |
| `app/store.py` | `knowledge` 追加 5 列（level / scene_tags / uses / variant_of / confidence）；新增 `claim_variants` 表；`knowledge_all()` |
| `app/pipeline/run.py` | 摄入完成时自动跑分层 + 变体（失败只记事件，不阻断） |
| `app/server.py` | `POST /api/intent`、`GET /api/variants`、`GET /api/strata` |
| `tools/stratify_cli.py` | 历史数据补跑：`--all` / `--rid` / `--variants` |
| `tests/test_stratify.py` | 12 条真实 claim 的分层标注一致率 ≥80%、三组变体判定、`uses` 选取、幂等 |
| `tests/test_intent_recall.py` | 通用层必在特化之前、低掌握度优先、证据秒/帧/回跳、变体只展示不排序、缺口显式返回 |

## 2. 真实数据

- 收藏夹：`拍摄的我`（`fid=2198835806`，60 条，公开接口可读）
- 本次摄入 **13 条短片段**（15–145s），全部走现有流水线：无 CC 字幕 → 本地 SenseVoice → 章节 → DeepSeek 抽 claim
- 得到 **35 条 claim**；全库现在是 180 条 claim（含此前摄入）

| 指标 | 值 |
|---|---|
| foundation | 140 |
| scenario | 32 |
| noise（ASR 口令/数拍子） | 8 |
| 跨视频变体对 | 8（每条最多 2 个最近邻） |

## 3. 实测指标

评测口径：12 条真实意图 query，期望关键词出现在返回步骤的 **claim 原文或场景标签**里即算命中。
**这是关键词级校验，不是人工判分。**

| 指标 | 值 |
|---|---|
| recall@1（全部 12 条） | **0.67** |
| recall@3（全部 12 条） | **0.75** |
| recall@1（库里有对应内容的 11 条） | **0.73** |
| recall@3（有源 11 条） | **0.82** |
| 未命中（@1） | 地铁站（该视频唯一的 claim 被 ASR 判成噪声，库里没内容）、阴天人像（库里没有讲阴天的 claim）、拍得不僵硬（命中在 @3）、花树（库里没有） |

**没达标**：spec 里写的是「12 条 ≥9 条**首条**命中」，实际 8/12（有源 8/11）；按前 3 条算是 9/12（有源 9/11），刚好压线。

## 4. 为什么只有 0.67（诊断，不是借口）

1. **数据缺口**：4 条未命中里，2 条库里根本没有对应 claim（阴天、花树），另 1 条（地铁）该视频唯一的
   claim 被 ASR 噪声规则挡掉了，属于"有视频但抽不出知识"。
2. **claim 粒度**：ASR→LLM 抽出来的 claim 是"做法"（"抱枕靠近自己…"），场景名词常常只出现在标题里。
   所以分层要把**章节/视频标题补进场景标签**，否则「咖啡店」这类场景根本连不上——这一条已经修了，是本次提升的关键。
3. **字 bigram 的极限**：「腿短」和「显腿长」字面差很远，靠词表命中；换个说法就掉。
   加了一层**轻度同义归一**（拍照/拍摄→拍，动作/摆姿→姿势，人物→人像），只归一"同一个东西的不同说法"，
   不碰语义方向；再上一档就得引入 embedding（那要先改 spec、加依赖）。
4. **通用层也能被直接召回**：「怎么拍得不僵硬」命中的是一条 foundation（"尽量不要站得太僵硬"），
   修法是：场景标签命中或字面相近的通用层，可以直接作为一步返回（`why` 写"这句话本身就在讲这件事的规律"）。
   这条把 recall@3 从 0.67 拉到 0.75。

## 5. 已知问题

- **变体判定偏保守**：优先"同场地不同做法"，所以跨场景的相似说法判不出来；反过来，同一场地里的两条不同做法会互相成为变体（这是刻意的：变体 = 同一知识点的不同做法）。
- **噪声识别是启发式**：能挡住"对…对…""123"这类，但挡不住语义混乱但字面通顺的 ASR 输出。
- **证据帧是章节首帧**：`knowledge.frame` 复用章节封面，不是 claim 那一秒的帧；报告里的截图是按 claim 的 `t` 现抽的，但接口返回的 `frame` 还是章节帧（v2.1 要改成按 claim 秒抽）。
- **`uses` 只连共享具体标签（场地/姿态/主体）**：所以"重心放一条腿上"这种没有标签的规律连不上，是已知漏。

## 6. 复现

```powershell
python app\server.py --port 8902
python tools\ingest_fav.py --fid 2198835806 --limit 13      # 拉收藏夹并排队
python tools\stratify_cli.py --all                          # 分层 + 变体
python exp\intent_eval.py                                   # 12 条 query 的 recall
python exp\build_report.py                                  # 生成 docs/research/intent-recall.html
```

图文报告：[intent-recall.html](intent-recall.html)（截图：[intent-recall.png](intent-recall.png)）
