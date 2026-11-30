# 视觉预分析（visual-preanalysis） 规格

实现：`app/pipeline/vision.py`（`probe` / `keyframes` / `plan` / `plan_with` / `sheet` / `shots` / `storyboard`）、`app/pipeline/media.py`（ffmpeg 封装）、调用点 `app/pipeline/run.py` 的 4.2 段与关键帧段；调试入口 `tools/video_probe.py`。

## 目标

用 ffmpeg 在不调用任何模型的前提下量测全片（切点 / 冻结 / 逐秒帧间差异），再按"切点分 + 运动分"给每章挑 2–3 帧，并生成联系表与一格一镜的分镜图；全程零 token，理解模型（DeepSeek）只看字幕文本。

## 非目标

- 不做 OCR：`vision.py` 的模块注释提到"帧 → 本地 OCR"，但代码里没有 OCR 调用；PIL 只用于拼图。
- 不把帧喂给多模态模型：帧只落盘 jpg（给人看 / 给阅读器），DeepSeek 只吃字幕（`llm.analyze`）。
- 不做分区运动（九宫格）：只有全画面 `YAVG` 帧间差异（`tblend=all_mode=difference` + `signalstats`）。
- 不保存全分辨率帧：`probe` 缩放到宽 320；`media.frame_at` 默认 960，`run` 用 880，`storyboard` 640，`sheet` 480。
- 不做 GPU / 并行 / 分布式：单条 ffmpeg 命令，串行。
- 不做跨请求缓存或增量量测：每次 `probe` 重跑全片；`vision.json` 只在单资源目录落盘。
- 不保证切点或挑帧的语义正确：只按画面变化与覆盖锚点选，不判断"这一帧是否包含关键信息"。
- 不生成视频 / 动图 / GIF；只出 jpg。
- 不处理音频（`probe` 固定 `-an`）。

## 方案

### 量测（`vision.probe(path, scdet=0.30, width=320)`）

- 一条 filter 链跑完，不产生模型调用：
  `scale=320:-2, scdet=t=0.30, freezedetect=n=-60dB:d=2, tblend=all_mode=difference, signalstats, metadata=mode=print:file=analysis.txt`
  输出 `-f null -`，`-an`。
- Windows 路径里的冒号会破坏 filter 参数：切到 `tempfile.mkdtemp(prefix="yishi-probe-")`，用 `cwd=tmpdir`、绝对输入路径、相对文件名 `analysis.txt`。
- 解析：
  - `frame:` 行 → `t = pts_time`；
  - `lavfi.scd.score >= 0.30` → 原始切点 `{t, score}`；
  - `signalstats.YAVG` → 逐帧运动 `motion[{t, y, yavg}]`（`tblend` 之后统计的是差值画面）；
  - `freezedetect.freeze_start` → `freeze`。
- 强切点：按分数降序取 `keep_n = max(8, len(cuts) // 7)`（约前 15%），相邻至少间隔 1.5 秒，再按时间排序，最终 `strong[:120]`。
- 运动按秒压缩：同秒取均值 → `per_sec`；`motion_p95 = max(0.5, 95 分位)`。
- 返回键：`duration / frames / cuts / cut_count_raw / freeze / motion / motion_mean / motion_p95`。
- 历史教训：早期实现把逐帧运动截断到 4000 帧，391 秒视频只覆盖前 133 秒；`test_motion_covers_full_video` 就是这条回归用例（当前实现不截断）。

### 挑帧（`vision.keyframes(pb, start, end, budget=3)`）

- 覆盖锚点：`start + span*0.04`、`0.5`、`0.92`（"章节开头 / 中段 / 结尾"，各加 0.25 分）。
- 候选还包括区间内所有 `pb["cuts"]`。
- 打分 `_score_at`：`cut_norm*0.5 + mot_norm*0.5`；`cut_norm = min(1, cut.score / 1.2)`，`mot_norm = min(1, 窗口内平均运动 / max(0.5, motion_p95))`；`why` 取"切镜 / 画面变化大 / 内容变化"。
- 按分数取前 `budget`，帧间距 ≥ `MIN_GAP=2.5`；空结果回退 `start + 0.5`（`score=0`）；最后按时间排序。
- `run._run` 调 `vision.plan_with(vp, chapters, budget=2)`，不是默认的 `BUDGET=3`。

### 规划（`vision.plan_with(pb, chapters, budget=3)`）

- `uniform = max(1, max(1, int(duration)) // 2)`（传统均匀抽帧：每 2 秒一张）。
- 每章调 `keyframes`，累计 `picked_frames`；`saving = round(1 - picked_frames / uniform, 3)`。
- 输出：`{duration, cuts, frames_measured, uniform_frames, chapters:[{title,start,end,frames}], picked_frames, saving}`。
- `plan(path, chapters)` = `plan_with(probe(path), chapters)`；`run._run` 写 `vision.json` 并记一条 `vision` 事件日志（量测帧数 / 挑出帧数 / 省百分比）。

### 联系表（`vision.sheet(path, times, dest, cols=3, width=480)`）

- 用 `media.frame_at` 抽帧，PIL 以 `cols=3` 拼网格，底部写 `mm:ss` 标签，背景 `(10,12,16)`，`quality=88`。
- 没有可用帧时返回空字符串。
- 流水线里没有调用点；只有 `tools/video_probe.py` 用它出 `tools/probe-sheet.jpg`。阅读器用的是 `storyboard`。

### 分镜（`vision.shots` / `vision.storyboard`）

