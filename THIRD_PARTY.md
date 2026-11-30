# 第三方依赖与出处

本项目的原则：能原生实现的不引入，引入的写清版本、许可证、用途和改动。

## 运行时依赖

| 依赖 | 版本（实测） | 许可证 | 用途 | 是否随项目分发 |
|---|---|---|---|---|
| Python | 3.12 | PSF | 运行时 | 否 |
| ffmpeg（imageio-ffmpeg 内置） | 9.0.2 | LGPL/GPL（构建含 GPL 组件） | 截取、抽音轨、场景检测、抽帧 | 否，由 pip 装到 site-packages |
| torch (CPU) | 2.15.0+cpu | BSD-3 | funasr 推理后端 | 否 |
| torchaudio | 与 torch 匹配 | BSD-2 | 音频读取 | 否 |
| funasr | 1.4.29 | MIT（阿里达摩院） | ASR / VAD 框架 | 否 |
| modelscope | 随 funasr 安装 | Apache-2.0 | 模型下载 | 否 |
| SenseVoiceSmall（iic/SenseVoiceSmall） | master | Apache-2.0 | 中文语音识别权重（约 900MB） | 否，首次运行下载 |
| fsmn-vad（iic/speech_fsmn_vad_zh-cn-16k-common-pytorch） | master | Apache-2.0 | 语音活动检测，用来给真实时间戳 | 否，首次运行下载 |
| numpy | 2.3.5 | BSD-3 | 音频切片 | 否 |
| DeepSeek API（deepseek-chat） | 线上服务 | 商用 API 条款 | 章节标题、摘要、知识单元抽取 | 否，按量计费 |

安装命令（国内镜像）：

```powershell
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple imageio-ffmpeg funasr
```

项目本身**不修改**以上任何库的源码，只调用其公开 API。

## 数据来源

| 来源 | 用途 | 边界 |
|---|---|---|
| `api.bilibili.com/x/web-interface/view` | 标题、UP、分P、时长、封面 | 公开接口 |
| `api.bilibili.com/x/player/v2` | 公开 CC 字幕列表 | 无登录态时多数视频返回空，如返回空则走本地 ASR |
| `api.bilibili.com/x/player/playurl` | 公开可用码流（未登录通常 360P） | 不绕过任何访问控制 |
| `i1/i0.hdslb.com` 封面 | 展示 | 经本机代理加 Referer 转发 |

**不读取**浏览器 Cookie、账号凭据、登录态；**不绕过**验证码、付费墙、DRM。

## 关于题目里列出的开源项目

`github.com`、`raw.githubusercontent.com`、`huggingface.co` 在本机网络下均不可达
（TCP/TLS 超时），因此**无法 clone、无法阅读源码、无法核对许可证**。

我没有根据项目名去推断其实现，也没有在文档里声称"集成了"任何仓库。
实际做法：把它们对外声称的能力在本机逐项原生实现，并用真实视频验证。

| 项目 | 声称的能力 | 本项目对应实现 | 状态 |
|---|---|---|---|
| bilibili-video-summarizer | B站元数据、字幕、本地转写、关键帧、带时间戳摘要 | `pipeline/bili.py` `media.py` `asr.py` `chapters.py` | 原生实现并实测 |
| bili-note | 字幕优先获取、无字幕降级、图文笔记结构 | `bili.subtitles()` → `asr.transcribe()` → `knowledge` 表 | 原生实现并实测 |
| BiliSum | CLI、结构化摘要、章节时间轴、语义检索 | `tools/ingest_cli.py`、`segments`、`engine.Index` | 原生实现并实测 |
| bilibili-video-notes-skill | 抽帧、去重、OCR、图文融合 | 抽帧 + 场景去重；**OCR 未实现** | 部分 |
| video-digest-skill | 多源（视频/文章/小红书）理解 | 目前只做视频，文章/PDF **未实现** | 未做 |
| Tab Out | 浏览器信息入口、轻量交互 | 未采用；入口是 Web 工作台 + 命令行 | 未做 |

如果之后网络可用，按上面的映射逐个比对源码、补许可证清单即可，不需要推翻现有结构。

## 选型候选库（未采用，供后续调整）

[`docs/research/REFERENCE-LIBRARY.md`](docs/research/REFERENCE-LIBRARY.md) 维护一份候选池：
47 个高星开源项目（视频/视觉/姿态/ASR/OCR/本地 VLM/记忆/图谱/检索/复习），
每个带 ★、许可（代码与权重分开）、存储依赖、可替换弈识的哪个模块、以及**复核触发条件**。

它的用途不是「要引入」，而是防止两件事：**重复造轮子**，以及**因为不知道有现成的而把架构做死**。
当前明确不换的 7 个模块及理由、硬否决清单（AGPL/GPL/归档）都记在那份文档的第五、六节。

数据快照：`docs/research/reference-repos.json`（2026-11-30，api.github.com）。

## 演示数据

`data/seed_visual.json`、`data/seed_life.json` 里的 41 条知识点、72 条来源是**人工编写的演示数据**，
用于展示"收藏压缩"和"场景检索"的形状，其中 BV 号是示意，点击不一定对应真实视频。

用户自己摄入的内容全部为真实抓取，二者在库里可以区分（`resources.transcript_source`、
节点 `sources` 的 url 指向真实 bvid）。
