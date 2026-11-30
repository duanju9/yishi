# 日历导出（calendar-export） 规格

实现：`app/engine.py` 的 `calendar_ics`；接口 `GET /api/calendar.ics`（`app/server.py`）。

## 目标

把当前所有待复习项导出成一份标准 iCalendar（RFC 5545），每个到期项一个全天 `VEVENT`，手机日历可通过 URL 订阅。

## 非目标

- 不做主动推送：没有邮件、短信、系统通知、Web Push；日历订阅是唯一的外部触达。主动推送见 ROADMAP #13。
- 不做双向同步：在日历里勾掉事件不会回写 `mastery` / `stage` / `done`，真相仍在 `state`。
- 不做重复规则（`RRULE`）展开：只导出「当前这一档」的到期日，不把 1/3/7/15/30 全排出来。
- 不做时区与定时提醒：全天事件只给日期，不写 `VTIMEZONE`；提醒偏移固定。
- 不做筛选、单条导出、历史导出、已完成导出；每次请求全量重建。
- 不做认证 / token：服务本身是本地（或局域网）无认证服务，ics 同权限。
- 不承担页面内的「今天该复习」清单（由 `/api/reminders` 提供，见 `commitment.md`）。

## 方案

### 生成

纯字符串拼装，CRLF 连接、CRLF 结尾：

- 日历头：`BEGIN:VCALENDAR`、`VERSION:2.0`、`PRODID:-//YISHI//knowledge review//CN`、`CALSCALE:GREGORIAN`、`X-WR-CALNAME:弈识 · 该复习了`。
- 每个事件：`UID:{node.id}@yishi.local`、`DTSTAMP`（UTC）、`DTSTART;VALUE=DATE:YYYYMMDD`、`SUMMARY:复习：{标题 ≤20 字}`、`DESCRIPTION`（类型 + `\n场景：` + `\n要点：`）、`VALARM`（`TRIGGER:-PT2H`、`ACTION:DISPLAY`）。
- 过滤：无 `commitment`、`done`、`agree = no`、`mastery ≥ 68`、`due` 不是 8 位日期的一律跳过——与 `due_reminders` 保持一致。
- 订阅语义：同一 URL 每次全量重建；`UID` 固定到节点，改期后客户端更新同一条事件而不是新增；`DTSTAMP` 每次刷新。
- HTTP：200，`Content-Type: text/calendar; charset=utf-8`，`Content-Disposition: inline; filename="yishi.ics"`，`Cache-Control: no-store`，带 `Content-Length`。

### 已知限制（当前实现）

- 未做 RFC 5545 的 75 字节折行；标题 / 要点较长时部分客户端可能解析异常。
- `SUMMARY` / `DESCRIPTION` 未转义逗号、分号、反斜杠。
- 全天事件的 `TRIGGER:-PT2H` 相对 00:00 计算，多数客户端会在**前一天 22:00** 弹提醒，与「当天早上」的直觉不一致。
- 已过期未复习的项保留原到期日，不自动顺延到今天。
- 同一节点只导出一次，不体现已复习的档位历史。

### 选型与被否

- 选：手写 `.ics`（约 30 行）。格式简单、无依赖、结果可断言。
- 否：`icalendar`（BSD）/ `vobject`（Apache）。能力完整，但为一个 30 行的格式引入新依赖，还要过 `gate.py deps`、维护版本升级，收益不成比例。
- 否：Google Calendar / CalDAV API。需要 OAuth、账号与联网，违背本地离线定位。
- 否：CSV / JSON 导出。手机日历不能订阅，需手动导入且不会随复习进度更新。
- 否：邮件 / 短信提醒。依赖 SMTP 或第三方网关，见 #13。
- 无第三方选型，未跑 `gate.py oss`。

## 验收

- [ ] `test_calendar_has_event_for_active_review`：有活跃复习时 `BEGIN:VCALENDAR` 存在、`BEGIN:VEVENT` ≥ 1，描述里带场景。
- [ ] `test_calendar_empty_when_internalized`：`mastery = 90` 时输出里没有 `BEGIN:VEVENT`。
- [ ] `test_calendar_serves_ics`：`GET /api/calendar.ics` 返回 200、`Content-Type` 含 `text/calendar`、正文以 `BEGIN:VCALENDAR` 开头。
- [ ] 每个活跃 `commitment` 恰好一个 `VEVENT`，重复请求 `UID` 不变。
- [ ] `DTSTART` 为 `VALUE=DATE:YYYYMMDD` 的 8 位日期；正文以 `END:VCALENDAR` 结尾，行分隔为 CRLF。
- [ ] `agree = no` / `done` / `mastery ≥ 68` 的节点不出现（与 `due_reminders` 过滤一致）。

## 依赖

无新增依赖（纯标准库）。

- 时间格式化：`time`（`%Y%m%dT%H%M%SZ`、`%Y%m%d`）。
- 状态读取：`app/store.py` 使用标准库 `sqlite3`（`kv` 表存整棵状态树）；SQLite 不可用时回落 `data/state.json`。
- 无第三方包、无网络调用；`deps.allow.json` 不变。

## 变更记录

- 2026-11-30 补写历史功能 spec（原实现无 spec）
