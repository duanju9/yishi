# 建立 GitHub Issue 协作协议（幂等：重复跑不会重复建）
# 用法：pwsh -File tools/setup_github_protocol.ps1
# 前置：gh auth status 必须 exit 0（由人完成授权）
#
# 去重结论（2026-12-01 实测 API，仓库已有 20 个开放 Issue）：
#   T02 知识拆分  → #12 通用/特化、#15 体系主干、#10 证据类型、#6 OCR、#5 文章PDF
#   T03 记忆/召回 → #7 (P0) 导出 Markdown、#1 (P0) 回溯归并、#4 检索排序、#13 推送、#14 摄入复习
#   T04 认知碰撞  → #2 topic 聚合、#3 跨UP多来源、#17 事件分析
# 因此本脚本只新建 Epic + T00/T01/T05/T06/T07，其余用标签挂到已有 Issue 上，不重复创建。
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
}
Write-Host "labels: $($labels.Count) 个已就位"

# ---------- 2) 已有 Issue 打标签（去重，不新建） ----------
# 编号由 GitHub 实际生成，这里只按实测编号挂标签；找不到就跳过，不报错中断。
$existing = @{
  1  = 'priority:P0,role:knowledge,status:ready,sprint:12h-v0.1'   # 回溯归并 232 条历史 claim
  2  = 'priority:P1,role:knowledge,status:ready'                    # topic 聚合
  3  = 'priority:P1,role:qa,status:ready'                           # 跨 UP 多来源验证
  4  = 'priority:P1,role:memory,status:ready'                       # 检索排序接入质量分
  5  = 'priority:P2,role:knowledge,status:ready'                    # 文章/PDF 接入
  6  = 'priority:P2,role:knowledge,status:ready'                    # 关键帧 OCR
  7  = 'priority:P0,role:memory,status:ready,sprint:12h-v0.1'       # 导出 Markdown
  8  = 'priority:P1,role:frontend,status:ready'                     # 人物视图
  9  = 'priority:P2,role:frontend,status:ready'                     # 时间轴
  10 = 'priority:P2,role:knowledge,status:ready'                    # 证据类型
  11 = 'priority:P1,role:architecture,status:ready'                 # 平台适配层
  12 = 'priority:P1,role:knowledge,status:ready,sprint:12h-v0.1'    # 通用底层 vs 特化场景
  13 = 'priority:P1,role:memory,status:ready'                       # 主动推送
  14 = 'priority:P1,role:memory,status:ready'                       # 摄入时顺手复习
  15 = 'priority:P2,role:knowledge,status:ready'                    # 体系/主干落库
  16 = 'priority:P2,role:knowledge,status:ready'                    # 枝名生成
  17 = 'priority:P1,role:collision,status:ready'                    # 事件分析
  18 = 'priority:P1,role:frontend,status:ready'                     # 写作
  19 = 'priority:P1,role:architecture,status:ready'                 # 老师形态
  20 = 'priority:P1,role:architecture,status:ready'                 # 对标博主
}
foreach ($n in $existing.Keys | Sort-Object) {
  gh issue edit $n --repo $repo --add-label $existing[$n] *> $null
  if ($LASTEXITCODE -ne 0) { Write-Warning "issue #$n 打标签失败（可能已删除）" }
}
Write-Host "已有 Issue 标签：$($existing.Count) 个已尝试"

