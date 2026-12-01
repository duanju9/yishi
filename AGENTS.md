# AGENTS.md · 弈识项目的硬约束

这份文件不是建议，是**闸门**。任何一次改动都要过这五道，过不去就停，不许"先做了再说"。

违反记录与例外必须写进 `docs/AUDIT.md`，不许口头豁免。

---

## 零、开工前：先调研，再规划

**任何非平凡改动（涉及新依赖、新模块、新数据层）必须先分派子 agent 做调研。**

```
规划 → 子agent A：查同类开源实现（有现成的吗？什么许可？多少星？最近活跃吗？）
     → 子agent B：查这类问题的主流方案与坑（至少 2 条不同路线）
     → 汇总成对比表（成本 / 维护性 / 适配度）
     → 选出"最优路线"，写进 spec
```

**不许**：凭印象说"这个没有开源方案"，然后自己写。
**不许**：只查一个方案就下结论。

---

## 一、禁止「直接给需求就生成」

任何开发任务，必须前置两件事，缺一即阻断：

1. **开源检索**：同类能力有没有现成的（见第零条与「优先开源」）
2. **spec 评审**：`docs/specs/<slug>.md` 必须存在且包含五段

```markdown
## 目标       一句话，可验收
## 非目标     明确不做什么（防止范围膨胀）
## 方案       选型结论 + 被否掉的方案 + 否掉的理由
## 验收       可判定的检查项（不是"体验更好"）
## 依赖       新增的包/服务，逐个写理由与许可证
```

没有 spec 的改动，`tools/gate.py spec <slug>` 直接返回非零。

---

## 二、模型无权选择依赖

依赖在**调研阶段锁定**，写进 `deps.allow.json`。

```json
{ "funasr":   { "why": "本地中文 ASR，替代云端接口", "license": "MIT", "since": "v0.3" },
  "imageio-ffmpeg": { "why": "自带 ffmpeg 二进制，免装系统依赖", "license": "BSD-2", "since": "v0.2" } }
```

`tools/gate.py deps` 会扫 `app/` 与 `tools/` 里所有 `import`：

- 标准库 → 放行
- 项目内模块 → 放行
- 白名单内 → 放行
- **其余的包 → 判定违规，退出码非零**

想加新包，先改 `deps.allow.json` 并在 spec 的「依赖」段写理由。**代码里 import 一个没登记的包，就是违规。**

---

## 三、Flash 是实现器，不是架构师

执行模型（Flash 档）的权限边界：

- ✅ 按 spec 实现、修 bug、补测试、写文档
- ❌ 变更数据模型结构（如加表、改主键、改层级）
- ❌ 变更对外接口语义（如 `/api/*` 的返回结构）
- ❌ 替换已选定的依赖
- ❌ 在实现过程中"顺手重构"

提示词必须包含：**"你是实现器。规格之外的改动一律先停下来问。"**

需要改结构 → 回到第一条，改 spec，重新走选型校验。

---

## 四、测试是不可跳过的门禁

- 没有测试覆盖的改动，**不许提交**
- 修 bug 只允许围绕报错改，**不许"顺手把这一块重构了"**
- 每次修完必须能说清楚：**哪条测试从红变绿**

测试放 `tests/`，`python -m pytest tests -q` 必须全绿。

> 本项目真实教训：`vision.probe` 把逐帧运动截断到 4000 帧，
> 391 秒的视频只覆盖了前 133 秒，后半段数据全是空的。
> 这个 bug 一直藏着，直到做"演示段成章"时才炸出来。
> **一条"长视频 motion 覆盖全片"的测试就能提前抓到它。**

---

## 五、需求变更不走自由对话

变更必须落成三件事，缺一不可：

1. 更新 spec（改哪一段、为什么）
2. 重新跑一遍选型校验（`gate.py oss` / `gate.py deps`）
3. 记录变更理由（`docs/specs/<slug>.md` 末尾的「变更记录」）

**不许**在对话里说一句"改一下"就直接改逻辑。
口头需求先转成 spec 差异，再动手。

---

## 六、「优先开源」的判定策略

按顺序判定，前一条成立就不往下走：

| 顺序 | 优先级 | 判定条件 |
|---|---|---|
| 1 | 内部公共组件 | 已有、已维护、已适配本项目规范 |
| 2 | 成熟开源库 | 活跃 + 在维护 + 许可证合规 + 性能匹配 |
| 3 | **薄封装开源** | 开源能力够用 → 只写胶水/适配器/转换层，业务逻辑下沉到开源 |
| 4 | 自研 | **仅当**：许可证不合规 / 稳定性差 / 不满足性能或安全约束 / 没有同类实现；**且必须登记理由** |

