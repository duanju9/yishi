# 弈识 v0.1 验收包（2026-12-01）

> 交付物：分支 `agent/release`，合并候选提交见 PR #36。
> 本文只写**你可以自己动手验证**的步骤；不能验证的会标 `NOT_RUN`，不写成"应该没问题"。

## 一、怎么启动

```powershell
cd <repo>
.\start.ps1                      # 默认 http://127.0.0.1:8902
.\start.ps1 -Port 8903          # 换端口
.\start.ps1 -Python "C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"
```

本机注意：PATH 上的 `python` 是 WindowsApps 空壳。`start.ps1` 自带探测，
但如果你手动跑脚本，请显式用上面的 bundled 解释器。

## 二、验收清单（7 步，逐条打勾）

- [ ] **1. 空库启动**：删掉 `data/yishi.db` 后启动，知识树里**没有任何别人的节点**
      （旧版会凭空出现 41 个带掌握度的种子节点）
- [ ] **2. 真实摄入**：贴一条你自己的 B 站链接，等待完成
      - 看 `resources.status=done`、`analyzer=deepseek`（模型失败时会是 `rules`，这是如实标注）
      - 每个知识点的时间戳都能跳回视频对应位置（点来源链接，秒数要对）
- [ ] **3. 证据核对**：随便抽 3 条 claim，确认它们的秒数落在该章节区间内
- [ ] **4. 记忆写入**：对一条知识点「认可」，确认掌握度**不再上涨**（这是新行为），
      但「已确认」计数增加
- [ ] **5. 召回**：搜一个场景词，确认结果带来源（视频名 + UP + 秒数），
      且**标题与链接指向同一支视频**
- [ ] **6. 碰撞**：摄入两支观点对立的同题材视频，看节点上是否出现 `conflicts`（带 why）
- [ ] **7. 导出**：`python tools/export_vault.py --out D:\vault\yishi`，
      用 Obsidian 打开，确认每条知识带 `⏱ mm:ss` 与来源链接

## 三、已知问题（不阻塞验收，但你该知道）

| # | 问题 | 影响 |
|---|---|---|
| 1 | ASR 噪声会变成节点标题（如「大家都你甜蜜的皮」） | 界面难看，不影响数据正确性（#16） |
| 2 | `--force` 重灌同一视频会产生重复 segment/knowledge | 需要你手动删库重来，别用 `--force` |
| 3 | 交互层只验证了「点节点开抽屉 + 认可全流程」 | 冲突展开、召回交互、移动端仍未验证（NOT_RUN） |
| 4 | 普通 LLM 与弈识的同题对照没有基线 | #13 一直 NOT_RUN，不能宣称"比大模型强" |
| 5 | `asr.py` 硬编码了 `C:\Users\DuanJu` 的模型路径 | 换机器会找不到模型（运行期未回显） |
| 6 | 「认可不算掌握」是行为变更 | 前端还显示原来的掌握度数字，可能看着没反应 |

## 四、证据索引

| 内容 | 路径 |
|---|---|
| 审计（三路 + 汇总） | `docs/audit/T00-*.md` |
| 共享契约 | `docs/contracts.md` |
| H3 真实摄入 | `docs/testlog/H3-2026-12-01.md` |
| H6 首次碰撞 | `docs/testlog/H6-2026-12-01.md` |
| H8 端到端 + 截图 | `docs/testlog/H8-2026-12-01.md`、`docs/testlog/img/h8-home-rendered.png` |\n| H8 交互（CDP） | `docs/testlog/H8-interaction.md`、`docs/testlog/img/h8-drawer-commit.png` |
| 独立 QA（三轮） | `docs/testlog/T06-QA.md`、`T06-QA-r2.md`、`T06-QA-r3.md` |
| 架构决策 | `docs/adr/ADR-001-state-separation.md` |
| 开发进度 | `PROGRESS.md` |

## 五、回滚

```powershell
git checkout feat/intent-recall     # 回到合并前
```

本次改动**没有数据库 schema 变更**，旧代码可以直接读现有库；
唯一的行为差异是「认可不再涨掌握度」，回滚后旧行为恢复。

## 六、验收口径

- **P0 缺陷**（假数据、数据丢失、隐私泄漏、核心闭环失败）必须为 0 才建议通过
- 交互层 `NOT_RUN` 不等于失败，但也**不能算通过**
- 最终是否验收由你本人决定，Agent 不自签
