# 摄入（ingest） 规格

实现：`app/pipeline/bili.py`（链接 / 元数据 / 字幕 / 播放流）、`app/pipeline/run.py::_run`（拉流 → 转写 → 入库）、`app/pipeline/asr.py`（本地转写）、`app/server.py::create_resource`（`POST /api/resources`）、`tools/ingest_cli.py`。

## 目标

把一条 B 站分享（整段分享文本、`b23.tv` / `bili2233.cn` 短链、BV/av 号）变成可检索的资源：解析元数据与分 P → 截取前 N 秒公开流 → 取得带时间戳字幕（平台 CC 优先，缺失时本地 SenseVoice）→ 写入 `resources` / `segments` / `knowledge` 与事件日志；失败如实写 `status=error`，不假装成功。

## 非目标

- 不读 Cookie，不绕过登录 / 充电 / 付费 / 地区限制。`bili.py` 只带 `User-Agent` 与 `Referer`，`HEADERS` 里没有 Cookie；`playurl` 固定 `qn=32&fnval=1&fnver=0&fourk=0`，未登录通常只有 ≤480P。
- 不做整片下载：`seconds` 默认 420，Web 只给 180 / 420 / 900 三档（`app/web/index.html` 的 `#res-len`）；`run._run` 里 `dur = min(probe["duration"] or max_seconds, max_seconds)`。
- 不做断点续传、分段拉取、失败重试队列。`media.grab` 一次 ffmpeg `-t` 截取，失败只退回一次转码。
- 不支持一次摄入多条 P：一 P 一资源；`page` 由请求或 `info.default_page` 决定，其余 P 要再发一次请求。
- 不支持重跑已完成的资源：同 `(bvid,page)` 且 `status ∈ {done,running}` 直接返回 `duplicate=True`；换 `seconds` 也不会重跑。
- 不支持本地视频文件、专栏、动态、直播、番剧：`bili.view` 只认 BV/av；`server._friendly` 明说专栏 / 动态 / 直播链接不行。
- 不做 OCR、画面字幕识别、说话人分离、人工校对：字幕只有平台 CC 或 ASR 两条来源。
- 不做多语言 ASR：`asr.transcribe` 固定 `language="zh"`。
- 不做多清晰度 / 转码分发：只存一份截取后的 `clip.mp4`。

## 方案

### 链路（实际调用顺序）

1. `POST /api/resources` → `Handler.create_resource`：先 `store.log("intake", ...)`，再 `bili.view(url)`。
2. `bili.view`：`parse_ids` → `resolve(extract_url(url))` → `api.bilibili.com/x/web-interface/view`；返回 `pages`、`default_page`、`bvid`、标题 / UP / 封面 / 时长 / 播放 / 点赞 / 分区等。
3. 选 P 与长度：`page = int(body.page or info.default_page or 1)`；`part = next((p for p in pages if p["page"] == page), pages[0])`；`seconds = float(body.seconds or 420)`。
4. 查重：`store.find_resource(bvid, page)`；命中 `done/running` → `{"ok": true, "duplicate": true, "status": ...}`。
5. `store.create_resource(meta, page)` 写 `resources(status=queued)` 并建 `data/resources/<rid>/frames/`；`threading.Thread(target=pipeline_run.process, args=(rid, seconds))` 后台跑，接口立即返回 `{ok, id, duplicate, page}`。
6. `run._run`：CC 字幕 → `playurl` → `media.grab` → `media.probe` →（无字幕时）`to_wav` + `asr.transcribe` → 章节 / 视觉 / LLM / 关键帧 / 知识 → `graft` 入树。
7. `run.process` 捕获所有异常：`status="error"`、`error="{类型}: {消息}"`、`store.log("error", ...)`。
8. 成功：`status="done"`、`stage="完成"`、`progress=100`，同时写 `chapters/knowledge/added/merged/conflicts/quality`。

### 链接解析（`bili.py`）

