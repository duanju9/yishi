# 认知状态分离（state separation）

## 目标
"认可一条知识"不再等于"掌握这条知识"：认可只记录确认，掌握度只能由**实践证据**（复习反馈、真实使用）推进。17 次认可不得把一个 0 分节点推成"已内化"。

## 非目标
- 不新增数据库表/列（树状态是 JSON，本次只在节点里加 `confirm` 子对象）。
- 不做"实践验证对象"（证据产物、验收记录）——那需要 schema 与 ADR，见「后续」。
- 不改前端呈现（"已确认"标识属 T05 #24）。
- 不动自评（`apply_eval`）与 `recount()` 的伪统计，那是 P1，另开卡。

## 方案
1. `set_commitment` 不再按 `{yes:+4, partial:+1, no:-5}` 改 `mastery`。
2. 认可写入独立的 `node.confirm = {agree, count, yes, no, at}`，只做计数与时间。
3. 否认（`no`）保留 **-5**：它是负向证据，不会造成"没做过就算会"的虚高。
4. 掌握度推进仍由 `review()`（记得 +4 / 忘了 -3）与真实使用（`usedCount`）承担。
5. `due` 排期条件不变（`mastery < MASTERY_DEEP` 才排），但不再被认可刷满。

被否掉的方案：
- 「认可 +1 微增」：仍然是无实践推进，只是把阈值抬高，问题不变。
- 「认可改为权重投票，mastery = 加权」：需要重新定义 mastery 语义与全量迁移，超出本轮。

## 验收
- [ ] `test_agree_records_confirmation_without_touching_mastery`：认可后 mastery 不变，`confirm.count` 累加
- [ ] `test_seventeen_agreements_do_not_make_a_node_mastered`：17 次认可后 mastery=0、`usedCount=0`、复习排期仍在
- [ ] `test_practice_still_advances_mastery`：复习"记得"仍然 +4
- [ ] 否认仍然 -5（同第一条用例覆盖）
- [ ] `python -m pytest tests -q` 全绿（本次 124 passed）

## 依赖
无新增依赖：只用项目内已有的 `time`、`json` 与 `engine` 自身函数，
不引入新包，因此 `deps.allow.json` 不变，也不需要 `gate.py oss` 打分。

## 后续
- 实践验证需要独立对象（做了什么、产物、谁验收），涉及 schema 变更 → 先写 ADR 再动
- `confirm` 与 `commitment` 的关系要在契约 §4 更新
- 历史节点没有 `confirm` 字段，读取时按空处理，不做批量回填

## 变更记录

- 2026-12-01 初版：审计 P0-3 / Issue #32 的第一阶段
