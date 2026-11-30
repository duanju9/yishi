# 弈识 YISHI v0.5 发布说明

> 2026-11-30 · 仓库：[github.com/duanju9/yishi](https://github.com/duanju9/yishi)
>
> 一个跑在本机的个人认知工作台：把 B 站视频拆成带真实时间戳的 claim，并入一棵会沉淀的树，在你需要时取回来。
> 这一版把「clone 下来能跑」补齐了：依赖清单、一键启动、提交前门禁。

---

## 这一版有什么

### 摄入（B 站）

- 贴链接（整段分享文本、BV/av、b23.tv 短链都行）→ 元数据 / UP / 分P / 时长。
- 字幕优先级：公开 CC 字幕 → 本地 SenseVoice ASR → SRT 导入（代码路径在，还没用真实字幕验证过，见已知限制）。B 站多数教学视频没有公开字幕，ASR 是主路径。
- 默认只处理前 7 分钟（可选 3 / 15），因为 CPU 上整段转写要等很久。
- 拉流、抽音轨、识别、切章、抽帧、入树，每个阶段都有进度和失败原因，失败不假装成功。

### 切分

- 先跑 VAD 拿到语音段落，再逐段识别，时间戳来自音频本身，不是按字数摊到时间轴。
- 按停顿 + 时长 + 话题漂移切章节；章节边界会对齐到镜头切点。
- 模型只重写章节标题和摘要，不重新切边界。

### claim

- 视频只是来源；被检索、沉淀、判冲突的单位是 claim。
- DeepSeek 读字幕抽 claim（概念 / 方法 / 原理 / 要点），失败自动退回规则抽取，流水线不中断。
- 同一件事第二次出现时只挂来源、不新建节点（`sources[]` 增加，`support` 递增）。

### 冲突

- 本片全部 claim × 同枝已有 claim，一次性交给 DeepSeek 判 same / complement / conflict。
- 矛盾的两条都保留，标成「两种说法 · 你来定」，由人裁决，不静默覆盖。
- 规则只做预筛与兜底。

### 记忆

- SQLite 七张表：`resources` / `segments` / `knowledge` / `relations` / `evidence` / `events` / `kv`。
- 智慧树以你为中心分九枝（新库的种子结构）；摄入新领域时会自动开枝。
- 节点大小、圆环、颜色分别编码来源数、掌握度、所处层级。
- 场景检索给一条有顺序的行动路径：先补地基、再给动作，每步都能点回那支视频的那一秒。
- 知识状态分「没见过 / 看过 / 懂了 / 在练 / 做出来了」，实践证据与「收藏了」分开记。

### 复习

- 表态（认可 / 部分认可 / 不认可）+ 绑定使用场景，按知识类型排复习：
  `practical` 1/3/7/15/30 天，`curiosity` 7/30/90 天。
- 记得 → 进下一档；忘了 → 回到起点。掌握度到 68 视为内化，不再提醒。
- `/api/reminders` 给出今天该复习的；`/api/calendar.ics` 可导出到手机日历。

### 分镜

- 按镜头切点拆镜头，一格一镜，格子宽度与镜头时长成正比；长镜头占满，快闪只剩很窄一格。
- 每章一张分镜图（最多 6 格），接进阅读器；没有台词的演示段单独成章，不硬抽知识。
- 视觉预分析先量测再挑帧，记录挑了多少帧、比均匀抽帧省多少。

### 工程基础设施（本版新增）

- `requirements.txt`：五个第三方包的版本下限与用途，和 `deps.allow.json` 对齐。
- `start.ps1`：自动找 Python、检查依赖 / 模型 / 密钥、端口被占用时不杀进程。
- `.githooks/pre-commit` + `tools/install_hooks.py`：提交前自动跑依赖闸门和测试。
- 测试：51 条，`python -m pytest tests -q` 全绿。
- 五道闸门见 [AGENTS.md](../AGENTS.md)。

---

## 怎么装

要求：Windows（PowerShell 5.1+）、Python 3.10+。不需要 Node、不需要预装 ffmpeg（`imageio-ffmpeg` 自带）。

```powershell
git clone https://github.com/duanju9/yishi
cd yishi

python -m pip install -r requirements.txt
# 国内网络装不动官方 PyPI 时：
# python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 可选：只影响「没有公开字幕的视频」。约 900MB，只下一次。
python tools\setup_models.py

.\start.ps1
```

打开 <http://127.0.0.1:8902>。

- 换端口：`.\start.ps1 -Port 8903`
- 如果 PowerShell 执行策略拦下脚本（提示「未对文件进行数字签名」）：
  `powershell -ExecutionPolicy Bypass -File .\start.ps1`，只对这一次生效，不改系统设置。
- 手机同局域网：`.\start.ps1 -Lan`（无认证，别在公共网络用）
- 模型路径必须是纯英文：Windows 上 sentencepiece 读不了中文路径。默认放在 `C:\Users\<你>\yishi-models`，要换用 `.\start.ps1 -ModelDir D:\models`。
- 用 `.\start.ps1` 启动时模型路径会自动指向当前用户的 `yishi-models`；如果绕过它直接 `python app\server.py`，要自己设 `$env:YISHI_ASR_MODEL`，否则会用代码里的开发机默认路径。
- DeepSeek 密钥是可选的：设 `$env:YISHI_LLM_KEY = 'sk-...'` 后启动；不设就退回规则抽取，功能不中断。
- 种子数据（41 条知识点）会随仓库带上并标注为「种子」，你自己摄入的内容全部是真实抓取。

开发（提交前门禁）：

```powershell
python tools\install_hooks.py      # 设 core.hooksPath=.githooks
python tools\gate.py deps
python -m pytest tests -q
```

Linux / macOS 上钩子需要可执行位；`install_hooks.py` 会尝试 `chmod 755`。

---

## 已知限制（诚实版，摘自 README）

- **DeepSeek 只读字幕，看不到画面**。它是「听懂」而不是「看懂」，板书和演示里的信息只能靠关键帧给人看。
- **模型会复述错**。提示词要求只用字幕里的信息，但仍可能把口误当成结论；每条下面保留了字幕原文可核对。
- **付费 / 充电视频只给试看片段**。拿不到就明说拿不到，不会用标题去编内容。
- **只看视频前 N 分钟**。默认前 7 分钟（可选 3/15），整段转写在 CPU 上要等太久。
- **没有登录态**。高清流、AI 字幕、收藏夹全量导入都拿不到——这是设计选择：不读 Cookie、不绕访问控制。公开 360P 足够看清画面与板书。
- **关系发现是文本相似度**。跨领域关联会有误报，`relations` 表里存了权重和理由，可人工撤销。
- **移动端是「能用」不是「好用到极致」**。窄屏走底部标签栏 + 知识树列表视图，没在真机上逐机型回归。
- **232 条历史 claim 没有 cid**。改造前写入的知识能检索但不能参与归并，需要一次回溯脚本。
- **模型 900MB**。这是本地优先的代价，换来的是断网也能用。
- **首次跑 ASR 时还会拉 VAD 模型**（fsmn-vad，比 SenseVoice 小）。`tools/setup_models.py` 目前只预下载 SenseVoice，VAD 在第一次处理视频时由 ModelScope 下载，需要网络。
- **SRT 导入没有跑过真实字幕**。代码路径在，但还没用它处理过真实 SRT 文件。

---

## 下一步

都带验收标准，见 [Issues](https://github.com/duanju9/yishi/issues) 与 [ROADMAP.md](../ROADMAP.md)。

- **导出 Markdown（issue #7，P0）**：每个 topic 一个 `.md`，claim 为列表项，来源带秒级链接，直接拖进 Obsidian。
- **回溯归并 232 条旧 claim（issue #1，P0）**：跑完压缩率才有意义。
- **检索排序接入质量分（issue #4，P1）**：现在只用了相关性和掌握度，`quality` 还没进排序。
- **人物视图（issue #8，P1）**：从博主输出倒推知识树，已离线样例，待接进应用。
- **跨 UP 多来源验证（issue #3，P1）**：目前多来源多是同一 UP 的两遍。
- **关键帧 OCR（issue #6，P2）**：补上「看画面」这一半。
- **文章 / PDF 接入（issue #5，P2）**：目前只做视频。

---

*2026 · 黑客松。名字取「弈」：知识不是仓库，是你在局里用的那几步棋。*
