# 开发进度 / PROGRESS

## 2026-11-30 · V0.2 真实管线

### 环境结论（实测）

- OS：Windows；git、node 可用；**无** ffmpeg、yt-dlp、gh、pnpm 在 PATH
- `github.com` / `raw.githubusercontent.com` / `huggingface.co` / PyPI 官方源：**不可达**
- 清华 PyPI 镜像、阿里云 PyPI、npmmirror、ModelScope、B 站开放接口：**可用**
- 结论：走「国内镜像装依赖 + ModelScope 取模型 + B 站公开接口」的本地优先路线

### 已完成

- [x] `pipeline/bili.py`：元数据 / 分P / 公开字幕 / 播放流 / 带 Referer 下载
- [x] `pipeline/media.py`：imageio-ffmpeg 封装，截取、抽音轨、场景检测、定点抽帧
- [x] `pipeline/asr.py`：SenseVoiceSmall 本地识别；VAD 分段 → 逐段识别 → 真实时间戳
- [x] `pipeline/chapters.py`：停顿 + 时长 + 话题漂移切章；定义句/主题句取名
- [x] `pipeline/extract.py`：信号句打分抽知识单元（可执行/定义/因果），去重
- [x] `pipeline/run.py`：编排 + 并入智慧树（相似则合并来源，不新增重复节点）
- [x] `store.py`：SQLite 七表；智慧树状态存 kv，单一真相
- [x] `server.py`：资源 API、流水线进度轮询、媒体 Range 流、节点→视频画面
- [x] 前端：资源库、阅读器（本地播放器 + 章节 + 关键帧 + 知识状态）、立体树视图
- [x] 真实测试：2 支视频，5+9 章节，15+26 知识单元，端到端 28.5s / 35.7s

### 踩过的坑

1. `imageio-ffmpeg` 走官方 PyPI 超时 → 换清华镜像
2. funasr 加载模型报 `NOT_FOUND: ...bpe.model`，文件却存在 → **中文路径**导致 sentencepiece 读取失败，
   模型必须放 `C:\Users\<user>\yishi-models` 这类纯 ASCII 路径
3. B 站多数教学视频**没有公开 CC 字幕**（抽查 6 个合集，0 个有）→ ASR 是主路径，不是备选
4. 无登录态 `playurl` 只给 360P → 够用（板书/演示画面清晰），不尝试绕过
5. PowerShell 内联 Python 遇中文引号易解析失败 → 一律写 `.py` 文件再跑

### 未完成 / 下一步

- [ ] 文章、PDF 阅读拆分（P1，题目要求，本次没做）
- [ ] OCR（关键帧上的板书文字）—— 需要额外模型，本轮跳过
- [ ] 关系发现只做了 bigram 相似 + 手写本体，跨领域误报会存在
- [ ] 手机端真机适配只做了响应式断点，没上真机
- [ ] 本地小模型（Qwen 4B 量化）替代规则抽取，提升章节标题与知识单元质量
- [ ] 收藏夹全量导入（需要登录态，属用户授权范围）

### 测试记录

| 项 | 结果 |
|---|---|
| 元数据 + 52 分P 列表 | 通过 |
| 无字幕 → 本地 ASR（80s 音频） | 通过，5.4s 出字，中文准确 |
| 5m40s 视频端到端 | 通过，28.5s |
| 第二支视频 | 通过，35.7s |
| 重启后数据仍在 | 通过 |
| 阅读器时间戳跳转 | 通过（截图验证） |
| 知识状态写库 | 通过（API 验证） |
| SRT 导入 | 代码就绪，未用真实字幕验证 |
| 手机端 | 未验证 |
