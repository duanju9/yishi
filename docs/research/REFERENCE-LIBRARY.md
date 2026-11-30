# 选型参考库（Reference Library）

> 用途：这份表是**后续做架构选型调整时的候选池**，不是「要引入的清单」。
> 取数：`★` / 许可 / 最近提交来自 **api.github.com 快照（2026-11-30）**，脚本 `exp/ref_snapshot.py`，
> 原始数据 `docs/research/reference-repos.json`；标「—」的是本机 API 限流（60 次/小时/IP）未取到，
> 许可与活跃度取自仓库 LICENSE 原文与仓库页（子代理核对），**不编造数字**。
> ⚠️ 星数会变，**真正选型时先跑 `python tools/gate.py oss owner/repo` 拿实时分**（本机当前 403 限流，恢复即可用）。

---

## 一、怎么用这张表

按 `AGENTS.md` 第六节的判定顺序：内部组件 → 成熟开源 → 薄封装 → 自研。
这张表只回答第三步之前的两个问题：

1. **有没有现成的**（有，就基本不自己写）；
2. **接进来代价是什么**（要外接什么服务？许可传染吗？权重能不能商用？）。

每行都写了「可替换弈识的哪一块」。**看到「可替换点」对上你正在痛的地方，再去跑 `gate.py oss` 复核**；
对不上就跳过，不要因为星多就引入。

## 二、三条铁律（比星数重要）

1. **代码许可 ≠ 权重许可。** Whisper 明示代码与权重都是 MIT；MiniCPM-V 权重也是 Apache-2.0；
   但 LLaVA 代码 Apache-2.0、权重随 Vicuna（Llama 2 系）走；InternVL 模型卡写 MIT、ModelScope 元数据写 apache-2.0，
   **两处冲突**。法务看权重页，不看仓库徽章。
2. **自带二进制 = 你成了分发者。** FFmpeg 默认 LGPL-2.1+，但常见第三方包开了 `--enable-gpl`（x264/x265）后整包变 GPL；
   开 `--enable-nonfree` 的二进制**不可再分发**。弈识现在依赖 `imageio-ffmpeg` 自带二进制，必须随附 LGPL 声明与可替换说明。
3. **AGPL 有两个入口。** `ultralytics` 一眼是 AGPL；`openpifpaf` 在 GitHub 徽章上是 NOASSERTION，
   但 LICENSE 原文是 AGPL-3.0-or-later。两者 `pip install` 就进依赖树。

---

## 三、视频 / 视觉 / 姿态 / ASR / OCR / 本地 VLM

