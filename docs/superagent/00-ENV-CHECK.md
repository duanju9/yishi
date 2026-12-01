# 00 · 环境检查与最小安装配置方案

> 执行时间：2026-12-01 20:40–21:05 (+08:00)
> 执行人：lead（DSH 主控 Session）
> 结论先行：**SuperAgent 上游可装，但本机缺 3 个硬前置（gh / tmux / 独立 GitHub 机器账号），
> 建议先跑 A 档（gh + Issue 协议）与 C 档（主控轻量路由），B 档（dsh-superagent）设 60 分钟止损并行尝试。**

---

## 一、已核实的环境事实

| 项目 | 实测值 | 证据 |
|---|---|---|
| DSH 版本 | `2.0.24-next`（Electron 壳）/ `@deepseek-ai/dsh 0.2.2-rc.5` | `app.asar\package.json` 第 3、25 行 |
| Profile | `desktop`（唯一）；`DSH_PROFILE=desktop` | `$env:DSH_PROFILE`；`~/.dsh/profiles/` 只有 desktop |
| DSH_HOME | `C:\Users\DuanJu\.dsh` | `$env:DSH_HOME` |
| Web GUI | `http://127.0.0.1:7325` | 会话运行时上下文 |
| 已装插件 | 240 个 entry；已启用关键能力：`subagent`、`agent-team`、`worktree`+`tool-worktree`、`ralph`、`schedule`、`forge`+`forge-github`、`plugin_manager`、`skill` | `plugin_manager list_plugins`（3 页共 240） |
| SuperAgent | **未安装**：无 `dsh-superagent` profile、无 `superagent` 插件 entry、PATH 无 `dsh` 命令 | `list_plugins` 全文无 superagent；`Get-Command dsh` → MISSING |
| 本地模型 | DeepSeek API（`api.deepseek.com` 返回 2 个模型）；codex 委派模型 `gpt-6-astra` | `~/.dsh/logs/desktop-next.log`；`~/.dsh/AGENTS.md` |
| Node | v26.4.0（≥24，满足） | `node --version` |
| pnpm | **不在 PATH**，但运行时自带：`~/.dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/pnpm/bin/pnpm.mjs`；ASAR 内另带 pnpm 11.28.5 | `load_workspace_dependencies`；`app.asar\package.json` 第 211 行 |
| Python | PATH 上的 `python.exe` 是 **WindowsApps 空壳**（执行无输出）；真实解释器是 bundled CPython **3.12.14**，自带 pytest **9.2.0** | `python -c ...` 无输出；`& bundled_python -c "import sys; print(sys.version)"` |
| Git | 2.39.1.windows.1（≥2.32，满足 worktree） | `git --version` |
| GitHub CLI | **缺失**（`gh` 不在 PATH，无 `~/.config/gh`，无 GH_TOKEN） | `Get-Command gh` → MISSING |
| tmux | **缺失**（Windows 无原生 tmux） | `Get-Command tmux` → 无 |
| sqlite3 CLI | 缺失；用 python `sqlite3` 模块替代 | `Get-Command sqlite3` → 无 |
| 网络 | SSH `git@github.com` 通（`ssh -T` → `Hi duanju9!`，4.5s）；`github.com` DNS 被污染（解析到 57.155.223.240），`~/.ssh/config` 已写死直连 IP 20.205.243.166 绕过；HTTPS 直连可用但慢（github.com 7.5s，codeload ≈20s），`raw.githubusercontent.com` 直连失败、走代理 `127.0.0.1:10809` 成功；**GitHub API 未认证可用，60 req/h**（2026-12-01 21:15 实测 `remaining=58`，`/repos/duanju9/yishi` 返回 200；此前的 403 是共享出口 IP 的限流，不是不可达） | `ssh -T`；`curl` 逐个端点实测；`/rate_limit` |
| 硬件 | i7-12700H / 14C20T / 15.7 GB RAM，检查时**仅剩 1.3 GB 可用** | `Get-CimInstance Win32_*` |
| 仓库 | `D:\黑客松\黑客松dsh`，分支 `feat/intent-recall`，HEAD `358326b`，56 commits，工作区干净 | `git status --porcelain` |
| 代码规模 | `app/` 7,081 行（py+js+html+css），12 个测试文件 | 行数统计 |
| 测试基线 | `python -m pytest tests -q` → **98 passed in 5.82s**，exit 0 | 本次实跑（bundled python） |

---

## 二、缺口清单（按阻塞程度排序）

