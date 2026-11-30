# spec · v2-pose-evidence

> 给每条 claim 挂上**可回看的姿态/演示证据**，并把「送图」做成有预算、有停止条件的管线。
> 方案依据：`docs/research/V2-PLAN.md`（架构）与 `docs/research/v2-pose-bench.md`（实测）。
> 本 spec 只覆盖「加证据」，**不覆盖**数据模型改造（见「非目标」）。

---

## 目标

一条已摄入的视频，在**不改现有表结构、不改现有接口返回语义**的前提下，产出侧车文件 `data/resources/<id>/pose.json`，
并让 `GET /api/resources/<id>` 在返回体里**追加** `pose` 字段：每条 claim 能查到 ≤2 张真实证据帧、对应秒数、
一句姿势描述、以及「是否与同枝其它来源同姿 / 近似变体」的判定结果。预算上限内完成，超预算自动降采样。

验收口径：同一份 `pose.json` 能被阅读器直接渲染出「帧 + 秒 + 回跳」，且回跳落在正确的秒（人工抽检 20 条 ≥18 条正确）。

## 非目标

- **不加表、不加列、不改主键**：`claim_period` / `mem_log` 双时态存储属于 v2.1，另立 spec。
- **不改 `/api/resources` 的既有字段与语义**：只允许追加新字段 `pose`。
- **不改四档写入规则**（收藏/推断/辅助实践/独立实践）：属于数据模型变更，本次不做。
- **不引入多模态大模型到 `app/`**：视觉调用仍走 `pipeline/llm.py` 的 HTTP 封装，不新增 SDK。
- **不做跨视频姿态自动聚合**：实测跨视频同姿关键点距离 0.449 > 同视频近姿 0.104，关键点不可直接判同姿；
  本次只产出「候选 + 距离 + 视觉复核结论」，聚合判定仍由现有 claim 关系判定 + 人工确认完成。
- **不承诺准确率**：`docs/research/V2-PLAN.md` 第六节列出的目标是「待达标」，不是本次验收项。

## 方案

**选型结论：本地轻量姿态检测做触发 + 视觉模型做复核 + 侧车文件落地，全部复用现有组件。**

1. **量测（零 token，复用）**：`app/pipeline/vision.probe()` 出切点/冻结/逐秒运动；新增 2fps 姿态扫描，
   复用 MediaPipe Pose Landmarker（Apache-2.0，BlazePose，33 点），只在 `tools/pose_scan.py` 里用，
   **不 import 进 `app/`**。
2. **候选（预算器）**：按「主体出现段」取证据（每段开头 +0.8s、段长 >8s 再取中点），每 30s 兜底一张；
   默认上限 6 图/分钟、单资源 ≤120 图，超限降到 1 张/12s。
3. **复核（付费）**：`deepseek-flash` 视觉，整帧 640×360、`detail:low`（实测 ≈180 image tokens/图），
   结构化输出 `{subject, full_body, static, desc}`；不确定时用**更高分辨率的整帧**重送，
   **不裁切**（实测裁到人体框召回从 0.65 掉到 0.35）。
4. **停止条件**：连续 5 张判无主体 / 所有出现段已覆盖 / 预算耗尽 / 最近 20 张只新增 1 个证据。
5. **落盘**：`pose.json` 结构固定（下），`evidence/` 下放证据帧（640 宽 JPEG），不存 wav（实测 wav 9.7MB > clip 8.6MB）。

```json
{
  "schema": 1, "rid": "res_...", "scanned_at": "2026-11-30T21:00:00",
  "fps": 2.0, "subject_frames": 142,
  "segments": [{"start": 41.0, "end": 63.5}],
  "evidence": [{
    "t": 44.0, "frame": "evidence/0044.jpg", "why": "occ 41-63s",
    "desc": "站立，一手叉腰", "subject": true, "full_body": true,
    "claim_t": 40.0, "neighbor": {"rid": "res_...", "t": 176.0, "d": 0.449, "verdict": "same"}
  }],
  "variant": [{"t": 54.0, "frame": "evidence/0054.jpg", "d_parent": 0.104,
               "why": "同为站姿，膝盖更曲、重心更低"}]
}
```

**被否掉的方案**

| 方案 | 否掉的理由 |
|---|---|
| 把全部帧塞进长上下文视频模型 | 成本不可控、不可复现、给不回「哪一秒」，与 `docs/DESIGN.md` 既有判断一致 |
| 只做均匀抽帧 | 实测 $0.0044/5min，且 74% 的图是废帧（V1 送出帧里只有 26% 真有主体） |
| 关键点距离直接判同姿 | 实测跨视频「同姿」0.449 > 同视频「近姿」0.104，会同时误合并与漏合并 |
| 引入 yt-dlp / BBDown / bilibili-api | yt-dlp 与现有 `bili.py` 重复；BBDown 已归档；bilibili-api 是 GPL-3.0 且 2026-07 已关停 |
| 引入 Graphiti/Neo4j 存证据图 | 多一个服务，违背「本地优先、仅 SQLite」 |

## 验收

- [ ] `tools/pose_scan.py --rid <id>` 在 5 分钟、360P 的已摄入资源上 ≤35s 产出 `pose.json`（实测姿态扫描 25.2s/303s）
- [ ] `pose.json` 的每条 evidence 的 `frame` 文件真实存在、宽 640、能被 `/media/<rid>/evidence/xxxx.jpg` 200 返回
- [ ] `GET /api/resources/<id>` 返回体多出 `pose` 字段，其余字段与改动前逐字节一致（对同一资源做前后 diff）
- [ ] 现有 `python -m pytest tests -q` 全绿（本次不新增 app 代码，测试基线不得倒退）
- [ ] 人工抽检 20 条 evidence：点「回跳」后视频落在 `t±1.5s` 且画面里确实是该姿势，≥18 条正确
- [ ] 预算：单资源送图数 ≤ `min(6×分钟数, 120)`；超限时 `pose.json` 里有 `"budget_hit": true`
- [ ] 失败可解释：无 `clip.mp4` / 姿态全片检测为 0 / 视觉接口不可用时，`pose.json` 写 `"error"` 而不是编造证据

## 依赖

- **新增** `mediapipe`（Apache-2.0，BlazePose；模型权重同为 Apache-2.0，第三方复核）——只在 `tools/pose_scan.py` 使用，
  **必须登记进 `deps.allow.json` 后才能提交**；若判定不适合提交，则退回「独立实验环境调用」，`app/` 与 `tools/` 零新增。
- **不新增**：`Pillow`（拼图/裁切，已登记）、`imageio_ffmpeg`（抽帧，已登记）、`numpy`（关键点运算，已登记）。
- 视觉调用复用 `app/pipeline/llm.py` 的 `urllib` 封装，沿用 `YISHI_LLM_KEY`，不新增 SDK。
- 模型文件必须放**纯英文路径**（实测：MediaPipe 的 C++ 层打不开含中文的模型路径）。

## 变更记录

- 2026-11-30 初版。依据实测：6 种送图策略、36 个人工标注点、3 组配对、裁切对照。
  明确把「双时态 claim 存储」和「四档写入规则」移出本次范围（属于数据模型变更）。