| 仓库 | ★ | 许可（代码 / 权重） | 干什么（机制） | 系统依赖 | 可替换弈识的哪一块 | 坑 |
|---|---|---|---|---|---|---|
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) | 5,703 | BSD-3 / 无权重 | 逐帧 HSV 均值差或内容感知阈值 → 切点时间码 | ffmpeg+OpenCV，纯 CPU | `vision.probe` 的切点算法 | 长视频逐帧解码慢；渐变要调阈值 |
| [FFmpeg](https://github.com/FFmpeg/FFmpeg) | 68,489 | LGPL-2.1+ 或 GPLv2+（看构建）/ 无 | demux/decode/filter/encode | 每平台 40–80MB 二进制 | `media.py` 全部 | 构建选项决定许可；自带即分发 |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | 93,495 | Apache-2.0 / 权重逐模型未确认 | DB 检测 + CRNN/SVTR 识别 | 需 paddlepaddle（重） | 字幕带 OCR（v0.7 计划） | paddle 与 numpy/opencv 版本冲突多 |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) | 8,669 | Apache-2.0 / ONNX 模型另确认 | 用 onnxruntime 跑 PaddleOCR 转出的 det+cls+rec ONNX | 只要 onnxruntime | 同上，**优先这个**（免 paddle） | 转换后精度略降 |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) | 37,953 | Apache-2.0 / `.task` 模型卡未逐字确认 | 计算图串流跑姿态/手势/分割轻量模型 | C++ 核心 + 含原生库 wheel | **v2 姿态层**（已实测） | 中文路径打不开模型；Solutions API 边缘化 |
| [mmpose](https://github.com/open-mmlab/mmpose) | 8,097 | Apache-2.0 / 权重未确认 | RTMPose/RTMO 等配置驱动姿态 toolbox | mmcv/mmengine 编译型，绑 torch | 多人/遮挡场景替代 MediaPipe | 最后提交 2025-08；安装痛苦 |
| [pyskl](https://github.com/kennymckormick/pyskl) | 1,271 | Apache-2.0 / 未确认 | ST-GCN、PoseC3D 等骨骼动作分类 | mmcv+mmdet+mmpose 全家桶 | 姿态序列分类（不是检测） | 研究型，依赖连环 |
| [ultralytics](https://github.com/ultralytics/ultralytics) | 63,876 | **AGPL-3.0** / 官方权重另售 | YOLO 检测/分割/姿态/跟踪统一 API | torch（+CUDA） | —（许可不合规） | 网络服务即传染 |
| [openpifpaf](https://github.com/openpifpaf/openpifpaf) | 1,265 | **AGPL-3.0-or-later** / 未确认 | 复合场一次前向出多人关键点 | torch，CPU 可跑 | —（许可不合规） | 徽章显示 NOASSERTION，别被骗；2024-08 停更 |
| [openai/whisper](https://github.com/openai/whisper) | 113,805 | MIT / **MIT** | 30s 滑窗 encoder-decoder 转写 | torch + ffmpeg | `asr.py` 的多语种替代 | 无 VAD，长音频重复幻觉 |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | 55,687 | MIT / MIT | ggml 量化的 C/C++ Whisper，带 server | 纯 C/C++，GGUF 75MB–3GB | 离线/低配部署 | 量化有损 |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | 27,126 | MIT / 转换版权重 | CTranslate2 int8 重实现 | ctranslate2 wheel | 英文/多语种 ASR 替代 FunASR | CUDA/cuDNN 版本敏感 |
| [whisperX](https://github.com/m-bain/whisperX) | — | BSD-2 / pyannote 权重另有许可 | faster-whisper + wav2vec2 对齐 + 说话人分离 | torch + pyannote；**权重需 HF token** | 词级时间戳/说话人 | 需要登录态与联网，违反「本地优先」 |
| [FunASR](https://github.com/modelscope/FunASR) | 21,174 | MIT / ModelScope 逐模型 | Paraformer/Conformer + VAD + 标点流水线 | torch + modelscope | **`asr.py` 现状**（已实测） | 模型分发依赖 ModelScope 域 |
| [silero-vad](https://github.com/snakers4/silero-vad) | 10,799 | MIT / 同仓模型 | 2MB CNN 逐帧判语音/静音 | onnxruntime 或 torch | `asr.vad_segments` 的备选 | 只给边界 |
| [Qwen3-VL](https://github.com/QwenLM/Qwen3-VL)（Qwen2.5-VL 已重定向到此） | 20,274 | Apache-2.0 / 权重未确认 | ViT+LLM 图文视频理解、grounding、OCR | torch + `trust_remote_code` | 本地视觉复核的备选 | 8B≈16–24GB 显存；HF 本机不可达 |
| [InternVL](https://github.com/OpenGVLab/InternVL) | 10,173 | MIT / 模型卡 MIT vs ModelScope apache-2.0 **冲突** | 448 tile 动态分辨率 + Qwen2.5 语言塔 | torch + flash-attn，8B 需大显存 | 同上 | 许可两处不一致；2025-09 停更 |
| [MiniCPM-V](https://github.com/OpenBMB/MiniCPM-V) | — | Apache-2.0 / **权重 Apache-2.0** | 8B 端侧 MLLM，多帧压成 64 token | torch + transformers；权重 8.7GB | 端侧视觉复核首选候选 | 视频示例依赖 decord |
| [LLaVA](https://github.com/haotian-liu/LLaVA) | 25,096 | Apache-2.0 / **权重非 Apache**（Vicuna/Llama2 系） | 视觉指令微调参考实现 | torch，7B≈14GB | — | 许可与代码不同；2024-08 停更 |
| [vLLM](https://github.com/vllm-project/vllm) | 97,887 | Apache-2.0 / 不提供权重 | PagedAttention 高吞吐推理服务 | **实质需 NVIDIA GPU** | 批量跑本地 VLM | 无 GPU 基本不可用 |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | — | MIT / 不提供权重 | GGUF 量化的 C/C++ 推理 | 可纯 CPU | 本地 VLM 运行时（低配） | 多模态要另配 mmproj |
| [ollama](https://github.com/ollama/ollama) | 188,595 | MIT / 不提供权重 | 本地模型运行时 + REST API | 常驻服务 + 数 GB 存储 | 本地 VLM 运行时（最省事） | 作为库嵌入不如调 API |
| [PyAV](https://github.com/PyAV-Org/PyAV) | 3,352 | BSD-3 / 无 | Cython 直绑 FFmpeg 库 | 自带 FFmpeg wheel | 精确 seek / 逐帧解码 | 与 FFmpeg 版本强耦合 |
| [moviepy](https://github.com/Zulko/moviepy) | 15,240 | MIT / 无 | 剪辑对象抽象，底层调 ffmpeg | 需系统 ffmpeg | 证据短片拼接（不推荐长视频） | 逐帧 Python，慢且吃内存 |
| [decord](https://github.com/dmlc/decord)（注意不是 facebookresearch） | — | Apache-2.0 / 无 | 按帧索引随机访问的批量解码 | 预编译 wheel | 训练式批量取帧 | 2024-07 停更；wheel 平台少 |

## 四、记忆 / 知识图谱 / 检索 / 复习

| 仓库 | ★ | 许可 | 干什么（机制） | 存储依赖 | 可替换弈识的哪一块 | 坑 |
|---|---|---|---|---|---|---|
| [graphiti](https://github.com/getzep/graphiti) | 33,198 | Apache-2.0 | 时序知识图谱：episode→entity→community，边带真值区间 | **必须图库**（Neo4j/FalkorDB/Kuzu/Neptune），没有 SQLite 后端 | 双时态模型的**参考**（不引入） | SQL 全是 Cypher；三条时间轴极易混用 |
| [mem0](https://github.com/mem0ai/mem0) | 69,662 | Apache-2.0 | 抽事实 → 与近邻比对 → ADD/UPDATE/DELETE/NONE | 默认 **Qdrant**（路径写死 `/tmp`），另需 LLM key | 冲突处理 prompt 的**写法参考** | 2026-04 已改 ADD-only，撤销合并没现成实现 |
| [letta](https://github.com/letta-ai/letta) | 25,597 | Apache-2.0 | MemGPT 式分层记忆（core/archival/recall） | SQLite 默认，可换 PG | 分层思想的**参考** | **本仓已不是源码仓**：README 指向 `letta-code`，V1 server 进 archive |
| [cognee](https://github.com/topoteretes/cognee) | — | Apache-2.0 | remember/recall/improve/forget 四动词 + 图/向量/关系三件套 | 图库+向量库+关系库 | — | 开放核心：单 Postgres 全栈是 demo，生产版授权 |
| [A-MEM](https://github.com/WujiangXu/A-mem) | — | MIT | 每条记忆带关键词/上下文/标签，LLM 判是否「进化」近邻 | 无 DB（pickle + .npy） | 结构化 note + 反向链接 | 进程退出即靠 pickle；每次 add ≥2 次 LLM |
| [HippoRAG](https://github.com/OSU-NLP-Group/HippoRAG) | — | MIT | OpenIE 建图 + Personalized PageRank 多跳检索 | 本地 Parquet + 可选向量库 | PPR 的召回直觉 | 换模型即索引作废（显式拒绝迁移）；要 GPU |
| [basic-memory](https://github.com/basicmachines-co/basic-memory) | 4,783 | **AGPL-3.0** | Markdown 当真相源 + SQLite 索引 + MCP | SQLite + 本地目录，无向量库 | 「文件为真相」的对照 | AGPL：网络提供服务即触发 |
| [khoj](https://github.com/khoj-ai/khoj) | 38,294 | **AGPL-3.0** | 个人第二大脑：索引 + 语义搜索 + 定时任务 | **强制 Postgres+pgvector**，四容器 | —（形态可对照，不引入） | AGPL；2026-08 后明显落后 |
| [kuzu](https://github.com/kuzudb/kuzu) | 4,021 | MIT | 嵌入式属性图库，Cypher + 向量 + 全文 | 单文件嵌入式 | 真要多跳图查询时的**唯一内嵌选项** | **已归档**（2025-10-10 最后提交） |
| [neo4j](https://github.com/neo4j/neo4j) | 17,514 | **GPL-3.0** | 图库服务端 + Cypher | JVM 独立进程 | — | 分发才传染；Community 版无热备 |
| [FalkorDB](https://github.com/FalkorDB/FalkorDB) | 10,569 | **SSPL-1.0 或 AGPL-3.0 二选一** | Redis 模块式图库（GraphBLAS） | 需 Redis | — | SPDX 显示 NOASSERTION；SSPL 非 OSI |
| [sqlite-vec](https://github.com/asg017/sqlite-vec) | 8,290 | Apache-2.0 | SQLite 向量检索扩展（`vec0` 虚拟表） | 就一个 SQLite 文件 | **检索召回不够时的第一选择** | 长期 pre-v1，API 会变；以暴力扫描为主 |
| [faiss](https://github.com/facebookresearch/faiss) | 41,978 | MIT | IVF/HNSW/PQ 向量索引库 | 内存 + 自己序列化 | 大规模向量（>10 万条） | 是库不是数据库：无元数据/事务/并发写 |
| [hnswlib](https://github.com/nmslib/hnswlib) | — | Apache-2.0 | header-only HNSW | 内存 + 手动 save/load | 轻量近邻 | 删除靠标记；要 C++ 编译 |
| [usearch](https://github.com/unum-cloud/usearch) | — | Apache-2.0 | 多语言近邻图，支持 RAM/VRAM/NVMe | 单文件索引 | 10 万–100 万条 | 索引格式对版本敏感 |
| [chroma](https://github.com/chroma-core/chroma) | — | Apache-2.0 | 嵌入式/服务两用向量库 | 本地目录或服务 | — | 早期多次破坏性 schema 变更 |
| [lancedb](https://github.com/lancedb/lancedb) | — | Apache-2.0 | Lance 列存上的嵌入式向量库 | 本地目录 | 需要版本化/过滤的向量 | 格式由 Lance 锁定 |
| [FlagEmbedding](https://github.com/FlagOpen/FlagEmbedding) | — | MIT（代码）/ **权重逐个看 model card** | BGE 嵌入/重排 | 无 DB；权重从 HF 拉 | 中文语义召回 | 权重许可独立于代码，部分非商用 |
| [sentence-transformers](https://github.com/UKPLab/sentence-transformers) | — | Apache-2.0 | 嵌入/检索/重排统一封装 | 无 DB；拉权重 | 接任意嵌入模型的胶水 | 依赖 torch 全家桶 |
| [tantivy](https://github.com/quickwit-oss/tantivy) | — | MIT | Rust BM25 全文检索 | 本地索引目录 | SQLite FTS5 不够时的替代 | Python 侧只有第三方绑定；中文要自备分词 |
| [py-fsrs](https://github.com/open-spaced-repetition/py-fsrs) | 542 | MIT | 纯 Python FSRS 调度器（21 参数、desired_retention） | 无 DB，自己存 | **复习间隔**（现在是写死的档位） | 只支持 UTC；不给表结构 |
| [fsrs4anki](https://github.com/open-spaced-repetition/fsrs4anki) | — | MIT | Anki 内的 FSRS 实现与参数优化 | 读 Anki 集合 | 参数优化参考 | 强绑 Anki revlog，不是通用库 |

---

## 五、映射到弈识模块：本次决定 + 复核触发条件

> 这张表是「现在不换」的正式理由，也是「什么时候该回来重看」的开关。
> 触发条件成立时，先跑 `gate.py oss`，再改 spec，别直接在对话里换。

| 弈识模块 | 现在 | 候选 | 本次决定 | 复核触发条件 |
|---|---|---|---|---|
| `pipeline/bili.py` 获取 | 自写 urllib + 公开接口 | yt-dlp（Unlicense）/ bilix（Apache-2.0，停更）/ BBDown（MIT，归档） | **保留自写**：薄、可控、能明确说「拿不到」 | 需要多 P 批量 + 1080P + 断点续传，且公开接口开始大面积失败 |
| `pipeline/media.py` 抽帧 | ffmpeg 命令 | PyAV（BSD-3）/ decord（Apache-2.0，停更） | 保留 | 需要精确到帧的 seek 或 GPU 解码（如批量姿态扫描变慢） |
| `pipeline/vision.py` 切点 | ffmpeg `scdet` | PySceneDetect（BSD-3，0.97） | 保留 | 章节边界误判被用户报上来 ≥3 次 |
| 姿态层（v2 新增） | MediaPipe（已实测） | mmpose/RTMPose（Apache-2.0）/ openpifpaf（**AGPL，排除**） | MediaPipe | 多人课堂场景或主体 <15% 画面高，检测率跌破 0.7 |
| `pipeline/asr.py` | FunASR SenseVoice | faster-whisper（MIT）/ whisper.cpp（MIT）/ whisperX（BSD-2，需 HF token） | 保留 | 需要英文/多语种，或需要词级时间戳做字幕对齐 |
| VAD | fsmn-vad | silero-vad（MIT，0.99） | 保留 | VAD 在静音/音乐段误切 |
| 字幕带 OCR（未做） | — | **RapidOCR 优先**，PaddleOCR 次选 | 待 v0.7 | 做 OCR 时直接落 RapidOCR，避免 paddle 依赖 |
| 视觉复核（v2） | deepseek-flash 视觉 | 本地 MiniCPM-V（权重 Apache-2.0）/ Qwen3-VL / ollama 运行时 | 先用云 API 把「送什么图」修对 | 单资源月成本 > ¥30 或断网要求变硬 |
| `engine.Index` 检索 | bigram TF-IDF | SQLite FTS5（内置）→ sqlite-vec（Apache-2.0）→ faiss | 保留，先上 FTS5 | 20 条场景 query 人工评测召回 <80% |
| 时态/图谱存储 | `state.json` + SQLite 表 | 自研双时态（推荐）/ kuzu（**已归档**）/ neo4j（GPL）/ FalkorDB（SSPL） | **自研双时态区间行**（V2-PLAN 2.2） | 需要 3 跳以上图查询且条数 >5 万 |
| 记忆分层 | `kv` + `mastery` | letta / mem0 / graphiti | **只借机制，不引入** | 需求变成「多 agent 共享记忆」时再评估 |
| 复习间隔 | 写死档位 | py-fsrs（MIT，542★） | 待 v2.1 | 有 ≥50 条真实复习记录（能拟合参数） |
| 证据存储 | `clip.mp4` + 帧 | 无（自己做） | 保留（实测 28–53KB/s，wav 比视频还大，必须删 wav） | 存储 >20GB 时考虑只留证据短片 |

## 六、硬否决清单（不要因其「热」而引入）

| 项目 | 原因 |
|---|---|
| ultralytics / openpifpaf | AGPL-3.0，网络服务即传染；我们要开源的正是服务端 |
| khoj / basic-memory | AGPL-3.0；且 khoj 强制 Postgres+pgvector |
| neo4j Community | GPL-3.0，随产品分发即传染；只用协议调用才安全，但我们要本地打包 |
| FalkorDB | SSPL-1.0 或 AGPL-3.0 二选一；SPDX 还是 NOASSERTION，法务风险不清 |
| kuzu | MIT 但**已归档**（2025-10-10），照抄教程等于押注死项目 |
| BBDown / bilix / bilibili-api | 归档 / 停更 / GPL 且已关停（附律师函） |
| LLaVA 权重 | 代码 Apache、权重随 Vicuna（Llama 2 系），不能只看仓库徽章 |

## 七、读表最容易踩的三个坑

1. **「装完就能跑」是假的**：graphiti 没有 SQLite 后端（全 Cypher），mem0 默认写死 Qdrant 到 `/tmp`，
   HippoRAG 换模型索引直接作废，cognee 要三库。**四个记忆框架没有一个能直接落进 SQLite-only 栈。**
2. **仓库地址会迁移**：Qwen2.5-VL 已重定向到 Qwen3-VL；`facebookresearch/decord` 不存在，实际是 `dmlc/decord`；
   Letta 本仓已不是源码仓。写进 `deps.allow.json` 的必须是**实际地址**。
3. **活跃度指标会骗人**：Letta 的 open issues 只剩 1 条不是「稳定」，是「源码搬走了」；
   kuzu 的 stars 一直在涨但已经归档。**看 `pushed_at` 与 `archived`，别看 issue 数。**

## 八、这张表怎么更新

```powershell
python exp\ref_snapshot.py        # 重新抓一遍 ★/许可/pushed_at（60 次/小时/IP，会限流）
python exp\ref_merge.py           # 把手动补的 search 快照并进去
python exp\ref_print.py           # 打印排序后的紧凑表，用来改这份文档
python tools\gate.py oss <owner/repo> --purpose "..."   # 单个仓库的正式打分（恢复后可用）
```

**未确认项**：标「—」的 15 个仓库未取到星数快照；PaddleOCR / MediaPipe / FunASR / MMPose / InternVL / Qwen3-VL 的**权重许可**
只核到模型页或第三方复核，未逐字核对官方模型卡；whisperX 的 pyannote 权重许可未核。
