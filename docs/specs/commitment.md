# 认可 / 场景 / 复习（commitment） 规格

实现：`app/engine.py` 的 `layer_of`、`REVIEW_SCHEDULE`、`set_commitment`、`review`、`due_reminders`；
接口：`POST /api/commitment`、`POST /api/review`、`GET /api/reminders`（`app/server.py`）。

## 目标

用户能对一条知识表态（认可 / 部分认可 / 不认可）、绑定使用场景与时间预期，系统按两类知识各自的间隔排出复习；掌握度到 68（deep）后自动停止提醒。

## 非目标

- 不做主动推送：没有邮件、短信、系统通知、Web Push；回访入口只有页面顶部提醒条（`#due-bar`）与日历订阅（见 `calendar-export.md`）。主动推送在 ROADMAP #13，未实现。
- 不做社交比较、排行榜、连续打卡、学习时长。
- 不量化收益：不算「记住率提升」「节省多少时间」；掌握度只是 0–100 的内部排序 / 提醒分，不是绩效指标。
- 不做 SM-2 / FSRS 自适应难度：间隔是固定档位表，不按单卡历史动态调。
- 不做多用户 / 权限 / 时区：单机单一状态树，到期判定用本机本地日期 `today()`。
- 不让用户自配置间隔；参数改动走 spec 变更。
- 不做表态与复习历史的独立查询页；只写进 `state.events` 供时间线展示。

## 方案

### 表态与掌握度

- `agree ∈ {yes, partial, no}`；**认可不再改掌握度**，只写 `confirm` 计数；`no` 仍 `−5`（负向证据），clamp 到 `0–100`，随后同步 `layer`。见 ADR-001。
- 每次表态覆盖整条 `commitment`（`stage` 归 0、`at` 记时间），并写一条 `commit` 事件。
- `scenario` 截到 60 字，`when`（这周 / 这个月 / 说不好）截到 40 字，`note` 截到 120 字；`scenario` 会进提醒条与日历描述。
- 不认可（`no`）不排复习，但节点保留：可能只是这条知识不适合你。

### 两类知识为什么用不同间隔

- `practical`（马上用得上）：用不上立刻有代价，遗忘快、容错低 → 短间隔、多次：**1 / 3 / 7 / 15 / 30 天**，5 档。
- `curiosity`（想知道，暂时用不上）：忘了代价低，提醒太密会烦人 → 长间隔、少次：**7 / 30 / 90 天**，3 档。
- 档位表就是 `REVIEW_SCHEDULE`；`_next_due(stage, kind)` = 今天 + `plan[stage]` 天，`stage` 超出表长返回 `None`（本轮排期走完）。
- 历史：旧版固定 `REMIND_DAYS = [2, 9, 30]`（三次提醒）已删除，被 `REVIEW_SCHEDULE` 按知识类型分档取代。当前代码里没有 `REMIND_DAYS`。

### 复习推进

- 记得：`stage + 1`，掌握度 `+4`。
- 忘了：`stage = 0`，掌握度 `−3`，明天重来（`_next_due(0, kind)`）。
- 每档复习写入 `lastReview`，并写一条 `review` 事件。

### 内化判定（三处，同一阈值 68）

阈值与 `layer_of` 的 `deep` 边界一致（`≥ 68` = deep = 内化）：

1. `set_commitment`：`mastery < 68` 才排第一次复习；否则 `due = None`、`done = True`。
2. `review`：加分后 `mastery ≥ 68`，或档位走完，置 `due = None`、`done = True`。
3. `due_reminders` 与 `calendar_ics`：`mastery ≥ 68` 一律跳过，不再提醒、不再导出。

### 到期清单与接口

- `due_reminders`：有 `commitment`、`agree ≠ no`、未 `done`、未内化、`due ≤ 今天`；按 `due` 升序；字段 `nodeId / title / kind / kindLabel / scenario / due / stage / essence`。
- 页面只渲染前 3 条，点「记得 / 忘了」直接调 `/api/review`。
- 接口语义（已上线，不改）：
  - `POST /api/commitment` → `{ok, node, due, msg}`；未知节点 → `{ok: false, error}`，HTTP 200。
  - `POST /api/review` → `{ok, node, msg}`；未排过复习的节点 → `{ok: false, error}`。
  - `GET /api/reminders` → `{due: [...]}`。

### 选型与被否

- 选：两类固定档位表 + 二元反馈（记得 / 忘了）。实现约 30 行，无依赖，行为可被测试钉住。
- 否：SM-2 / Anki 式 ease factor。需要 0–5 评分与每卡参数，交互成本高；本项目只有二元反馈，算不出难度因子。
- 否：单一固定间隔。会把「想知道」的内容按「马上要用」的节奏提醒，变成噪声。
- 否：只靠日历提醒。移动端点开才看得到，冷启动没有回访入口。
- 否：系统通知 / 推送。需要平台权限与后台常驻，超出纯标准库本地服务的边界。
- 无第三方选型，未跑 `gate.py oss`。

### 已知问题

- 档位走完但 `mastery < 68` 时也会置 `done` 并提示「这条内化了」，文案与实际原因（排期走完）不符。
- 重复点「记下来」会把 `stage` 重置为 0，已有复习进度丢失。
- 掌握度阈值散在多处（40 / 45 / 50 / 55 / 68 / 75 / 80），本文件只把 68 定义为内化边界，其余是检索与统计用的局部阈值。

## 验收

- [ ] `test_layer_thresholds`：`layer_of` 在 50 与 68 两个边界正确分档。
- [ ] `test_practical_first_review_is_tomorrow`：practical 首次复习 `due` 非空、`stage = 0`、`kind = "practical"`、场景原样保存。
- [ ] `test_curiosity_first_review_is_far_away`：curiosity 的首次 `due` 晚于 practical。
- [ ] `test_disagree_means_no_review`：`agree = "no"` → `due = None`、`done = True`。
- [ ] `test_agree_records_confirmation_without_touching_mastery`：10 → 10（认可）、10 → 5（不认可）。
- [ ] `test_remember_moves_to_next_stage`：记得 → `stage = 1`、掌握度 +4。
- [ ] `test_forget_resets_to_stage_zero`：忘了 → `stage = 0` 且重新有 `due`。
- [ ] `test_internalized_stops_reminding`：66 加 4 到 70 后 `done = True`、`due = None`。
- [ ] `test_due_reminders_only_returns_today_or_past`：到期 = 今天进清单，`2999-01-01` 不进。
- [ ] `test_due_reminders_skips_deep_nodes`：`mastery = 80` 即使到期也不返回。
- [ ] `test_reminders_shape`：`GET /api/reminders` 的 `due` 是数组，元素含 `nodeId / title / kind`。
- [ ] `test_commitment_rejects_unknown_node`、`test_review_rejects_uncommitted_node`：未知节点返回 `ok = false`（HTTP 200）。
- [ ] `REVIEW_SCHEDULE` 恰为 `{"practical": [1, 3, 7, 15, 30], "curiosity": [7, 30, 90]}`。

## 依赖

无新增依赖（纯标准库）。

- 排期与状态：`time`、`math`、`collections` 等标准库模块。
- 状态持久化：`app/store.py` 使用标准库 `sqlite3`（`kv` 表存整棵状态树）；SQLite 不可用时回落 `data/state.json`。
- 无第三方包、无网络调用；`deps.allow.json` 不变。

## 变更记录

- 2026-11-30 补写历史功能 spec（原实现无 spec）
