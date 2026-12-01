# 复用优先（不重复造轮子）

- Claude provider 已禁用：desktop profile 的 `experimental-subagent-oar-claude` 为 `disabled: true`，不应选择 `subagent_oar(runtime:"claude")`。

- [ ] 动手前按顺序查找：本项目已有模块 → DSH 已装插件/工具 → codex 内置能力 → 开源库；找到能用的就接上，不新写。
- [ ] 找不到可用实现才自研；交付中写明「查过哪些、为什么都不合用」。
- [ ] 禁止为了「更干净」重写正在正常工作的实现。
- [ ] 预计要写的代码超过 100 行时，先停下来确认是不是已经有轮子，再继续。

## 执行器选择

| 条件 | 通道 | 前置条件 |
|---|---|---|
| 默认委派 | `subagent_codex`（首选） | DSH 自带 CLI，不依赖 PATH |
| 需要 OAR 的 launchArgs / 沙箱参数 | `subagent_oar(runtime:"codex")` | PATH 上有 `codex`，或设置 `OAR_CODEX_BIN`；win32 无任何 fallback 候选 |

## 默认模型与配置

| 项目 | 已实测事实 / 操作 |
|---|---|
| 默认模型 | DSH 里委派给 codex 的默认模型已钉死为 `gpt-6-astra`（astra），两条通道都已生效并回归验证 |
| 配置文件 | `C:\Users\DuanJu\.dsh\profiles\desktop\cordis.patch.yml` |
| 两条 patch | `id: subagent-codex` 和 `id: experimental-subagent-oar-codex`，各自 `config.model: gpt-6-astra` |
| 替换语义 | patch 的 `config` 是**整体替换**不是深合并；OAR 那条必须把 `runtime` / `providerName` / `launchArgs` 一起写全 |
| 热重载 | 该文件被 HMR 监听，改完**不需要重启 DSH**；重载有几秒窗口，窗口内调用会报 `unknown tool "subagent_codex"`，以工具重新注册为准做有界退避重试 |
| 本机可用模型 | `gpt-6-astra`、`gpt-5.6-sol`、`gpt-5.6-terra`、`gpt-5.6-luna`、`gpt-reserve`（另有内部 `codex-auto-review`） |
| 换模型 | 改上面两条 patch 的 `model`（仅影响 DSH 委派），或改 `~/.codex/config.toml` 的 `model`（影响未显式 pin 的 codex 实例；已 pin 的两条通道以 patch 为准） |
| 验证 pin | 把 model 临时设成一个不存在的名字，委派应失败（说明 pin 真的在传）；再设回正确值应成功 |

## 下指令三铁律

- [ ] prompt 自包含：写全任务、路径、cwd、约束、可用手段、输出格式；执行器不继承上游上下文。
- [ ] 生图必须点名 `image_generation`，明确禁止用 System.Drawing / SVG 等代码画图。实测代码手绘约 ~65KB、矢量感；模型生图约 ~2.9MB、写实；这些是样本特征，不作为能力判据。
- [ ] 判断能力执行 `codex features list`（仅验证 PATH 上的 CLI 0.153.4，不自动代表其他实例或账号权限），不凭单次行为反推；已实测 `image_generation` / `view_image` 均为 `stable true`。

## 失败模式与排查

| 症状 | 已知原因 / 判定 | 动作 |
|---|---|---|
| `OAR subagent failure (stage: installation; category: not-found)` | OAR 找不到可执行文件；win32 候选为空 | 检查 PATH 中的 `codex` 与 `OAR_CODEX_BIN`；默认任务选 `subagent_codex` |
| 能对话、能读文件，一写就报 `执行工具缺失 codex-code-mode-host.exe` | 只链了 `codex.exe`；codex 按 exe 同目录 / `../codex-path` / `../codex-resources` 找 helper，硬链接搬不走兄弟文件 | 检查并补齐配套 helper，重新验收写入 |
| pnpm / DSH 升级后版本仍为 0.153.4 | 硬链接不会随升级更新，版本会静默停留 | 按“本机绑定与升级”切换新版，重启 DSH |
| OAR 写 cwd 外报 `PermissionDenied` | `workspace-write` 边界生效；写桌面被拒已实测 | 核对 cwd 与目标路径，将产物写入 cwd 内 |
| 要求生图却得到代码手绘 | 指令未锁定工具，不能据此判定无生图能力 | 点名 `image_generation` 并禁止代码画图；用 `codex features list` 核查能力 |
| 改配置后立刻调用报 `unknown tool` | HMR 重载窗口 | 有界退避重试，直到工具重新注册 |
| 修改记忆后旧会话未采用 | 仅会话首个请求加载 | 新开会话验证 |

## 本机绑定与升级

| 项目 | 已实测状态 |
|---|---|
| 目录 | `C:\Users\DuanJu\.local\bin\` |
| 绑定 | 5 个 NTFS 硬链接，指向 DSH profile 内 codex 0.153.4 |
| 文件 | `codex.exe`、`codex-code-mode-host.exe`、`codex-command-runner.exe`、`codex-windows-sandbox-setup.exe`、`rg.exe` |

换新版二选一；vendor 路径中的 `<profile>` 必须替换为实际 profile 路径。两条路线执行后都必须重启 DSH。

```powershell
setx OAR_CODEX_BIN "<profile>/node_modules/@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
```

```powershell
npm i -g @openai/codex
```

## 边界、成本与验收

| 项目 | 事实 |
|---|---|
| 沙箱 | OAR 下 codex 为 `workspace-write`：一次越界拒写为实测样本；完整可写根未穷举 |
| 委派成本 | 每次 8k–50k tokens，使用本机 ChatGPT 额度 |
| 生图成本 | 单次约 49k 输入 tokens |

验收必须三关全过；回显字符串只能证明进程存活。

- [ ] 读：读取指定文件，回答与实际内容一致。
- [ ] 写：在 cwd 内写入文件，核对落盘内容正确。
- [ ] 边界：验证越界写入被拒。

## 记忆加载机制

| 项目 | 规则 |
|---|---|
| 安装路径 | `$DSH_HOME/AGENTS.md` = `C:\Users\DuanJu\.dsh\AGENTS.md` |
| 作用域 | 用户级，对本机所有工作目录生效 |
| 注入预算 | 每链 64KB |
| 加载时机 | 仅在会话首个请求加载；改动不对旧会话实时生效，新开会话验证 |
