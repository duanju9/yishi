# 证据闸门（evidence gate）

## 目标
一条知识只有在**能定位到原文引文**时才允许入库并分配时间戳；模型调用整体失败时，不允许把规则兜底标成模型结果。

## 非目标
- 不改数据库表结构（`quote` 落库需要 schema 变更，走 T01 契约 + ADR，见「后续」）。
- 不重写章节切分、不改检索排序、不动前端渲染。
- 不追求召回率；证据不足时允许返回零条。

## 方案
1. `llm.clean_claims`：引文为空 → 丢弃；引文不在本章字幕里逐字出现 → 丢弃。
   原实现是 `if quote and quote not in text`，空引文直接放行（审计 P0-1）。
2. `run._locate`：无任何字幕与断言有字面重合时返回 `None`，不再默认落到章节起点（审计 A02）。
   调用方遇 `None` 跳过该条，不写库。
3. `llm.analyze_full`：记录成功批次数；有送审章节但**零批次成功**时抛错，
   让 `run.py` 走既有的降级路径，而不是返回一个"空的成功"（审计 P0-5）。
4. `run.py` 降级时显式写 `analyzer="rules"`（沿用建表默认值，不新增第三个取值），不再保留 `deepseek`。

被否掉的方案：
- 「提高字面相似度阈值」：阈值是拍脑袋的常量，会把正常改写误杀；先要求"有重合"，阈值留到有对照实验时再定。
- 「让模型自报证据秒数」：模型给的时间不可信（T00-A 已证），且无法校验。

## 验收

- [ ] `test_claim_without_quote_is_dropped`：空引文的 claim 返回空列表
- [ ] `test_claim_with_foreign_quote_is_dropped`：引文不在字幕里返回空列表
- [ ] `test_claim_with_real_quote_survives`：引文逐字命中则保留
- [ ] `test_locate_returns_none_when_no_line_matches`：定位不到字幕时返回 None，不再给章节起点
- [ ] `test_analyze_full_raises_when_every_batch_fails`：全批失败抛错，不返回空成功
- [ ] `test_analyze_full_drops_claim_that_lost_its_quote`：空引文 claim 计入 dropped
- [ ] `python -m pytest tests -q` 全绿（本次 106 passed）

## 依赖

无新增依赖，只用 Python 标准库（`json`、`os`、`sys`）与项目内已有模块；
不引入新包，故不触发 `deps.allow.json` 变更，也不需要 `gate.py oss` 打分。

## 后续
`knowledge.quote` 落库 + `analyzer` 枚举冻结，进 T01 契约；落库后前端调试台才能显示"这句话出自哪一行"。

## 变更记录

- 2026-12-01 初版：T00 审计 P0-1 / A02 / P0-5 的修复规格
- 2026-12-01 补实测基线：`python tools/measure_gate.py`（只读真实库）

### 实测基线（2026-12-01，data/yishi.db）

| 项 | 数量 | 占比 |
|---|---|---|
| 现有 claim | 185 | 100% |
| 新闸门下保留（至少一处二字重合） | 184 | 99.5% |
| 新闸门下丢弃（零重合，旧代码会给章节起点秒数） | 1 | 0.5% |

按分析器：`deepseek` 保留 143 / 丢弃 1；`rules` 保留 41 / 丢弃 0。
被丢弃样例：`t=0.0 | 举手、捏脸等小动作能增加画面生活感`。

**结论**：闸门不会把现有语料砍掉一半，它只拦"确实找不到出处的句子"。
**限制**：这是字面证据，不是事实证据 —— 编造的断言只要复用真实词汇仍会通过；
真正的把关要靠 T02 的引文落库 + 人工抽样。

