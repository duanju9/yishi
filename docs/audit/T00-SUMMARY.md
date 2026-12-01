# T00 · 真实源码与假数据审计汇总

> 审计对象：`duanju9/yishi` @ `358326b`，`app/` 7,081 行，12 个测试文件，56 次提交
> 方法：三路独立只读审计（数据链路 / 认知与统计 / 前端与实验口径）+ lead 逐条复核 P0
> 基线：`python -m pytest tests -q` → **98 passed in 5.82s**（2026-12-01 20:47 实跑，exit 0）
> 分级口径按用户规则：假数据、数据丢失、隐私泄漏、核心闭环失败 = **P0**，不按审计员习惯降级

## 一、P0 清单（必须阻断验收）

| # | 位置 | 问题 | 影响 | 处置 |
|---|---|---|---|---|
| P0-1 | `app/pipeline/llm.py:276` | `if quote and quote not in text` —— **空引文直接放行**。离线复现：输入"相机曝光"，模型断言"月亮是奶酪做的"，`quote=""` 即入库，并拿到真实秒数与质量分 | 无证据的知识进入权威库，外观与真实知识完全一致 | 引文为空即拒绝；引文落库可审计（契约变更走 ADR） |
| P0-2 | `app/engine.py:137,170,178`；`data/seed_life.json`、`seed_visual.json` | 41 个种子节点带 `mastery=55~80`、`usedCount=5~6`、`lastUsed=2026-11-20/26`，首次启动原样进树，前端渲染为"你的收藏/你已掌握" | 用户一打开就"拥有"别人的记忆与经历 | 种子降级为显式 demo dataset，默认不加载；真实数据不明先隔离 |
| P0-3 | `app/engine.py:932`、`1006`；`app/engine.py:942-948` | 认可一次 +4 掌握度；实测 17 次认可 → mastery 68、`usedCount=0`、到期复习表为空 | 没做过一次却被判"掌握"，收藏/确认/掌握/验证四类状态被合并 | 四类状态拆字段，掌握度只能由实践证据推进 |
| P0-4 | `exp/feature_smoke.py:61,110,123`；`docs/research/FEATURE-TEST-LOG.md:4,29` | 冒烟报告**不执行 pytest**，直接拼字符串写入"98 passed"；gzip"189KB"也是常量 | 编造测试通过率，污染验收依据 | 报告只允许写实跑输出；无执行记录一律 `NOT_RUN` |
| P0-5 | `app/pipeline/llm.py:301-346`、`app/pipeline/run.py:233-269,294` | 全批 LLM 失败仍返回真值字典，流水线写 `analyzer=deepseek`，前端显示"DeepSeek 理解" | 规则抽取冒充模型结果，来源标签是假的 | 降级必须改标 `analyzer=rule` 并在 UI 显示 |

> 注：P0-1/P0-5 的底层是同一件事 —— **没有"无证据不得入库、无模型不得标模型"的闸门**。

## 二、P1 摘要（本轮必须处理或明确豁免）

| # | 位置 | 问题 |
|---|---|---|
| B03 | `engine.py:156` | 六维分数 0.62/0.48/0.55/0.37/0.41/0.52 硬编码，`evalRounds=0` 仍画数值雷达 |
| B04 | `engine.py:259` | `opened = int(sources*0.31)+4`，与打开行为无关，零来源也有 4 |
| B09 | `constants.py:10,17` | 深层阈值 68/75/80 三处不一，缓存不随写入刷新（habits 72 vs 实际 152） |
| B14 | `engine.py:218-239` | SQLite 与 `data/state.json` 两套事实，回退可读到陈旧副本 |
| B15 | `engine.py:818`、`run.py:740` | 34 条 links 全无来源字段；14 个节点 transfers 是模型给的场景字符串，无验证 |
| A02 | `asr.py:113-127` | VAD 空结果按字数分摊时间，未标"估算"；LLM 无匹配时直接给章节起点 |
| F05 | `app/web/poster.html:154` | 91→57 是 37.4%，页面写"压掉 43%"，算术不符 |
| F09 | `exp/vlm.py:90` | 缓存命中直接返回历史 latency，被当成并发性能数字 |
| F12 | `exp/intent_eval.py:43` | 意图评测是 query 级 hit@k，被当成产品召回率；无通用模型基线 |

## 三、四类状态分离核查（T01/T03 的输入）

| 类别 | 现有字段 | 是否独立 | 结论 |
|---|---|---|---|
| 收藏 | `resources`/`knowledge`/`node.sources` | 有记录，但自动入树、种子同权 | 需加"用户动作"门槛 |
| 认知确认 | `node.commitment.agree/scenario/note` | 否，同时改 mastery | 必须解耦 |
| 知识掌握 | `node.mastery` + `knowledge.mastery`（枚举） | 否，两套互不同步 | 必须先冻结单一口径 |
| 实践验证 | `node.usedCount/lastUsed`、`knowledge.mastery=demonstrated` | 否，非实践按钮也加 usedCount | 需独立验证对象与产物 |

## 四、数据事实源与备份

- 权威：`data/yishi.db`（SQLite）。实测行数：resources 28 / segments 78 / knowledge 185 / evidence 5 / events 188 / claim_variants 11 / relations 0。
- 冲突：`data/state.json` 作为回退副本与 SQLite 分叉（41 节点 vs 103 节点）。
- 备份：`data/yishi.db.bak-20261201-2045`（跑测试前已做，未纳入 git）。
- Seed 判定：保留为 fixture，但**不得默认加载**；真实数据不明者先隔离，不删除。

## 五、未验证项（明确不宣称）

- 未联网核验种子来源视频是否真实存在、标题是否匹配、结论是否真在该秒出现。
- 未证明"每次归并都错"；确认的是逐条来源与推导不完整。
- 未发现 tests 里 mock LLM/ASR 后谎称真实模型测试；已证实的是**报告层**编造通过率（P0-4）。
- 未启动浏览器逐页核对部署版本；页面结论基于渲染代码。
- exp/ 的远端模型调用身份不可复核（缓存键未含 model/endpoint/max_tokens）。

## 六、结论

跑得快，护栏薄。真正危险的不是"用了假数据"，而是**假数据与真数据同形**：
无引文的 claim 和真 claim 一样带秒数、带质量分；种子节点和用户节点一样带掌握度；
规则兜底和模型结果一样标 `deepseek`。所以 T01 契约必须把"证据、来源、分析器身份"变成**必填列**，
T02/T06 必须以"无证据即零条"为验收硬条件。

---

*审计执行：audit-data / audit-cognition / audit-frontend（独立子 agent）+ lead 复核 · 2026-12-01*