### 自动打分

```bash
python tools/gate.py oss owner/repo --purpose "视频抽帧与切点检测"
```

输出建议：`直接用` / `薄封装` / `自研需登记`，附评分明细。

评分维度：
- **活跃度**（最近提交、最近 release）40%
- **采用度**（stars 取对数）25%
- **维护性**（未解决 issue 比例、是否归档）20%
- **许可证**（MIT/Apache/BSD 满分；GPL 记 0 并要求人工确认）15%

---

## 七、执行方式

```bash
python tools/gate.py deps          # 依赖白名单检查（提交前必跑）
python tools/gate.py spec <slug>   # 检查 spec 是否存在且完整
python tools/gate.py oss <repo>    # 选型打分
python -m pytest tests -q          # 测试门禁
```

四条全过 = 允许提交。

---

## 八、工程记忆入口（Worker 开工必读、收工必更新）

| 内容 | 唯一事实源 |
|---|---|
| 产品核心与硬约束 | 本文件 + `docs/requirements/SRS-v0.7.md` |
| 系统架构 | `docs/ARCHITECTURE-v0.7.md`、`docs/DESIGN.md` |
| 共享契约（冻结） | `docs/contracts.md`：8 张表 / 24 条路由 / 12 条不变量 |
| 知识拆分协议 | `docs/specs/ingest.md`、`docs/specs/v0.7-knowledge-system.md` |
| 记忆归纳协议 | `docs/specs/commitment.md`、`docs/specs/recall.md` |
| 认知碰撞协议 | `docs/specs/claim-merge.md` |
| 数据真实性规范 | `docs/audit/T00-SUMMARY.md` |
| 独立测试标准 | `docs/specs/evidence-gate.md` + `tests/` |
| 架构决策历史 | `docs/decisions/KNOWLEDGE-SYSTEM-ADR.md`、`docs/adr/` |
| 失败案例与否决方案 | `docs/AUDIT.md`、`docs/superagent/01-SUPERAGENT-VERDICT.md` |
| 当前进度 | `PROGRESS.md` |
| 用户验收反馈 | Issue 的 `status:human-check` 评论（不是对话记录） |
| Agent 交接记录 | 本文件第九节 + Issue 评论 |

- **Worker 启动**：先读本表中属于自己角色的文件，再动手。
- **Worker 结束**：更新自己负责范围内的记忆，写实际 commit、测试状态（`PASS`/`FAIL`/`BLOCKED`/`NOT_RUN`）、未解决问题。
- 未经验证的能力不得标完成；标签不能代替测试结果。

## 九、环境事实（踩过的坑，别再踩）

| 事实 | 做法 |
|---|---|
| PATH 上的 `python` 是 WindowsApps 空壳 | 用 bundled：`C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe` |
| `pnpm` 不在 PATH | 用 `~\.local\bin\pnpm.cmd` |
| `gh` 已装但未授权 | 未 auth 前 GitHub API 403；授权只能由用户本人完成 |
| 子 agent 写中文文件 | 必须用 `write` 工具或显式 UTF-8 并回读校验（PowerShell 默认编码曾把整份 24KB 文档写成问号，整份作废） |
| SuperAgent | Windows 上不可用，不要重试：`docs/superagent/01-SUPERAGENT-VERDICT.md` |
| 提交门禁 | pre-commit 跑 deps + pytest + spec；`docs/specs/` 只放五段齐全的功能 spec，契约类文档放 `docs/` |

## 十、Issue / PR 协议

- 任务卡模板：`.github/ISSUE_TEMPLATE/task.yml`；建卡脚本 `tools/setup_github_protocol.ps1`（幂等，按标题跳过）。
- 标签：`priority:P0/P1/P2`、`role:architecture|knowledge|memory|collision|frontend|qa`、`status:blocked|ready|running|review|human-check|done`、`sprint:12h-v0.1`。
- 每个任务一个分支（`agent/<task>`）+ 一个 PR；PR 必须关联 Issue 编号。
- PR 创建 ≠ 任务完成；禁止自动合并；待人工确认进 `status:human-check`。
- 一个任务一个主责角色；跨角色协作写进「依赖 Issue」；共享契约变更只能由 architecture 角色发起。
