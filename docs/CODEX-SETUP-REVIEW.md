# DSH 委派给 Codex 配置独立审查

## 一、审查范围与方法

日期：2026-11-30。实际以 Get-Content -Encoding UTF8 读取指定 patch、用户级 AGENTS.md 和 docs/AGENT-MEMORY.md；以 Get-Item 和 Get-FileHash -Algorithm SHA256 检查大小及一致性。运行了 `codex --version`、`codex features list | findstr /I image`、`Get-Command codex -All`。

补充读取 desktop 的 cordis.yml、package.json、本机 native provider 的 src/index.ts；以 rg 检查 src/run.ts、lib/index.js 和两个 desktop-next JSON overlay。没有修改配置、发起模型委派、注入假模型或执行越界写入测试。用户提供的实验是交叉验证材料，不冒充本次重现。

OAR 包没有出现在 profile/node_modules/@deepseek-ai 的预期目录，未核实其运行时代码和按次参数优先级；package.json 确实声明了该 bundle。两个 JSON overlay 的目标关键词检索无命中，不能排除其他启动 overlay。git status 被所有权检查阻止，未修改 safe.directory。一次 Python 写文档尝试因 python 不在 PATH 而失败，随后使用文件补丁工具完成。

本次为指定 Markdown 审查交付，无开发或依赖变更，不运行开发选型和 pytest 门禁。仅按用户明确授权在记忆源文件增加一条事实，用户级记忆保持只读。

## 二、证据表

| 检查项 | 实测结果 | 判定 |
|---|---|---|
| native patch | subagent-codex 的 config.model 为 gpt-6-astra | 磁盘配置符合目标 |
| OAR Codex patch | runtime: codex；providerName: oar-codex；model: gpt-6-astra；launchArgs 为 -c 和 sandbox_mode="workspace-write" | 磁盘配置符合目标，保留沙箱参数 |
| Claude patch | experimental-subagent-oar-claude 的 disabled: true | 该 provider 配置禁用，不代表全机所有 Claude 路径均禁用 |
| native 实现 | index.ts:87 将 config.model 放入 run spec，110 保留模型值；run.ts:254 使用 spec.model；lib/index.js 有对应逻辑 | pin 有本地实现支持，不只是注释 |
| 覆盖顺序 | cordis.yml 注释为 bundle → cordis.patch.yml → --patch overlays | 后置 overlay 可能覆盖 pin |
| 初始记忆 | 两份各 5213 字节，SHA256 均为 871B8DF76AB9A3AFF5CD30558450C1B476C045AC7C06A17800936FBE651B3D8B | 补充前逐字节一致 |
| CLI 来源 | Get-Command 仅返回 C:\Users\DuanJu\.local\bin\codex.exe | CLI 实测针对 PATH 版本，不自动代表 native 内置版本 |
| CLI 版本 | codex-cli 0.153.4 | 与记忆相符 |
| 图像 feature | image_generation、view_image 均 stable true | 开关已启用，不等于端到端能力验收 |
| 假模型失败、恢复成功 | 用户提供的历史记录与当前 pin 相容 | 未取得原始日志或独立复现；宽泛 product-error 和回显不能单独证明模型身份 |
| Claude 拒绝、Codex 成功 | 用户记录与 disabled 配置相容 | 本次未观测 provider 注册或进程启动 |
| HMR、跨 cwd 记忆注入 | 用户历史记录及记忆有记载；用户级文件确实存在 | 加载行为与时长未独立复现 |

实际命令输出：

```text
codex-cli 0.153.4
compaction_image_budget                  stable             true
guardian_node_repl_transcript_images     under development  false
image_detail_original                    removed            false
image_generation                         stable             true
image_resize_notice                      under development  false
resize_all_images                        removed            true
unified_image_budget                     under development  false
view_image                               stable             true
```

## 三、Q1 / Q2 / Q3 的回答

### Q1：默认委派是否使用 astra

desktop profile 的两条已知 Codex 默认通道在配置层面已达成，native 本地实现明确传递配置模型；端到端有效性有用户历史记录支持，本次未独立复现。仅凭磁盘文件不能证明当前运行进程已经加载同一配置。