- 分享文本：`URL_RE = https?://[^\s\u4e00-\u9fa5，。！？、；：）】》」』]+`；`extract_url` 取第一个匹配并 `rstrip("）)。，,、；;】」』\"'")`。
- 无 scheme 的短链：`BARE_RE` 匹配 `b23.tv|bili2233.cn|bilibili.com|m.bilibili.com/...`，补 `https://`。
- 单独 BV 号：文本 ≤40 字时补成 `https://www.bilibili.com/video/<BV>`；否则原样返回，交给 `view` 报错。
- 短链展开：`resolve` 只对 `SHORT_HOSTS = ("b23.tv", "bili2233.cn")` 发请求，取 `resp.geturl()`；异常时返回补好 `https://` 的原串，不抛错。
- ID：`BV_RE = (BV[0-9A-Za-z]{10})`、`AV_RE = (?:av|AV)(\d+)`；`?p=` 解析为 `int`。
- 元数据：`view` 在接口 `code != 0` 时抛 `BiliError(f"接口返回 {code}: {message}")`；没有 BV/av 时抛 `BiliError("没认出 BV 号或 av 号")`。
- 字幕：`subtitles` 打 `x/player/v2`，返回 `items[{lan, lan_doc, url, ai}]`；没有字幕时 `ok=False, need_login=True`。`fetch_subtitle_json` 只保留 `text` 非空的 cue。
- 播放流：`playurl` 打 `x/player/playurl`，取 `durl[0]`；无 `durl` 抛 `BiliError("没有直接可用的视频流")`。
- 拉流：`run.py` 直接 `media.grab(stream["url"], clip, max_seconds, headers=STREAM_HEADERS)`（`-c copy`，失败退回 libx264/aac）；`bili.download` 是等价封装，其中 `max_seconds` 分支转 `media.grab`，`max_bytes` 分支在流水线里未被使用。

### 转写（`run._run` + `asr.py`）

- 平台 CC 优先：取 `subtitles["items"][0]`（不按 `lan` 挑语言），`fetch_subtitle_json` 成功则 `transcript_source="bilibili-cc:<lan>"`。
- CC 为空才走本地：
  - `media.to_wav`：16k、单声道、`pcm_s16le`；
  - `asr.transcribe`：`fsmn-vad` 分段（`max_single_segment_time=30000`）→ 逐段 SenseVoice（`language="zh"`、`use_itn=True`），丢弃 <0.25 秒的段；
  - `_merge`：上一句没有句末标点（`。？！?!；;…`）且 <42 字时合并，丢弃 <2 字的 cue；
  - VAD 无段时 `_fallback`：整段识别、按标点切句、按字数比例分配时间（近似时间戳）；
  - `transcript_source="local-asr:sensevoice-small"`。
- 两条都拿不到 → `RuntimeError("没有拿到任何字幕，也识别不出语音内容")`。
- 中间产物落盘：`transcript.json`（`{source, cues}`）、`chapters.json`、`vision.json`、`clip.mp4`、`audio16k.wav`。

### 入库

- `store.add_segment`：`idx/title/start/end/summary/text/keywords/frame/storyboard`。
- `store.add_knowledge`：`name/statement/kind/t/keywords/domains`；claim 归并见 `claim-merge.md`。
- `resources.status` 取值：`queued` → `running` → `done` / `error`；`stage` / `progress` 由 `store.update_resource` 中途刷新，前端轮询 `GET /api/resources/<id>` 读取。
- 事件类型：`intake`、`queue`、`vision`、`llm`、`ingest`、`error`、`warn`。
- 只拿到试看片段时写 `warn`：`reported = meta.part_duration or meta.duration`；当 `dur < reported*0.75` 且 `|dur - seconds| > 5` 时提示"后面的内容无法访问"。
- `resources.duration` 被改写成实际拿到的秒数（`min(probe.duration, max_seconds)`）；原片长保留在 `meta` JSON 里。

### 选型（补做，本次不改代码）

| 路线 | 结论 | 依据（2026-11-30 运行 `gate.py oss`） |
|---|---|---|
| 现状：标准库 `urllib` 直连公开接口 + `media.grab` 截取 | 保留 | 只依赖已登记包；行为可逐函数验收 |
| `yt-dlp/yt-dlp` | 待评估 | 综合 0.89，建议"直接用 / 薄封装"；许可 Unlicense 被记 0.5；引入需先登记 `deps.allow.json` |
| `HFrost0/bilix` | 否 | 综合 0.52；最近提交 801 天前，维护停滞 |
| `Nemo2011/bilibili-api` | 否 | 综合 0.30；仓库已归档，许可 `NOASSERTION` |
| Selenium / 浏览器自动化抓取 | 否 | 重、易碎；且容易滑向绕过登录态，与"不绕访问控制"冲突 |

