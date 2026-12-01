# 建立 GitHub Issue 协作协议（幂等：重复跑不会重复建）
# 用法：pwsh -File tools/setup_github_protocol.ps1
# 前置：gh auth status 必须 exit 0（由人完成授权）
$ErrorActionPreference = 'Stop'
$repo = 'duanju9/yishi'

gh auth status *> $null
if ($LASTEXITCODE -ne 0) { Write-Error 'gh 未授权：请先运行 gh auth login'; exit 1 }

# ---------- 1) 标签 ----------
$labels = @(
  @{n='priority:P0'; c='b60205'; d='阻断验收'},
  @{n='priority:P1'; c='d93f0b'; d='本轮必须'},
  @{n='priority:P2'; c='fbca04'; d='可延后'},
  @{n='role:architecture'; c='5319e7'; d='共享契约、架构决策'},
  @{n='role:knowledge'; c='1d76db'; d='知识拆分'},
  @{n='role:memory'; c='0e8a16'; d='记忆归纳与召回'},
  @{n='role:collision'; c='b4a8ff'; d='认知碰撞'},
  @{n='role:frontend'; c='c2e0c6'; d='前端与调试台'},
  @{n='role:qa'; c='006b75'; d='独立测试（不由开发自签）'},
  @{n='status:blocked'; c='000000'; d='被依赖或外部条件阻塞'},
  @{n='status:ready'; c='ededed'; d='可被认领'},
  @{n='status:running'; c='0075ca'; d='进行中'},
  @{n='status:review'; c='0052cc'; d='待审'},
  @{n='status:human-check'; c='ff7619'; d='等待人确认，禁止自动通过'},
  @{n='status:done'; c='0e8a16'; d='已验收（需 QA 证据）'},
  @{n='sprint:12h-v0.1'; c='f9d0c4'; d='12 小时首版冲刺'}
)
foreach ($l in $labels) {
  gh label create $l.n --repo $repo --color $l.c --description $l.d --force *> $null
  if ($LASTEXITCODE -ne 0) { Write-Warning "label failed: $($l.n)" }
}
Write-Host "labels: $($labels.Count) 个已就位"

# ---------- 2) 任务卡 ----------
$issues = @(
  @{ title='[EPIC] 弈识 v0.1 真实认知闭环（12h 冲刺）'; labels='priority:P0,sprint:12h-v0.1,status:running';
     body=@'
## 目标
12 小时内交付可验收版本：真实视频 → 真实知识拆分 → 真实记忆写入/召回 → 首次认知碰撞 → 前端可见 → 独立测试通过。
不新写宏大平台；用 DSH 主控 + Worktree + Issue 调度（SuperAgent 已因 Windows POSIX 依赖止损，见 docs/superagent/01-SUPERAGENT-VERDICT.md）。

## 子任务
T00 审计 · T01 契约冻结 · T02 知识拆分 · T03 记忆 · T04 碰撞 · T05 前端/调试台 · T06 独立测试 · T07 集成验收

## 验收
- 无未处置 P0（假数据/数据丢失/隐私泄漏/核心闭环失败）
- H12 由产品负责人本人确认，不由 Agent 自签

## 约束
- SQLite 是唯一权威数据源；Markdown 是可移植投影
- 不虚构用户认知；证据不足允许返回零条
- PR 不自动合并
'@},
  @{ title='[T00] 真实源码与假数据审计'; labels='priority:P0,role:qa,status:running,sprint:12h-v0.1';
     body=@'
## 目标
对现有 7,081 行源码、SQLite、Specs、56 次提交做一次真实审计，产出带证据的 P0/P1/P2 清单，并隔离假数据。

## 范围
app/、tests/、data/、docs/、exp/、tools/；只读分析与报告，不改业务逻辑。

## 不允许修改
app/ 业务代码、数据库结构、公共 API 契约。

## 关联 Specs
docs/specs/ingest.md、docs/specs/recall.md、docs/specs/claim-merge.md

## 输入输出契约
输出 docs/audit/T00-SUMMARY.md：每条含 file:line、类型、严重度、证据、处置动作；测试状态只用 PASS/FAIL/BLOCKED/NOT_RUN。

## 验收测试
1) `python -m pytest tests -q` 基线必须记录（当前 98 passed / 5.82s）
2) 每条 P0 附可复现命令与退出码
3) 假数据能定位到具体行，不写"疑似"

## 真实数据要求
必须只读打开 data/yishi.db 抽样；禁止 mock 代替；禁止在报告里编造通过率。

## 交付物
docs/audit/T00-A-data.md、T00-B-cognition.md、T00-C-frontend.md、T00-SUMMARY.md

