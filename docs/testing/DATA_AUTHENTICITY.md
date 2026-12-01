# 数据真实性审计（Run ACC-20261201-2335）

被测提交 `7464aa9`。全部结论来自实际代码、真实运行与只读库查询。

## 1. 静态扫描（`app/` + `app/pipeline/` + `app/web/`）

| 模式 | 命中 | 说明 |
|---|---|---|
| `random.` / `randint` | 0 | 无随机分数 |
| `mock` / `fixture` | 0 | 生产代码无测试替身 |
| `hardcode` / `TODO` / `FIXME` | 0 | — |
| `score = 0.x` 常量 | 仅初始化 `score = 0.0` | 无预置分数 |
| `except Exception` + `return {}` | 存在（`llm.py` 多处） | 失败即空结果，**不是**伪造结果；由 `analyzer` 标注兜底 |

结论：未发现硬编码知识、随机评分、假模型输出。

## 2. 空库启动

```
GET /api/state  → nodes=0  branches=1（仅"待分类"）
GET /api/health → sources=0 nodes=0 moves=0
```

**未出现任何虚构业务内容**；种子节点（41 个）确认不会自动加载。

## 3. 模型断开实验（故障注入）

```powershell
$env:YISHI_LLM_KEY="sk-invalid-for-acceptance"
python tools\ingest_cli.py https://www.bilibili.com/video/BV1sDK1zqEQs
```

| 项 | 结果 |
|---|---|
| 退出码 | 0（流水线不中断） |
| `resources.analyzer` | **rules**（如实标注降级） |
| claim 数 | 5 |
| claim 是否字幕原文子串 | **5/5 是** |
| 是否出现虚构内容 | 否 |

**结论：模型失败不伪造结果**，但会把寒暄句当知识（见 P1-3）。

## 4. 真实摄入的证据链

验收库 7 支视频 / 3 领域：

```
resources=7  segments=14  knowledge=31
analyzer: deepseek × 7（无降级）
knowledge.t 落在所属 segment 区间内：31/31，OUT_OF_RANGE=0
claim 关联不到 resource 的：0（orphan_claims=0）
```

逐条 claim 都能 `knowledge → segment → resource` 连回去，来源 URL 可打开。

## 5. 冲突数据的真实性

3 条冲突（详见 ACCEPTANCE_REPORT §5）的 a/b 双方均来自真实入库 claim，
`bNode` 指向真实存在的节点，`why` 为模型生成但可由正文核对。

## 6. 不可追溯 / 可疑数据

| 对象 | 判断 |
|---|---|
| `data/seed_*.json`（41 节点） | 演示数据，默认不加载（已验证）；仍在仓库中，属 fixture，**不作为运行证据** |
| `data/state.json` | 旧回退副本，与 SQLite 分叉（契约 C1）；验收库未使用 |
| 用户库 `data/yishi.db` 历史数据 | 本次未动，已备份到 `D:\yishi-accept-backup-20261201-2330\` |

## 7. 前端反向追踪（抽样）

| 界面 | API | 库表 | 结论 |
|---|---|---|---|
| 知识树节点数 10 | `/api/state.nodes` | `kv.state` | 一致 |
| 收藏夹 14 | `/api/state` 汇总 sources | `knowledge`/`resources` | 与 7 支视频的多来源计数一致 |
| 召回步骤与秒数 | `/api/recall` | `knowledge.t` + `segments` | 一致，链接 `?t=` 单参数 |

## 8. 未覆盖

- 未逐帧核对关键帧与画面内容（无视频比对工具）；
- 未验证长视频后半段的视觉覆盖（历史 bug 的回归仅靠单测）；
- 未对 7 支视频逐条人工核对"知识是否遗漏/过度抽象"（需领域专家）。
