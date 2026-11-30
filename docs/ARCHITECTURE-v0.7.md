# 弈识 v0.7 架构与知识体系

> 2026-11-30 · 与 `docs/decisions/KNOWLEDGE-SYSTEM-ADR.md`（为什么）配套；
> 本文只讲**结构**（有什么、怎么连、数据在哪）。范围见 `docs/specs/v0.7-knowledge-system.md`。

---

## 一、一张图

```mermaid
flowchart TB
  subgraph SRC["来源（A 获取与拆分）"]
    B1["B 站链接 / 分P / 收藏夹"] --> B2["下载 → 抽音轨 → ASR → 章节"]
    B3["授权本地文件"] --> B2
    B2 --> B4["关键帧 / 证据短片 / clip.mp4 缓存"]
  end

  subgraph CLAIM["知识单元（claim）"]
    B2 --> C1["claim：一句断言 + 秒 + 帧"]
    C1 --> C2["规则分层：foundation / scenario / noise<br/>(pipeline/stratify.py)"]
    C2 --> C3["claim_variants：same / near 双条保留"]
  end

  subgraph CORE["可迁移核（侧车，未落库）"]
    C3 --> K1["data/core_extract.jsonl<br/>动作/效果/参数/条件"]
    K1 --> K2["data/core_groups.json<br/>15 个候选核 + 反例"]
    K2 --> K3["粒度：三元组〈动作,效果,条件〉"]
  end

  subgraph TAX["分类与黑话（v0.7）"]
    C2 --> T1["六要素：光色/光学/构图/视点/表现/时刻清晰"]
    T1 --> T2["三层：手段 → 可观测效果 → 感受(vibe)"]
    T2 --> T3["data/jargon.json（多领域黑话）"]
    T3 --> T4["GET /api/jargon：本视频命中 + 全局置灰"]
  end

  subgraph USE["使用（召回 / 组合 / 内化）"]
    C3 --> U1["POST /api/intent：意图 → 有序路径（已上线）"]
    T4 --> U1
    K2 --> U2["组合：槽位装配 + 三条硬规则（规划中）"]
    U1 --> U3["evidence：practice / transfer（规划中）"]
    U2 --> U3
    U3 --> U4["mastery 四档 + P/N/G 量化"]
  end

  U1 -.回跳.-> B4
```

---

## 二、知识体系的五层（从证据到能力）

| 层 | 单位 | 存在哪 | 生命周期 | 谁写 |
|---|---|---|---|---|
| L1 证据 | 视频 + 秒 + 帧 + 证据短片 | `data/resources/<rid>/` | 永久（除非删资源） | 摄入流水线 |
| L2 claim | 一句断言 + 出处 | `knowledge` 表 | 长期，可下沉 | 抽取 + 人工 |
| L3 核 | 〈动作,效果,条件〉+ 参数 | `data/core_*.json`（侧车） | 候选 → 确认 | 离线一次 + 人工 |
| L4 组合 | 槽位方案（机位→焦距→构图…） | 只读装配，暂不落库 | 每次查询现算 | 规则 |
| L5 内化 | 实践/迁移证据 + 掌握度 | `evidence` + `knowledge.mastery` | 随实践变化 | 用户 |

**为什么这么分**：L2 是唯一能回跳视频的单位（证据约束）；L3 允许跨视频聚合但**不替换 L2**（D4）；
L4 只装配不创造事实（D5）；L5 用证据而不是次数（D6）。

---

## 三、模块地图

| 文件 | 职责 | 对应决策 |
|---|---|---|
| `pipeline/bili.py` `media.py` `asr.py` `chapters.py` | 获取、ASR、切章 | D1（A 的接口） |
| `pipeline/stratify.py` | 规则分层 + 变体判定 + 噪声 | D2 / D3 |
| `pipeline/run.py` | 摄入编排，末尾自动分层 | D2 |
| `intent.py` + `server.py` | 意图召回、`/api/intent` `/api/variants` `/api/strata` | 召回 v1 |
| `tools/extract_cores.py` `llm_group_cores.py` | 核候选抽取与归并（离线） | D4 |
| `data/core_groups.json` | 15 个候选核 + 3 条反例 | D4 |
| `data/jargon.json` + `app/jargon.py` + `/api/jargon` | 多领域黑话 + 渐进披露 | D9 / D10 / D11 |
| `.agents/skills/photo-taxonomy/` | 三层标注手册（给后续 agent） | D7 / D8 |
| `exp/` | 实验与报告生成（不参与依赖白名单） | — |

---

## 四、数据资产

| 路径 | 内容 | 是否入库 |
|---|---|---|
| `data/yishi.db` | resources / segments / knowledge / claim_variants / evidence / events | 否（本地） |
| `data/core_extract.jsonl` | 106 条 claim 的四元组 | 是（可复现） |
| `data/core_groups.json` | 15 个候选核 | 是 |
| `data/jargon.json` | 多领域黑话词典 | 是 |
| `data/vibe_decompose.json` | 16 条 vibe 拆解 | 是 |
| `docs/research/img/` `docs/research/*.png` | 报告配图（真实帧 / 渲染图） | 是 |

---

## 五、v0.7 的边界（明确不做什么）

1. **不改库**：v0.7 只加 JSON 与只读接口；L3 落库要等盲测（D4）。
2. **不做组合执行器**：只做槽位装配（D5）。
3. **不做五档 mastery**：只加 `evidence.kind`（D6）。
4. **不接 `app/web`**：原型页在 `docs/research/`。
5. **不自动发现黑话**：先人工补词（D11）。

---

## 六、一步步的思考过程（为什么是这个结构）

1. **先定度量**：B 的度量（图数/费用/覆盖）能一次跑出来，所以先做 B（D1）。
2. **再定单位**：claim 是能回跳视频的最小单位，所有上层都不能脱离它（L2 约束 L3/L4）。
3. **发现单位不够用**：同一动作跨场景要复用 → 引入核，但**只做侧车**，因为规则聚类实测 0 组、语义归并不可靠（D4）。
4. **发现核不够用**：复杂任务要拼多个核 → 引入组合，但**只做装配**，因为边数据不可靠（D5）。
5. **发现分类不够用**：核只能描述"动作"，描述不了"要什么感觉" → 引入三层与 vibe，但**必须绑帧**（D7/D8）。
6. **发现黑话是入口**：用户不会说"视点"，会说"俯拍" → 用黑话做词典，但**每条必须有可验证判据**（D9）。
7. **发现展示会过载**：全量置灰 vs 只讲一条都不对 → 渐进披露（D10）。
8. **发现领域会扩散**：其他视频有自己的黑话 → 按 domain 分组、共享三层模型（D11）。

每一步都是「现有结构解释不了新现象 → 补一层最小结构 → 先不落库」。

---

## 七、路线

| 阶段 | 内容 | 状态 |
|---|---|---|
| M0 | 核候选（15 组）+ 六要素 + 三层 + 黑话词典 | ✅ 本次 |
| **v0.7** | 多领域黑话 + 渐进披露接口 + 原型 + 测试 | 进行中 |
| M1 | 组合装配（只读） | 待 |
| M2 | 盲测 60 题 + 迁移证据 | 待 |
| M3 | 核落库 / 四要素量化上线 | 仅在 M2 通过后 |
