# 弈识 v0.1 独立验收报告

- **Run ID**：`ACC-20261201-2335`
- **被测提交**：`7464aa9`（`agent/release`），PR #36（OPEN，head `7464aa9`）
- **验收时间**：2026-12-01 23:24 – 23:40
- **验收人**：独立验收（非原开发 Agent；但需声明：与开发同处一个会话，独立性有限，故本次一律以「干净 checkout + 独立库 + 实跑」为准）
- **应用地址**：http://127.0.0.1:8930 （启动命令见 §7，当前正在运行）
- **验收库**：`D:\yishi-accept\data\yishi.db`（独立，未触碰用户库）
- **用户库备份**：`D:\yishi-accept-backup-20261201-2330\`（yishi.db 720,896 B + state.json）

## 1. 结论

**不通过。** 存在 1 条流程级 P0（已在验收过程中修复并复验），以及 1 条影响核心可用性的 P1（召回排序）。

| 项 | 结果 |
|---|---|
| P0 | 1 条（已修） |
| P1 | 3 条 |
| 通过项 | 9 |
| 阻塞项 | 3（缺真实用户输入 / 缺评分人） |
| 未执行 | 2 |

## 2. 环境与基线

| 项 | 实测值 |
|---|---|
| Commit / 分支 | `7464aa9` / `agent/release`（PR #36） |
| Python | 3.12.14（DSH bundled） |
| funasr / torch | 1.4.29 / 2.15.0+cpu |
| imageio-ffmpeg / numpy / modelscope | 0.8.2 / 2.3.5 / 1.40.3 |
| LLM | `deepseek-chat` @ `https://api.deepseek.com/chat/completions` |
| 数据库 | SQLite，8 张业务表（`docs/contracts.md`） |
| 验收库初始状态 | 空（resources=0） |

## 3. 测试与门禁（干净 worktree，实跑）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `python -m pytest tests -q`（**提交 6e4855e**） | **1 failed, 126 passed, 11 skipped** | **1** |
| `python tools/gate.py deps`（6e4855e） | 失败：`docx` 未登记，出现在 `tools\build_product_docx.py` | 1 |
| `python -m pytest tests -q`（**提交 7464aa9**） | 127 passed, 11 skipped | 0 |
| `python tools/gate.py deps`（7464aa9） | 通过 | 0 |
| `python tools/gate.py spec --all` | 16 份全过 | 0 |

**P0-1（已修）**：交付提交 `6e4855e` 在干净 checkout 下**过不了自己的门禁**。
原因：上一轮把 `tools/build_product_docx.py` 移到 `docs/maps/` 时只 `git add` 了新路径，
没提交删除；开发机工作区看不到该文件所以本地门禁通过，干净 checkout 会还原它，
`docx` 立刻触发依赖闸门失败。修复提交 `7464aa9`，复验通过。

> 这条正是"不能拿开发报告当验收"的直接证据：开发侧 133 passed、门禁全绿，
> 而干净 checkout 上是红的。

## 4. 逐项验收

| # | 项目 | 状态 | 证据 |
|---|---|---|---|
| 1 | 空库启动无虚构业务内容 | **PASS** | `/api/state` → nodes=0, branches=1（仅"待分类"）；`/api/health` counts 全 0；无种子节点 |
| 2 | 模型不可用不编造 | **PASS** | 注入 `YISHI_LLM_KEY=sk-invalid`，摄入 BV1sDK1zqEQs：`analyzer=rules`，5/5 claim 均为字幕原文子串 |
| 3 | 真实知识摄入 | **PASS** | 7 支视频 / 3 领域 / 31 claim / 14 segment，全部 `analyzer=deepseek` |
| 4 | 证据可回溯（秒数落在 segment 内） | **PASS** | 31/31 覆盖，`OUT_OF_RANGE=0`；`orphan_claims=0` |
| 5 | 认知碰撞（同题材对立说法） | **PASS** | 3 条真实冲突，带 why（见 §5） |
| 6 | Markdown 导出与库一致、重复稳定 | **PASS** | DB 31 claim = MD 31 行；两次导出 11 个文件 SHA256 完全一致 |
| 7 | 重启恢复 | **PASS** | 停服重起后 `/api/state` nodes=10、页面正常渲染 |
| 8 | 静态假数据扫描 | **PASS** | `random/randint/mock/fixture` 命中 0；无固定分数常量 |
| 9 | 隐私（本机路径/用户名回显） | **PASS（抽样）** | 验收页与 API 响应未见 `C:\Users\...`；抽查 3 个 GET |
| 10 | 记忆归并（同一断言多来源） | **NOT_RUN** | 验收库 `duplicate_statements=[]`，本次 7 支视频未出现同断言二次来源 |
| 11 | 跨领域机制迁移 | **NOT_RUN** | `links/relations` 均为 0；允许"无依据时零条"，但**不能算通过** |
| 12 | 个人经历记忆 | **BLOCKED** | 无真实用户经历输入；不得编造（见 §6） |
| 13 | 算法对照 A/B/C/D | **部分 / BLOCKED** | A、C 已跑（见 ALGORITHM_COMPARISON.md）；B、D 与人工评分 BLOCKED |
| 14 | 召回可用性（产品核心体验） | **FAIL** | 见 P1-1 |

