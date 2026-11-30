# 一起做弈识

> 一句话：**你收藏过的东西，在你需要的那一刻出现。**
> B 站已经端到端跑通，核心是记忆体系；其余平台是扩展，不是重写。

这份文档写给想参与的人。看完你应该能在 10 分钟内跑起来，并知道第一刀切哪里。

---

## 现在是什么状态

| 能力 | 状态 | 怎么验证 |
|---|---|---|
| B 站摄入（拉流 → ASR → 章节 → 抽帧 → claim） | ✅ | `python tools\ingest_cli.py <链接>` |
| claim 归并（同一件事只加来源） | ✅ | 重灌同一支视频，看 `新增 0 / 并入 N` |
| 冲突判定（两条都留，人来裁决） | ✅ | `docs/persona-demo.html` 里的对撞点 |
| 掌握度 / 沉淀 / 检索 | ✅ | 打开 `/`，用「调用」页 |
| 文章 / PDF | ❌ | issue #5 |
| 关键帧 OCR | ❌ | issue #6 |
| 人物视图（倒推一个人的树） | 离线报告 | 待接进应用，见 issue #7 |
| 导出 Markdown（接 Obsidian） | ❌ | 未提 issue，但这是最重要的下一步 |

真实数字：107 个来源 / 69 个主题 / 241 条 claim / 一条视频 30 秒入库。

---

## 10 分钟跑起来

```powershell
git clone https://github.com/duanju9/yishi
cd yishi
python -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple imageio-ffmpeg funasr
python tools\setup_models.py      # 900MB，只下一次；必须放纯英文路径
.\start.ps1                       # → http://127.0.0.1:8902
```

然后贴一条 B 站链接（整段分享文本也行）。

**常见坑**：
- 模型路径有中文 → sentencepiece 会报 `NOT_FOUND`，这是踩过的坑
- `bili2233.cn` 是新的短链域名，代码里已经支持
- 充电视频只给 50 秒试看，代码会如实标记，不要试图绕过

---

## 代码地图

```
app/
  server.py        HTTP 服务 / API / 媒体流
  engine.py        记忆体系：检索、沉淀、去重、自评
  store.py         SQLite：资源、章节、知识、关系、证据
  pipeline/
    bili.py        B 站公开接口（不碰 Cookie）
    media.py       ffmpeg：截取、抽音轨、场景检测、抽帧
    asr.py         SenseVoice + VAD → 带时间戳字幕
    chapters.py    语义章节切分
    extract.py     规则抽取（无模型时的回退）
    llm.py         DeepSeek：抽 claim / 判关系 / 扫冲突
    run.py         流水线编排 + 并入树（最核心的文件）
  web/             原生 JS + SVG，无构建
```

**先读 `pipeline/run.py` 的 `graft()`**，那是整个产品的心脏：claim 怎么归并、怎么判冲突、怎么决定"这一章要不要建节点"。

---

## 好上手的任务

按难度排序，每条都对应一个 issue：

1. **导出 Markdown**（最容易看到成果）
   每个 topic 一个 `.md`，claim 作列表项，来源是带时间戳的链接。目标是能直接拖进 Obsidian。
2. **检索排序接上质量分**（issue #4）
   现在只用了相关性和掌握度，`quality` 还没进排序。
3. **人物视图接进应用**（issue #7）
   现在 `tools/persona_report.py` 生成离线 HTML，把它变成 `/api/persona` + 一个页面。
4. **回溯归并 232 条旧 claim**（issue #1）
   一次性脚本，跑完压缩率才会好看。
5. **建评测集**
   挑 50 条 claim 人工标注"好/一般/错"，作为以后换模型、改提示词的基线。这个最缺人。

---

## 约定

- **不要引入重依赖**。现在整体是 Python 标准库 + ffmpeg + funasr + DeepSeek API，没有向量库，没有前端构建。
- **不要碰登录态**。拿不到的内容就明说拿不到，不用标题编内容。
- **claim 必须带出处**。没有时间戳/页码的"知识"不许入库。
- **矛盾不删**。两条都留，标出来，让人决定。
- 提交信息写清楚"为什么"，不只是"改了什么"。

---

## 想聊

开 issue 就行，或者直接提 PR。
不确定从哪下手的话，挑「好上手的任务」里第 1 条，那个做完就能看到自己的知识变成一个文件夹。

---

*最后更新：2026-11-30 · v0.4*