| # | 缺口 | 影响 | 谁能解决 | 形态 |
|---|---|---|---|---|
| G1 | 无 `gh`，无任何 GitHub 凭据 | 无法建 Issue / 打标签 / 开 PR / 评论，整套 Issue 协作协议无法启动 | 我装 gh；**你授权** | 硬阻塞 |
| G2 | 无独立 GitHub 机器账号 | SuperAgent 用自己账号评论/推送/开 PR；不得用你的账号 | **你创建** | B 档硬阻塞 |
| G3 | 无 tmux | 上游 `scripts/dsh-superagent start` 直接不可用 | 我用后台 Job 直接跑 `dsh --profile superagent` 绕过 | 可绕 |
| G4 | PATH 无 `dsh` CLI | 无法 `dsh superagent --from-default-profile` 建独立 profile | 装 npm 全局 `@deepseek-ai/dsh@0.2.1-rc.3` | 可解 |
| G5 | 空闲内存 1.3 GB | 4 个 Worker 会 OOM；实际安全并发 **2–3** | 关掉 ChatGPT/WorkBuddy/ToDesk 等空闲进程 | 需你配合 |
| G6 | 未认证 API 只有 60 req/h | 够读 Issue/标签/PR 做去重，不够写 | 授权后解除 | 半阻塞 |

---

## 三、最小安装与配置方案（三档，互不阻塞）

### A 档 · 必做（≈15 分钟，产出可用的 Issue 协作）

```powershell
# 1) 装 gh（winget，静默）
winget install --id GitHub.cli -e --source winget --accept-source-agreements --accept-package-agreements
# 2) 验证
gh --version   # 需 ≥ 2.48
```

然后**你做一步**：`gh auth login`（浏览器一次性授权，选 HTTPS，选你的账号）。
授权后我立即执行（脚本化，不手点）：

- 建标签：`priority:P0/P1/P2`、`role:architecture|knowledge|memory|collision|frontend|qa`、`status:blocked|ready|running|review|human-check|done`、`sprint:12h-v0.1`
- 建 `.github/ISSUE_TEMPLATE/task.yml`（含任务类型/优先级/负责角色/依赖/范围/禁止修改/关联 Specs/输入输出契约/验收测试/真实数据要求/交付物/阻塞项）
- 建 Epic + T00–T07 共 8 个 Issue；**先 `gh issue list` 去重**，有同义任务就复用编号
- 落工程记忆入口：`AGENTS.md` 增加索引段，指向 `docs/specs/`、`docs/audit/`、`docs/superagent/`

### B 档 · SuperAgent（60 分钟止损，需你先完成 G2）

前提：你已创建机器账号（建议 `yishi-agent`）→ 接受仓库邀请（write）→ 在该账号下跑我给的 `gh-agent auth login`。

```powershell
npm install -g @deepseek-ai/dsh@0.2.1-rc.3    # 与 prototype 的 engines ^0.2.1-alpha.2 同 tuple
git clone https://github.com/deepseek-ai/dsh-superagent-prototype dsh-superagent
cd dsh-superagent; node <bundled pnpm.mjs> install; node <bundled pnpm.mjs> build
dsh superagent --from-default-profile web --dump-config > $null
dsh plugin --profile superagent add "link:$PWD"
# tmux 缺失 → 不用 scripts/start，直接后台起：
#   dsh --profile superagent   （Job 托管，端口 3082）
```
再用管理 API 写入 `source:github`（repository `duanju9/yishi`、cli 指向 `gh-agent`）、`policy`（allowed 仅你的账号）、`executor`（maxWorkers 3、prepare 用 `git worktree add`）。

**止损判据**：从 bash 第一条命令起 60 分钟内 `status` 未 exit 0 → 立即停，保留 profile 不动，转 C 档，不再投入。

风险（提前说清）：两套 DSH 版本共用一个 `DSH_HOME`；desktop 会看到 `superagent` profile，**不要用桌面版打开它**，否则版本错配。

### C 档 · 轻量主控路由（不新增安装，立刻可用）

不开发新平台，用现有能力组合：

| SuperAgent 角色 | 本机等价物 |
|---|---|
| Router / 准入 / 依赖 / 并发 | 本 Session（lead）+ `docs/ROUTER.md` 状态表 + Issue 标签 |
| 独立 Session | `subagent` / `agent-team`（in-process，省内存） |
| 独立 Worktree | `create_worktree` / `tool-worktree` |
| 工程记忆 | `AGENTS.md` 索引 + `docs/specs/` + `docs/audit/` + Issue 评论 |
| 人工通知 | Issue 的 `status:human-check` + 我在此会话集中汇报 |

并发初值 **3**（受 1.3 GB 空闲内存限制，非 4）。

---

## 四、仓库审计计划（T00）

### 范围（实测）