- `shots(pb, start, end, min_dur=0.7)`：用区间内切点把区间拆成镜头；`dur < 0.7` 的镜头并入前一个（第一个镜头过短时没有前一个，保留）。
- `storyboard(path, pb, start, end, max_frames=9, dest="", row_w=1560, cell_h=190)`：
  - 镜头数 > `max_frames` 时，先取最长的 `max_frames` 个，再按时间排序；
  - 每镜取 `min(start+0.35, max(start, end-0.1))` 的帧，宽 640；
  - 格宽 `max(46, int(cell_h*16/9*_tier(dur)))`，`TIERS = ((8.0,1.0),(4.0,0.5),(2.0,0.33),(1.0,0.25),(0.0,0.17))` → 190 格高下约为 337 / 168 / 111 / 84 / 57 px；
  - 贪心按行打包到 `row_w=1560`，格下标签 `mm:ss · {dur:.1f}s`；
  - 返回 `{ok, path, shots, shown, width, height, cells:[{t,dur,w}]}`；没有镜头时 `reason="没有镜头"`，一帧都取不到时 `reason="取帧失败"`。
- `run._run` 对每章调用 `storyboard(..., max_frames=6, dest=frames/sb_{idx:02d}.jpg)`，成功才把相对路径写进 `segments.storyboard`。
- `run._pick_frame` 优先用预分析挑出的第一帧；没有时退回 `clip_cuts` 中 ±12 秒最近的切点；再退回章节起点后 2 秒。

### 选型（补做，含欠账）

- AUDIT 已认定重复造轮子：`sheet` / `storyboard` 与 SAOS-3624 的 `dsh-video-storyboard`（616★）重复，`keyframes` 与 `dsh-see-now`（799★）重复，`probe` 与 `video-watch-plus` 重复；AUDIT 记录的 `gate.py oss` 打分是 0.92，建议"直接用"。
- 本次补打分：`Breakthrough/PySceneDetect` 综合 0.97（BSD-3，活跃），若只替换切点检测，它是最优候选。
- 结论：**标注待评估**（对应 AUDIT 整改清单第 6 条，未完成）。保留自研的理由只有两条，且都不是"别人做不了"：
  1. 输出绑定归档流程（章节边界、`vision.json`、`segments.storyboard`），不是即时看片；
  2. 零新增依赖（ffmpeg 来自已登记的 `imageio_ffmpeg`，PIL 已登记）。
  按 AGENTS 第六条，评估完成前不新增视觉功能，也不把"自研"写成选型结论；替换时应只保留适配层。

### 已知限制

- `probe` 里 `yavg` 与 `y` 都取 `signalstats.YAVG`，字段冗余；注释已说明"`tblend` 后统计的是差值画面"。
- `probe` 的临时目录 `yishi-probe-*` 不清理，长视频会累积。
- `freeze` 只存 `freeze_start`，没有结束时间 / 时长。
- `sheet` 无流水线调用点。
- `storyboard` 取帧失败的镜头被静默丢弃（`shown < shots`），不报错。
- `keyframes` 的覆盖锚点只保证"章内相对位置"，不保证落在镜头上。
- `cuts` 上限 120：切点很密的长视频，后半段切点会被截掉。
- `motion` 按秒压缩，亚秒级运动丢失。
- `vision.probe` 失败时 `run._run` 只记 `视觉预分析不可用` 日志并继续；此时没有 `vision.json`，也没有分镜图。

## 验收

- [ ] `test_motion_covers_full_video`：`pb["motion"][-1]["t"] >= pb["duration"] - 2.0`，且 `pb["frames"] > 0`。
- [ ] `test_storyboard_cell_width_follows_duration`：长镜头的 `w` 大于短镜头的 `w`。
- [ ] `probe` 返回 8 个键；`len(cuts) <= 120`；强切点两两间隔 ≥1.5 秒；`motion` 按秒覆盖到片尾（`motion[-1]["t"] >= duration - 2.0`）。
- [ ] `plan_with`：`uniform_frames == max(1, max(1, int(duration)) // 2)`，`saving == round(1 - picked_frames/uniform_frames, 3)`。
- [ ] `keyframes`：每章帧数 ≤ `budget`，帧间距 ≥2.5，且包含"章节开头"锚点（无切点时至少 1 帧）。
- [ ] `shots`：`dur < 0.7` 的镜头并入前一个；`storyboard` 的 `cells[*].w` 落在 `{337,168,111,84,57}` 量级并与镜头时长档位一致。
- [ ] `run._run` 里 `vision.probe` / `plan_with` / `storyboard` 任一失败不阻断摄入（`except` 只写日志，`vp=None` 时跳过 storyboard）。
- [ ] `test_segments_expose_storyboard_key`、`test_segment_accepts_storyboard`、`test_storyboard_is_nullable` 通过：`storyboard` 列可空、能落库、接口能读出。
- [ ] `python tools/video_probe.py <resource_id>` 能打印"量测 N 帧 / 切点 N / 挑出 N 张 / 省 N%"，并生成 `tools/probe-sheet.jpg`。
- [ ] `python -m pytest tests -q` 全绿（当前 51 passed）。

## 依赖

无新增依赖。已登记：

| 包 | 用途 | 许可证 |
|---|---|---|
| `imageio_ffmpeg` | `media.ffmpeg()` 提供 ffmpeg 二进制；`probe` / `frame_at` / `grab` 全走它 | BSD-2-Clause |
| `PIL` | `sheet` / `storyboard` 拼图（`Image` / `ImageDraw`） | MIT-CMU |

`deps.allow.json` 不变。

## 变更记录

- 2026-11-30 补写历史功能 spec（原实现无 spec）
