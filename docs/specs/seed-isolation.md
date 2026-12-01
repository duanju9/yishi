# 种子数据隔离（seed isolation）

## 目标
用户第一次打开弈识时，知识树里**没有任何别人的经历**：示例数据默认不加载；若要加载，必须显式开启，并且不再携带"用过几次、哪天用过、掌握多少"这类个人行为记录。

## 非目标
- 不删除 `data/seed_life.json` / `data/seed_visual.json`（保留为 fixture 与演示素材）。
- 不改前端渲染（"示例"标签属于 T05 #24）。
- 不改数据库 schema。
- 不迁移、不清洗已有库里的历史节点，只做**可识别标记**。

## 方案
1. `_load_seed_files()` 默认返回空集；只有环境变量 `YISHI_LOAD_DEMO_SEED=1` 时才读 `seed_*.json`。
2. 开启演示时，逐节点把 `usedCount` 归零、`lastUsed` 置 `None`、打 `demo: true`
   —— 示例可以有内容，但不能有"用户用过"的伪造历史。
3. `load_state()` 读到已存在的树时，按种子 id 集合给节点打 `demo: true`，
   让已经被污染的 41 个历史节点变成**可区分**的，而不是直接删除。
4. 保留 `_read_seed_files()` 作为纯读取函数，供 id 集合与演示模式共用。

被否掉的方案：
- 「直接删 seed 文件」：会让演示与测试失去素材，且违反"真实数据不明先隔离不删除"。
- 「按 mastery 阈值清零」：阈值是拍脑袋的，`mastery<50` 清零会把示例里本来想展示的分层也抹平。

## 验收
- [ ] `test_default_build_has_no_seed_nodes`：默认环境下 `build_initial()` 节点数为 0
- [ ] `test_demo_seed_resets_personal_history`：开启后 41 个节点，`usedCount` 全 0、`lastUsed` 全 None、`demo` 全 True
- [ ] `test_existing_seed_nodes_are_marked_demo`：`_mark_demo()` 只标记种子 id，不动其它节点
- [ ] `python -m pytest tests -q` 全绿

## 依赖
无新增依赖（`os`、`glob`、`json` 均为标准库）。

## 变更记录

- 2026-12-01 初版：对应 T00 审计 P0-2 / Issue #31