| 对象 | 数量 |
|---|---|
| `app/` 源码 | 7,081 行（engine 1066、run 647、server 461、store 275、vision 259、llm 351、web/app.js 959…） |
| 测试 | 12 个文件，98 条，5.82s 全绿（基线已录） |
| Specs | `docs/specs/` 13 份 + 模板 |
| 文档 | `docs/` 47 份（含 AUDIT/PROGRESS/ARCHITECTURE/DECISIONS/research） |
| 数据 | `data/yishi.db`（720 KB）、`state.json`、`seed_life.json`、`seed_visual.json`、`core_groups.json`、`jargon.json`、`vibe_decompose.json` |
| 历史 | 56 commits，2 分支 |
| 开放 Issue | **未知**（未认证 API 403，待 G1 后补） |

### 判定口径（假数据九类）

硬编码输出、假知识、假字幕、假时间戳、假记忆、假图谱、假模型结果、假统计、随机评分。
另加两类本项目特有：**降级路径冒充真实结果**、**无来源的默认画像**。

### 方法

1. **三路并行只读审计**（已派发，codex 子 agent，各自只写一份报告）：
   - `docs/audit/T00-A-data.md`：摄入→ASR→章节→知识单元→关键帧，时间戳与证据链
   - `docs/audit/T00-B-cognition.md`：engine/store/seed/state/db，认知与统计真实性、四类状态是否分离
   - `docs/audit/T00-C-frontend.md`：前端可见指标、对比数字、实验口径、mock 冒充
2. **我复核 P0**：每条 P0 必须能落到 `file:line` + 真实数据行 + 可复现命令，否则降级为"未验证"。
3. **运行证据**：每条结论附命令、退出码、耗时；DB 抽样用只读 URI（`file:...?mode=ro`）。
4. **隔离而非删除**：fixture 移入 `tests/fixtures/` 或加 `seed_demo_` 前缀并停用自动加载；真实数据不明先 quarantine，改动前备份（`data/yishi.db` 已于 20:45 备份为 `data/yishi.db.bak-20261201-2045`）。
5. **不编造通过率**：测试状态只写 `PASS/FAIL/BLOCKED/NOT_RUN`，未跑就是 NOT_RUN。

### 已发现的两条（待并入报告）

- `app/engine.py:150-164` `default_profile()` 直接写死六个能力维度分（0.62/0.48/0.55/0.37/0.41/0.52），无任何来源 → 涉嫌"假统计 / 虚构用户画像"。
- `app/engine.py:137-147,170-215` `build_initial()` 自动把 `data/seed_*.json` 全量并入用户知识树，首次启动即"拥有"非本人记忆 → 涉嫌"假记忆"，需确认前端是否有示例标注。

### 产出

- 3 份审计报告 + 1 份汇总 `docs/audit/T00-SUMMARY.md`（P0/P1/P2、证据、处置动作）
- 与 T01 联动的契约冻结清单（SQLite 表、API 返回结构、Markdown 投影）
- 阻断项进 Issue：P0 一律 `status:blocked`，不足以验收

---

## 五、需要你操作的事项（集中，只有三件）

1. **GitHub 机器账号**：新建一个账号（建议 `yishi-agent`），邀请进 `duanju9/yishi` 并给 write；你接受邀请后，用它的 CLI 授权（我会先给 `~/.local/bin/gh-agent` 包装脚本，你只需跑 `gh-agent auth login`）。
2. **你自己的 gh 授权**：`gh auth login`（用于建 Issue/标签/PR 操作，与机器账号分开）。
3. **内存**：关掉 ChatGPT / WorkBuddy / ToDesk 等空闲进程，把空闲抬到 ≥4 GB；否则并发只能到 2。

其余（装 gh、装 dsh CLI、建 profile、建标签模板、建 Issue、跑测试、跑审计、开 worktree）我自己做，不再问你。

---

## 六、时间盒

| 时点 | 目标 | 判据 |
|---|---|---|
| T+0:00 | A 档：gh 可用 | `gh auth status` exit 0 |
| T+0:15 | Issue 协议就位 | 标签 18 个、模板 1 个、Issue T00–T07 + Epic |
| T+1:00 | B 档止损点 | `status` exit 0 或 **放弃 B 转 C** |
| T+3:00 | 审计汇总 + 契约冻结（T01） | `docs/audit/T00-SUMMARY.md` + `docs/specs/contracts.md` |
| T+6:00 | 真实知识拆分写入（H3） | 真视频 → 真 claim → 真时间戳，QA 独立签 |
| T+8:00 | 记忆归纳 + 首次碰撞（H6/H8） | 端到端一次真跑 |
| T+12:00 | 可运行版本待验收 | 全量真实测试 PASS，无 P0 未处置 |
