# 01 · SuperAgent（B 档）止损结论

> 时间：2026-12-01 21:05 → 21:45（约 40 分钟）
> 结论：**上游 dsh-superagent 是 POSIX-only，Windows 原生跑不通。B 档启动，窗口保留，转 C 档。**

## 一、实际完成的部分（都成功了）

| 步骤 | 结果 | 证据 |
|---|---|---|
| 装 GitHub CLI | `gh 2.106.0` → `~/.local/bin/gh.exe` | `gh --version` |
| 绕过 winget 403 | winget 源更新 403，改直连 release zip 成功（15.2 MB） | 见 00-ENV-CHECK |
| 装 DSH CLI 0.2.1-rc.3 | 全局安装，`dsh --version` → `0.2.1-rc.3`，与 upstream `engines.dsh ^0.2.1-alpha.2` 同 tuple | `dsh --version` |
| 补 native 构建脚本 | npm 11 默认拦 install scripts；加 `--allow-scripts` 后 koffi/node-pty 等就位 | 第二次安装 exit 0 |
| 拉上游仓库 | `D:\dsh-superagent`，`pnpm install` 3.8s，`pnpm build` 3.4s，`lib/index.js` 450 KB | build 输出 |
| 建独立 profile | `dsh superagent --from-default-profile web --dump-config` exit 0，profile `superagent` 就位 | profile 目录 |
| 装 bundle 进 profile | `dsh plugin --profile superagent add "link:D:\dsh-superagent"` exit 0 | package.json bundles 含 dsh-superagent |
| 组合配置校验 | `--dump-config` 出现 webserver:3082、dsh-superagent、github-watch、worker preset | 通过 |
| 起服务 | `dsh --profile superagent` 起在 3082，Web 会话可达 | 启动日志 |

**也就是说：安装链路本身是通的，卡点在运行时的操作系统假设。**

## 二、卡死的根因（三条硬证据）

### 1. 配置 schema 只认 POSIX 绝对路径

```ts
// src/deployment.ts:13
const absolute = (description: string) => s.string().pattern(/^\//)...
// src/policy.ts:94
directory: z.string().trim().refine(path => path === '' || path.startsWith('/'), ...)
```

`stateDir: C:/Users/DuanJu/.dsh/state/superagent` 被拒：

```
dsh-superagent (dsh-superagent): ValidationError: invalid config:
  - $.stateDir expect string to match regexp /^\// (at stateDir)
dsh: warning: 2 entries did not activate
```

结果：`dsh-superagent-github` 停在 `pending (waiting for service: orchestrator)`，整套编排没有挂载。

### 2. Worker 环境靠 `#!/bin/sh` 无扩展名 shim +  POSIX `env`

```ts
// src/infra/environment.ts:89
await writeFile(temporary, `#!/bin/sh\n${MARKER}\n${body}\n`, { mode: 0o755 })
// src/deployment.ts:75
runAsWorker(subprocess, ['env', `PATH=${path}`, ...argv], cwd, ...)
```

Windows 的 `CreateProcess` 不按 `#!/bin/sh` 解释无扩展名文件，PATH 查找只认
`.exe/.cmd/.bat`；`env` 也不在 PATH 上。worker 的每次 CLI 调用都会在那一步失败。

### 3. 没有可退的 Linux 层

- `wsl -l -v` → 未安装（提示 `wsl.exe --install`，需重启）。
- `sh`/`bash` 有（Git for Windows 自带），但**没有 `env`**，且 shim 的执行模型仍不成立。

## 三、判定

| 选项 | 代价 | 结论 |
|---|---|---|
| 打补丁适配 Windows | 要改 schema 正则、把 shim 改成 `.cmd`、重写 `runAsWorker` 的 env 传递、改 credential helper 引号、改 prepare 命令 shell —— 属于**为原型写移植层**，且上游是研究原型、无 Windows CI | ❌ 不做 |
| 装 WSL2 跑 Linux 侧 | 装 WSL + 发行版 + 重启 + Linux 侧 clone/模型/provider/gh 全部重配，产品侧（本地模型、ASR、视频）全在 Windows | ❌ 与本轮 12h 目标冲突 |
| 保留 profile 但不用 | 零成本；desktop 版会看到 `superagent` profile，**不要用桌面版打开它**（版本错配） | ✅ 现状 |

**按用户预设的止损规则执行：不阻塞核心功能开发，转 C 档（主控 Session + 手动 Issue 调度）。**

## 四、B 档复活的唯一建议路径（若将来仍要）

在 WSL2 Ubuntu 里做：`dsh`（同版本）+ `gh` + 仓库 clone 全部放在 Linux 侧，
`stateDir=/home/<user>/.dsh/state/superagent`。Windows 侧只保留产品本体。
**不建议在 Windows 上给原型写移植层。**

## 五、环境残留

> 2026-12-01 21:55：按用户指示已全部清理，见第六节。此节保留为历史记录。

| 产物 | 位置 | 当时的处理 |
|---|---|---|
| gh 2.106.0 | `~/.local/bin/gh.exe` | 保留（C 档用，已授权） |
| dsh CLI 0.2.1-rc.3 | `%APPDATA%\npm\` | 保留（现已卸载） |
| superagent profile | `~/.dsh/profiles/superagent` | 停用（现已删除） |
| 上游仓库 | `D:\dsh-superagent` | 保留（现已删除） |
| pnpm shim | `~/.local/bin/pnpm.cmd` | 保留（仍在使用） |

## 六、清理记录（2026-12-01 21:55）

用户确认"删掉，按轨迹继续 12 小时开发"后执行：

| 对象 | 动作 | 结果 |
|---|---|---|
| `D:\dsh-superagent`（116.3 MB） | `Remove-Item -Recurse` | 已删除 |
| `~/.dsh/profiles/superagent`（含指向 clone 的 Junction） | 先 `rmdir` 摘 Junction，再删目录 | 已删除，未跟随 Junction 破坏其它目录 |
| 全局 `@deepseek-ai/dsh@0.2.1-rc.3` | `npm uninstall -g` | 移除 614 个包；`dsh` 命令已不存在 |
| `gh 2.106.0` + `pnpm.cmd` | **保留** | 两者与 SuperAgent 无关，C 档与后续开发要用 |

保留的只有文档：本文件 + `00-ENV-CHECK.md`，作为**失败案例记忆**（AGENTS.md §八要求保留"失败案例与否决方案"）。

退回状态：桌面版 DSH 2.0.24-next（`@deepseek-ai/dsh 0.2.2-rc.5`）是唯一运行时，profile 只剩 `desktop`。