## 阻塞项
无（进行中）
'@},
  @{ title='[T01] 冻结共享契约与工程记忆'; labels='priority:P0,role:architecture,status:ready,sprint:12h-v0.1';
     body=@'
## 目标
把 SQLite 表结构与 API 返回结构固化成一份契约文档，任何 Worker 不得私改。

## 范围
docs/specs/contracts.md（新建）、docs/specs/、AGENTS.md 索引段、docs/adr/。

## 不允许修改
app/ 实现代码（本任务只冻结，不改实现）。

## 关联 Specs
docs/specs/_TEMPLATE.md、docs/specs/v0.7-knowledge-system.md、docs/decisions/KNOWLEDGE-SYSTEM-ADR.md

## 输入输出契约
契约文档必须逐字段列出：resources / segments / knowledge / evidence / events / relations / claim_variants 的字段、类型、可空、写入点；以及 /api/state、/api/recall、/api/reminders、/api/calendar.ics 的返回结构。

## 验收测试
1) 契约中每个字段都能在 app/store.py 建表 SQL 中找到
2) 契约中每个 API 字段都能在 app/server.py 找到返回点
3) 四类状态（收藏/确认/掌握/验证）在契约里分开列，不合并

## 真实数据要求
以 data/yishi.db 实际 schema 为准，不按记忆写。

## 交付物
docs/specs/contracts.md + AGENTS.md 索引更新 + 一份 ADR 记录"为什么 SQLite 权威、Markdown 投影"