目标存在范围边界：直接运行 codex、其他 profile、其他 provider 实例及后置 --patch overlay 不受这两条 pin 的统一约束，可能使用其他模型。OAR 是否支持调用级覆盖尚待核实。记忆中的“首选”是调度指令，不是禁止选择其他工具的强制策略。因此不能宣称全机所有委派路径均强制 astra。

### Q2：新增风险，按严重度排序

未发现有证据支持的新增严重安全漏洞。没有改动前快照，以下限定为 pin、patch 替换、禁用 provider 和记忆发布带来的风险，不把既有硬链接或 PATH 问题当作新增。

1. **中：固定模型的可用性集中。** 两通道同时依赖 astra 的权限、额度和模型名称。缓解：记录模型错误并保留双通道回归流程；不可用时明确失败，按授权同步调整两条 pin。
2. **中：整体替换 config 的维护风险。** 按 patch 注释和记忆所述的替换语义，升级新增的上游必要字段可能被遮蔽；本次没有发现当前已知 OAR 字段遗漏。缓解：升级时逐项对比上游 schema/default config，复验模型与权限参数。
3. **中：Claude 显式调用失效。** 旧会话或脚本继续选 runtime:claude 会失败。缓解：更新调度指令并转到 Codex，发布包含禁用事实的用户级记忆。
4. **低：HMR 短暂中断。** patch 修改可能触发工具注销/注册窗口，依据是历史记录，本次未复现。缓解：以重新注册为准做有界退避，只对明确尚未启动的 unknown tool 失败重试。
5. **低：记忆发布漂移。** 两份初始记忆都漏记 Claude 禁用；本次仅补源文件后，两份有意不再一致。缓解：后续同步单行到安装文件并用新会话验收，本次不修改用户级文件。

硬链接升级停滞、PATH 查找与已有沙箱限制没有被认定为新增风险；也没有证据量化 astra 相对原模型的新增成本。

### Q3：记忆冲突、过时或需限定的陈述

1. **缺失 Claude provider 禁用事实。** 已仅在 docs/AGENT-MEMORY.md 补一条事实；安装文件仍缺此项。
2. **“改 ~/.codex/config.toml 的 model（影响全机 codex，包括桌面版）”范围过宽。** native provider 已显式传入 pin，不能将全局默认值理解为覆盖这条 pin；OAR 具体优先级仍待核实。应限定为读取该配置且没有更高优先级覆盖的实例。
3. **“等 5 秒重试即可”是过度保证。** 历史观察不能保证所有 HMR 都在 5 秒内完成，应等待工具重新注册并有界重试。这不是本次观察到重载失败。
4. **“判断能力执行 codex features list”需限定。** 本次验证了 PATH CLI 的 feature 状态，不能推出 native 内置 CLI 同版、账号权限或实际生图成功。stable true 的具体记录与本次输出一致。
5. **“workspace-write：cwd 内可写，越界 PermissionDenied”过于绝对。** patch 只设模式，未列出运行时全部可写根、临时目录或其他策略；一次桌面拒写不能证明所有 cwd 外路径均拒写。应区分历史样本和完整权限定义。

完整可用模型列表、5 个硬链接、64KB 注入预算、token 成本和首请求加载机制没有被本次独立核实；无相反证据，不直接判为过时，也不列作已确认事实。版本和两条 pin 未发现冲突。上述表述除授权单行外未修改。

## 四、结论

有条件可用：desktop 的两条 Codex 委派配置均已固定为 gpt-6-astra，Claude provider 已配置禁用，但运行时生效、其他路径覆盖及记忆同步仍需补验。

## 五、残余待办

1. 核验运行中 desktop 的最终合并配置、后置 overlay 和 provider 注册；补查 OAR 实现、调用级模型覆盖及两通道实际 CLI 来源。
2. 在允许执行验收的环境补留两通道实际模型选择、读、写、边界的原始证据，并确认 Claude 未注册；本次只读审查不执行写入或改配置反证。
3. 同步新增 Claude 单行到用户级记忆并用新会话验证；另行修订 Q3 的范围过宽表述，重新核对源文件与安装文件哈希。
