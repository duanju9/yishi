# 02 · 现有 Issue 盘点与去重结论

> 数据来源：2026-12-01 21:16 未认证 GitHub API 实测（`/issues?state=all`，20 条，全部 open；`/labels` 只有 10 个默认标签；`/pulls` 为空）。
> 结论：**不按 T00–T07 建 8 张新卡**。T02/T03/T04 已有 11 个对应 Issue，重复建卡会制造两套事实源。

## 一、现状

| 项 | 实测 |
|---|---|
| 开放 Issue | 20 条（#1–#20），全部 open，**全部无标签** |
| 现有标签 | 只有 GitHub 默认 10 个（bug / enhancement / …），无 priority/role/status |
| PR | 0 条（仓库另有 4 条 `agent/*` 分支未开 PR） |
| 标题里的优先级 | 手写在标题里（`[P0]`/`[P1]`/`[P2]`），不能筛选，不能统计 |

## 二、T00–T07 → 现有 Issue 映射

| 任务 | 承载 | 说明 |
|---|---|---|
| T00 审计 | **新建** | 本轮已产出 `docs/audit/`，分支 `agent/t00-audit` |
| T01 契约冻结 | **新建** | 已产出 `docs/contracts.md`，分支 `agent/t01-contracts` |
| T02 真实知识拆分 | #12 通用/特化、#15 体系主干落库、#10 证据类型、#6 OCR、#5 文章/PDF | 5 个已有卡覆盖拆分要素 |
| T03 记忆归纳/召回/Markdown | **#7（P0 导出 Markdown）**、**#1（P0 回溯归并 232 条）**、#4 检索排序、#13 主动推送、#14 摄入复习 | #7 与 #1 已是 P0 |
| T04 认知碰撞 | #2 topic 聚合、#3 跨 UP 多来源、#17 事件分析 | 碰撞的落地位置 |
| T05 前端/调试台 | **新建** | 现有 #8 人物视图、#9 时间轴是应用层，不覆盖调试台 |
| T06 独立测试 | **新建** | 无对应卡 |
| T07 集成验收 | **新建** | 无对应卡 |

**所以新建 6 张**（Epic + T00 + T01 + T05 + T06 + T07），其余靠标签挂到 #1–#20 上。

## 三、标签落位（授权后由脚本执行）

| Issue | 标题要点 | 要加的标签 |
|---|---|---|
| #1 | 回溯归并 232 条历史 claim | priority:P0, role:knowledge, status:ready, sprint:12h-v0.1 |
| #2 | topic 聚合：两派做法挂两个节点 | priority:P1, role:knowledge, status:ready |
| #3 | 跨 UP 多来源验证（support=2 是同 UP 两遍） | priority:P1, role:qa, status:ready |
| #4 | 检索排序接入质量分 | priority:P1, role:memory, status:ready |
| #5 | 文章 / PDF 接入 | priority:P2, role:knowledge, status:ready |
| #6 | 关键帧 OCR | priority:P2, role:knowledge, status:ready |
| #7 | **导出 Markdown（P0）** | priority:P0, role:memory, status:ready, sprint:12h-v0.1 |
| #8 | 人物视图 | priority:P1, role:frontend, status:ready |
| #9 | 时间轴 | priority:P2, role:frontend, status:ready |
| #10 | 证据类型：案例/数据/结论 | priority:P2, role:knowledge, status:ready |
| #11 | 平台适配层 | priority:P1, role:architecture, status:ready |
| #12 | 通用底层 vs 特化场景 | priority:P1, role:knowledge, status:ready, sprint:12h-v0.1 |
| #13 | 主动推送 / 今天该复习 | priority:P1, role:memory, status:ready |
| #14 | 摄入时顺手复习 | priority:P1, role:memory, status:ready |
| #15 | 体系 / 主干落库并进入检索 | priority:P2, role:knowledge, status:ready |
| #16 | 枝名生成收紧 | priority:P2, role:knowledge, status:ready |
| #17 | 事件分析推演影响链 | priority:P1, role:collision, status:ready |
| #18 | 写作：热点 + 我的视角 | priority:P1, role:frontend, status:ready |
| #19 | 老师形态 L0–L5 | priority:P1, role:architecture, status:ready |
| #20 | 对标博主 → 成长路径 | priority:P1, role:architecture, status:ready |

脚本：`tools/setup_github_protocol.ps1`（幂等；`gh issue edit --add-label` 重复执行不会重复加）。

## 四、需要用户拍板的一件事

#7「导出 Markdown」是 **P0**，但它和 T03 的「Markdown 作为可移植投影」是同一件事的两种说法：

- 若按 #7 做：Markdown 是**用户导出功能**（产物给 Obsidian 看）。
- 若按 T03 做：Markdown 是**记忆投影**（系统内部可重建视图）。

契约 C6/§1 已写明「Markdown 单向投影，不得作为运行时判据」。**建议 #7 按"导出"实现，不参与运行时判定**，避免又长出一套事实源。这条需要确认后才动 #7 的代码。