## 阻塞项
无
'@},
  @{ title='[T02] 真实知识拆分：原子知识/主干/内核/适用条件/例外/证据'; labels='priority:P0,role:knowledge,status:ready,sprint:12h-v0.1';
     body=@'
## 目标
一条真实视频经拆分后，每个原子知识都能回溯到原始字幕行或 ASR 段的秒数，且主干/内核/适用条件/例外分开存储。

## 范围
app/pipeline/extract.py、chapters.py、llm.py、run.py；app/store.py 的 knowledge 写入路径（只读契约 T01 已冻结的部分）。

## 不允许修改
SQLite 表结构、/api/* 返回结构、其它角色目录。

## 关联 Specs
docs/specs/ingest.md、docs/specs/chapterize.md、docs/specs/v0.7-knowledge-system.md

## 输入输出契约
输入：resources.id + segments；输出：knowledge 行（statement/t/node_id/level/confidence）+ evidence 行。禁止无秒数的知识。

## 验收测试
1) 真实视频摄入后，抽 20 条 claim，100% 能在 segments 里找到 t 所在行
2) LLM 失败时返回零条而不是编造（抛错或空集，明确可观测）
3) 内核/适用条件/例外不全为 null 的比例记录下来

## 真实数据要求
必须用真实 B 站视频；禁止 fixture 冒充；禁止把规则兜底结果标成模型结论。

## 交付物
分支 + PR + 实跑记录（命令/退出码/耗时/commit）+ 抽样 20 条对照表

## 阻塞项
等待 T01 契约冻结
'@},
  @{ title='[T03] 记忆归纳、召回与 Markdown 记忆投影'; labels='priority:P1,role:memory,status:blocked,sprint:12h-v0.1';
     body=@'
## 目标
个人真实经历可写入、可归并、可追溯来源；Markdown 作为可移植投影，不与 SQLite 冲突。

## 范围
app/engine.py 的记忆/使用记录路径、app/store.py、导出逻辑；新增 Markdown 投影模块（若确无现成实现）。

## 不允许修改
SQLite 表结构（如需新增列，先改 T01 契约并走 architecture 审批）。

## 关联 Specs
docs/specs/commitment.md、docs/specs/recall.md、docs/research/A-memory-systems.md

## 输入输出契约
写入：用户真实经历（时间、场景、原文、来源）；读出：按语义召回 + 每条带来源与推导依据；投影：Markdown 单向导出，可重建但不可反向覆盖 SQLite。

## 验收测试
1) 空记忆时不生成任何个人经历（返回零条）
2) 写入一条真实经历后能召回，且能显示来源
3) 删除 Markdown 文件后 SQLite 数据不丢；Markdown 不构成第二事实源

## 真实数据要求
真实用户输入；禁止用 seed_*.json 冒充。

## 交付物
分支 + PR + 实跑记录 + Markdown 样例文件

## 阻塞项
等待 T01、T02
'@},
  @{ title='[T04] 认知碰撞：新旧知识/个人记忆/当前事务的机制碰撞与反例验证'; labels='priority:P1,role:collision,status:blocked,sprint:12h-v0.1';
     body=@'
## 目标
给定新知识，能找出与旧知识/个人记忆的冲突点与可迁移点，并给出反例验证，而不是只做字面相似。

## 范围
app/engine.py 的 relation/conflict 路径、app/pipeline/run.py 的冲突判定、必要的 prompt。

## 不允许修改
契约外字段、数据库结构、知识/记忆 Worker 的目录。

## 关联 Specs
docs/specs/claim-merge.md、docs/decisions/KNOWLEDGE-SYSTEM-ADR.md、docs/research/COMPOSITION-PLAN.md

## 输入输出契约
输出 relations 候选：src/dst/type/weight/why + 反例证据；每条候选必须有来源，不得只给结论。

## 验收测试
1) 用真实两派说法（如"底砂全部捞出" vs "铺火山石底沙"）能判出冲突而非无关
2) 每条碰撞结果带 why 与来源 id
3) 跨领域误报率有抽样记录，不宣称准确率

## 真实数据要求
真实知识库 + 真实个人记忆；禁止构造数据当结果。

## 交付物
分支 + PR + 对照记录（普通 LLM 同题 vs 弈识）

## 阻塞项
等待 T02、T03 接口联通
'@},
  @{ title='[T05] 真实数据前端与认知调试台'; labels='priority:P1,role:frontend,status:ready,sprint:12h-v0.1';
     body=@'
## 目标
前端只显示有来源的真实数据；无数据时显示空态而不是假分数；新增认知调试台可看一条知识的完整证据链。

## 范围
app/web/*、必要的只读 API（新增只读路由需走 T01 契约变更）。

## 不允许修改
后端业务逻辑、数据库、已有 API 返回语义。

## 关联 Specs
docs/specs/recall.md、docs/AUDIT.md（假数据判定）

## 输入输出契约
每个可见指标必须能追到 API 字段与来源表；六维分数在未评测时必须显示"未评测"且不画数值雷达。

## 验收测试
1) 空库启动：页面无任何编造分数/统计
2) 调试台能展示一条 claim 的：原文、秒数、来源视频、来源行、模型/规则版本
3) 前端不暴露本机绝对路径与用户名

## 真实数据要求
必须连真实 SQLite；禁止用写死的 JSON 假数据渲染。

## 交付物
分支 + PR + 三张真实截图（空态/有数据/调试台）

## 阻塞项
等待 T01 契约冻结（可先按现有 API 做空态）
'@},
  @{ title='[T06] 独立测试与真实算法对照实验'; labels='priority:P0,role:qa,status:ready,sprint:12h-v0.1';
     body=@'
## 目标
QA 独立签收，不由开发自证。覆盖空库启动、真实摄入、证据校验、重复归并、记忆写入、碰撞、导出、重启恢复、模型失败、隐私隔离、同题对照。

## 范围
tests/、tests/fixtures/（隔离）、docs/testlog/。

## 不允许修改
业务代码（发现缺陷开 Issue 给对应角色）。

## 关联 Specs
docs/specs/*.md 全部

## 输入输出契约
每条测试记录：命令、退出码、耗时、commit、证据路径、状态（PASS/FAIL/BLOCKED/NOT_RUN）。

## 验收测试
1) 11 项真实场景逐条有记录
2) 单元测试与真实模型测试分开统计，禁止 mock 冒充
3) P0 缺陷（假数据/数据丢失/隐私泄漏/闭环失败）必须阻断验收

## 真实数据要求
真实视频、真实模型、真实数据库；fixture 只用于回归，不用于"真实测试"。

## 交付物
docs/testlog/T06-*.md + 失败用例清单

## 阻塞项
无（可先跑基线）
'@},
  @{ title='[T07] 集成与人工验收（H12 节点）'; labels='priority:P0,role:architecture,status:blocked,sprint:12h-v0.1';
     body=@'
## 目标
把 T02–T06 合成一个可运行版本，交产品负责人本人验收。

## 范围
根目录启动脚本、README/USER-MANUAL、发布说明。

## 不允许修改
已冻结契约；如需变更走 ADR。

## 关联 Specs
docs/requirements/SRS-v0.7.md、docs/USER-MANUAL.md

## 输入输出契约
交付物：可运行版本 + 一键启动 + 验收清单 + 已知问题。

## 验收测试
1) 空机启动 → 摄入一条真实视频 → 看到真实时间戳知识 → 写入一条真实记忆 → 召回 → 碰撞 → 导出 Markdown → 重启后仍在
2) 全流程退出码 0，证据落盘
3) 无 P0 未处置

## 真实数据要求
产品负责人用自己的真实素材验收，不用演示数据。

## 交付物
发布说明 + 验收记录 + 回滚方式

## 阻塞项
等待 T02–T06
'@}
)

# ---------- 3) 幂等创建 ----------
$existing = gh issue list --repo $repo --state all --limit 200 --json number,title | ConvertFrom-Json
$titles = @{}
foreach ($e in $existing) { $titles[$e.title] = $e.number }

foreach ($i in $issues) {
  if ($titles.ContainsKey($i.title)) { Write-Host "skip #$($titles[$i.title]) $($i.title)"; continue }
  $tmp = Join-Path $env:TEMP ("issue-" + [guid]::NewGuid().ToString('N') + ".md")
  [System.IO.File]::WriteAllText($tmp, $i.body, (New-Object System.Text.UTF8Encoding($false)))
  $num = gh issue create --repo $repo --title $i.title --body-file $tmp --label $i.labels 2>&1 | Select-Object -Last 1
  Remove-Item $tmp -Force
  Write-Host "created $num"
}
Write-Host 'done'