结论：当前实现是能用的薄封装，但不是按"优先开源"流程选出来的。按新规，整片下载 / 多清晰度应优先评估 yt-dlp 薄封装，先改白名单与测试再换；本 spec 只补文档，不换库。

### 已知限制

- CC 只取 `items[0]`，可能是 AI 字幕或非中文轨；没有按 `lan_doc` 选择。
- `_fallback` 的时间戳按字数估算，但 `transcript_source` 仍标 `local-asr:sensevoice-small`，前端无法区分。
- ASR 模型默认 `C:\Users\DuanJu\yishi-models\sensevoice`（可用 `YISHI_ASR_MODEL` 覆盖），首次约 900MB；`asr.available()` 存在但流水线没调用，模型缺失时以异常形式失败。
- `queued` / `error` 状态不参与查重：重复提交会多插一条资源；只有 `done/running` 去重。
- 不支持"整片"开关：`max_seconds` 是硬截断；`media.grab` 的 `-c copy` 在部分流上会失败并转码，耗时不可控。
- `bili.download` 与 `run.py` 的实际拉流路径重复，`download` 的 `max_bytes` 未被流水线使用。
- 重跑错误资源时若 `clip.mp4` 已存在且 >1KB 会直接复用，不重新拉流；`audio16k.wav` 同理。
- `parse_ids` 的类型注解是 2 元组，实际返回 3 元组（`bv, av, page`）。

## 验收

函数级检查（`bili.*` 目前没有直接单测，以下可 REPL / CLI 复核）：

- [ ] `bili.extract_url("【标题…】 https://bili2233.cn/HePSbDD")` → `https://bili2233.cn/HePSbDD`；`bili.extract_url("BV1xx411c7mD")` → `https://www.bilibili.com/video/BV1xx411c7mD`。
- [ ] `bili.resolve("b23.tv/xxxx")` 返回跳转后的长链；连接失败时返回补好 `https://` 的原串，不抛异常。
- [ ] `bili.parse_ids("https://www.bilibili.com/video/BV1xx411c7mD?p=3")` → `("BV1xx411c7mD", None, 3)`。
- [ ] `bili.view` 对 `bilibili.com/read/...` 抛 `BiliError("没认出 BV 号或 av 号")`；对接口 `code != 0` 抛 `BiliError`。
- [ ] `bili.subtitles` 无 CC 时返回 `ok=False, items=[], need_login=True`。
- [ ] `Handler.create_resource`：同 `(bvid,page)` 且 `status ∈ {done,running}` → `duplicate=True`；`seconds` 缺省 420。
- [ ] `run.process` 捕获异常后 `store.get_resource(rid)["status"] == "error"`，`error` 以异常类型开头。
- [ ] `run._run` 成功路径至少经过 `读取视频信息 4 → 拉取视频流 18 → 切分章节 76 → 并入智慧树 96 → 完成 100`；有 CC 时多 `读取成片字幕 10`，无 CC 时多 `抽取音轨 26` / `本地识别 32..66`。
- [ ] `python tools/ingest_cli.py "<分享文本>" --seconds 60` 打印 `subs=bilibili-cc:*` 或 `local-asr:sensevoice-small`，且 `chapters ≥ 1`。

回归与契约：

- [ ] `python -m pytest tests -q` 全绿（当前 51 passed；`test_resources_list_and_detail` 覆盖资源落库后的读取）。
- [ ] 端到端重灌同一条链接：第二次返回 `duplicate=True`，不新增 `resources` 行。

> `bili.extract_url` / `resolve` / `parse_ids` / `view` 尚无直接单测；补 `tests/test_bili.py` 后本节前四条应转为自动断言。

## 依赖

无新增依赖。运行时用到的包均已在 `deps.allow.json`：

| 包 | 用途 | 许可证 |
|---|---|---|
| `imageio_ffmpeg` | `media.grab` / `to_wav` / `probe` 的 ffmpeg 二进制 | BSD-2-Clause |
| `funasr` | 本地 SenseVoice ASR（`asr.py`） | MIT |
| `numpy` | `asr.read_wav` 把 wav 转 float32 | BSD-3-Clause |
| `modelscope` | 仅 `tools/setup_models.py` 首次拉权重；流水线不 import | Apache-2.0 |

`deps.allow.json` 不变。

## 变更记录

- 2026-11-30 补写历史功能 spec（原实现无 spec）