# ---------- 3) 只建没有对应任务的卡 ----------
$issues = @(
  @{ title='[EPIC] 弈识 v0.1 真实认知闭环（12h 冲刺）'; labels='priority:P0,sprint:12h-v0.1,status:running';
     body=@'
## 目标
12 小时内交付可验收版本：真实视频 → 真实知识拆分 → 真实记忆写入/召回 → 首次认知碰撞 → 前端可见 → 独立测试通过。
不新写宏大平台：用 DSH 主控 + Worktree + Issue 调度（SuperAgent 已因 Windows POSIX 依赖止损，见 docs/superagent/01-SUPERAGENT-VERDICT.md）。

## 任务映射（不重复建卡）
| 任务 | 承载 Issue |
|---|---|
| T00 审计 | 本冲刺新建（报告已产出：docs/audit/T00-SUMMARY.md） |
| T01 契约冻结 | 本冲刺新建（已产出 docs/contracts.md） |
| T02 真实知识拆分 | #12、#15、#10、#6、#5 |
| T03 记忆归纳/召回/Markdown | #7(P0)、#1(P0)、#4、#13、#14 |
| T04 认知碰撞 | #2、#3、#17 |
| T05 前端与调试台 | 本冲刺新建 |
| T06 独立测试 | 本冲刺新建 |
| T07 集成验收 | 本冲刺新建 |

## 验收
- 无未处置 P0（假数据/数据丢失/隐私泄漏/核心闭环失败）
- H12 由产品负责人本人确认，不由 Agent 自签

## 约束
SQLite 唯一权威源；Markdown 单向投影；不虚构用户认知；证据不足允许返回零条；PR 不自动合并。
'@},
  @{ title='[T00] 真实源码与假数据审计'; labels='priority:P0,role:qa,status:review,sprint:12h-v0.1';
     body=@'
## 目标
对 7,081 行源码、SQLite、Specs、56 次提交做真实审计，产出带证据的 P0/P1/P2 并隔离假数据。

## 范围
app/、tests/、data/、docs/、exp/；只读分析与报告。

## 不允许修改
app/ 业务代码、数据库结构、公共 API 契约。

## 验收测试
- [ ] `python -m pytest tests -q` 基线记录（98 passed / 5.82s）
- [ ] 每条 P0 附 file:line 与可复现命令
- [ ] 假数据能定位到具体行，不写"疑似"

## 交付物
docs/audit/T00-A-data.md、T00-B-cognition.md、T00-C-frontend.md、T00-SUMMARY.md

## 状态
已完成，分支 `agent/t00-audit`，待 PR。P0 共 5 条。
'@},
  @{ title='[T01] 冻结共享契约与工程记忆'; labels='priority:P0,role:architecture,status:review,sprint:12h-v0.1';
     body=@'
## 目标
把 SQLite 表结构与 API 返回结构固化为共享契约，任何 Worker 不得私改。

## 范围
docs/contracts.md、AGENTS.md 索引段、docs/adr/。

## 不允许修改
app/ 实现代码（本任务只冻结）。

## 验收测试
- [ ] 契约每个字段能在 app/store.py 建表 SQL 找到
- [ ] 契约每个 API 字段能在 app/server.py 找到返回点
- [ ] 四类状态（收藏/确认/掌握/验证）分开列，不合并

## 交付物
docs/contracts.md（8 表 / 24 路由 / 12 不变量）+ AGENTS.md 第八至十节

## 状态
已完成，分支 `agent/t01-contracts`，待 PR。最严重冲突：掌握度无单一事实源。
'@},
  @{ title='[T05] 真实数据前端与认知调试台'; labels='priority:P1,role:frontend,status:ready,sprint:12h-v0.1';
     body=@'
## 目标
前端只显示有来源的真实数据；无数据时显示空态；新增调试台可看一条知识的完整证据链。

## 范围
app/web/*、必要的只读 API（新增只读路由需走契约变更）。

## 不允许修改
后端业务逻辑、数据库、已有 API 返回语义。

## 验收测试
- [ ] 空库启动无任何编造分数/统计（六维未评测时不画数值雷达）
- [ ] 调试台展示一条 claim 的原文、秒数、来源视频、来源行、分析器身份
- [ ] 前端不暴露本机绝对路径与用户名

## 交付物
分支 + PR + 三张真实截图（空态/有数据/调试台）

## 阻塞项
无（可按现有 API 先做空态）
'@},
  @{ title='[T06] 独立测试与真实算法对照实验'; labels='priority:P0,role:qa,status:ready,sprint:12h-v0.1';
     body=@'
## 目标
QA 独立签收。覆盖空库启动、真实摄入、证据校验、重复归并、记忆写入、碰撞、导出、重启恢复、模型失败、隐私隔离、同题对照。

## 范围
tests/、tests/fixtures/、docs/testlog/。

## 不允许修改
业务代码（发现缺陷开 Issue 给对应角色）。

## 输入输出契约
每条记录：命令、退出码、耗时、commit、证据路径、状态（PASS/FAIL/BLOCKED/NOT_RUN）。

## 验收测试
- [ ] 11 项真实场景逐条有记录
- [ ] 单元测试与真实模型测试分开统计，禁止 mock 冒充
- [ ] P0 缺陷必须阻断验收

## 交付物
docs/testlog/T06-*.md + 失败用例清单
'@},
  @{ title='[T07] 集成与人工验收（H12）'; labels='priority:P0,role:architecture,status:blocked,sprint:12h-v0.1';
     body=@'
## 目标
把 T02–T06 合成一个可运行版本，交产品负责人本人验收。

## 范围
启动脚本、README/USER-MANUAL、发布说明。

## 不允许修改
已冻结契约；如需变更走 ADR。

## 验收测试
- [ ] 空机启动 → 真实视频 → 真实时间戳知识 → 真实记忆 → 召回 → 碰撞 → 导出 Markdown → 重启后仍在
- [ ] 全流程退出码 0，证据落盘
- [ ] 无 P0 未处置

## 交付物
发布说明 + 验收记录 + 回滚方式

## 阻塞项
等待 T02–T06
'@}
)

$existingTitles = gh issue list --repo $repo --state all --limit 200 --json number,title | ConvertFrom-Json
$byTitle = @{}
foreach ($e in $existingTitles) { $byTitle[$e.title] = $e.number }

foreach ($i in $issues) {
  if ($byTitle.ContainsKey($i.title)) { Write-Host "skip #$($byTitle[$i.title]) $($i.title)"; continue }
  $tmp = Join-Path $env:TEMP ("issue-" + [guid]::NewGuid().ToString('N') + ".md")
  [System.IO.File]::WriteAllText($tmp, $i.body, (New-Object System.Text.UTF8Encoding($false)))
  $num = gh issue create --repo $repo --title $i.title --body-file $tmp --label $i.labels 2>&1 | Select-Object -Last 1
  Remove-Item $tmp -Force
  Write-Host "created $num"
}
Write-Host 'done'