## 5. 认知碰撞实测（PASS）

同一验收库中，`BV1Fs4y1i7qN`（推荐保留底砂）与 `BV1sDK1zqEQs`（底砂全扔）形成 3 条冲突：

| why | A | B |
|---|---|---|
| 移除底砂会损失硝化细菌基础 | 底砂积污严重时，直接移除底砂是可行方案 | 底沙能培养大量硝化细菌，是分解有害物质的基础 |
| 一个主张移除，一个主张别动它 | 底砂积污严重时，直接移除底砂是可行方案 | 鱼便堆积缸底平时看不出来…所以别去动它 |
| A移除底砂，B强调底砂培养硝化细菌 | 移除底砂后缸底难看，可用石板铺满替代 | 底沙能培养大量硝化细菌，是分解有害物质的基础 |

冲突来自两支不同视频、不同节点，理由可读，双方来源真实存在。

## 6. 缺陷

### P0-1（已修复）交付提交过不了自己的门禁
见 §3。修复 `7464aa9`。

### P1-1 召回排序把闲聊 claim 排在真实结论之前
查询「底砂到底留还是不留？养鱼缸里底砂该怎么处理」，弈识返回 4 步，前两步为：

```
01 搞定了，这样缸里干净多了。      （闲聊）
02 接下来把小花盆放回来。          （闲聊）
03 底砂积污严重时，直接移除底砂是可行方案   ← 真正的结论排第 3
```

影响：产品核心承诺是"场景 → 可行动步骤"，把寒暄句当知识返回，直接削弱可用性。
根因方向：`run.py` 规则/模型抽 claim 时未过滤无信息量语句；检索按字面重合排序，闲聊句恰好命中查询词。
建议：在摄入侧加"陈述有效性"过滤（含判定词/动作/条件），检索侧对短句与语气词降权。

### P1-2 ASR 噪声成为节点名
`大家都你甜蜜的皮` 成为节点并出现在召回结果里（截图 `03-accept-recall.png`）。对应 #16，未修。

### P1-3 规则兜底会把寒暄写成知识
故障注入下 5 条 claim 全部是字幕原文（无编造，值得肯定），但其中「搞定了，这样缸里干净多了」这类句子没有知识价值。
建议：规则兜底同样要过有效性过滤。

### P2 空库健康文案
健康接口在 0 数据时返回"…它们不是知识，是心理安慰"，属语气问题，不影响数据。

## 7. 应用与复现

```powershell
# 验收库（独立，勿与用户库混用）
cd D:\yishi-accept
python app\server.py --port 8930
# 打开 http://127.0.0.1:8930
```

- 数据：7 支真实 B 站视频（养鱼 4 / 摄影 2 / 游戏 1），31 claim。
- 截图：`docs/testing/01-accept-tree.png`、`03-accept-recall.png`（`02-accept-conflict.png` 未取到，冲突证据以 API 为准）。
- 日志：`D:\yishi-accept\accept-ingest.log`。

## 8. 需要产品负责人确认

1. **召回排序**（P1-1）是否作为首版必修项；
2. 个人经历记忆（BLOCKED）是否本轮必须，需你提供真实经历素材；
3. 算法对照的人工评分（B/D 组与 6 项维度）需要你本人打分，Agent 不自评。

## 9. 关联

- Issue：#21（Epic）、#25（T06 独立测试）
- PR：#36
- 明细：`DATA_AUTHENTICITY.md`、`PRODUCT_GAP.md`、`ALGORITHM_COMPARISON.md`
