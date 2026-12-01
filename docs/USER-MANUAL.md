# 弈识 YISHI · 用户使用手册

> 版本 v0.7 · 2026-12-01 · 仓库 <https://github.com/duanju9/yishi>
> 截图全部来自本机真实运行（`docs/research/shot-*.png`，1280×900，headless 截取）。

---

## 1. 安装与启动

```powershell
git clone https://github.com/duanju9/yishi.git
cd yishi

python -m pip install -r requirements.txt
python tools\setup_models.py        # 可选：本地 ASR 模型（约 900MB），不装只能读有 CC 字幕的视频
.\start.ps1                          # 默认 http://127.0.0.1:8902
```

- 换端口：`.\start.ps1 -Port 8903`；局域网：`-Lan`（无认证，别在公共网络用）。
- 模型必须放**纯英文路径**（默认 `C:\Users\<你>\yishi-models`），否则 Windows 上加载会失败。
- 可选：设置 `DEEPSEEK_API_KEY`（或 `YISHI_LLM_KEY`）启用 LLM 理解；没有也能跑，走规则抽取。

---

## 2. 六个页面

### 2.1 知识树（`#/tree`）

![知识树](research/shot-tree.png)

- 中心是「你」，19 根枝、103 个知识点；节点大小=来源数，圆环=掌握度，颜色=枝。
- 点任意节点 → 右侧抽屉：**前置 / 潜在关联 / 冲突 / 同一知识点的不同说法 / 原始来源**。
- 右上角可切「表层/中层/深层」；`立体`按钮进 3D 视角。

### 2.2 调用（`#/recall`）

![调用](research/shot-recall.png)

- 说一句人话：**「明天下午去咖啡店，想给朋友拍几张松弛自然的人像」**。
- 返回有顺序的路径：先补通用层，再给场景做法；每步点回视频那一秒。
- 库里没有对应内容时，会明确告诉你「场景未命中」，不会编。

### 2.3 资源（`#/res`）

![资源](research/res-upload.png)

两种入口：

1. **B 站链接**：贴链接 → 选分P → 选处理长度 → 拆解（约 30 秒/5 分钟视频）。
2. **本机视频**：把文件拖到虚线框，或点「选择文件」。支持 mp4/mkv/mov/webm/flv/m4v/avi，单个 ≤800MB，默认处理前 30 分钟。

处理中卡片会实时显示阶段（拉流/识别/切章/抽帧/入树）；失败会写明失败在哪一步。

### 2.4 阅读器（`#/read/<id>`）

![阅读器](research/shot-read.png)

- 左边本地视频（可拖动），中间按时间排的章节：真实关键帧 + 分镜图 + 摘要 + 知识单元 + 字幕原文。
- 每条知识可标状态：**没见过 / 看过 / 懂了 / 在练 / 做出来了**——这是实践证据，和「收藏了」不是一回事。
- 点任意时间戳跳转到视频对应位置。

### 2.5 收藏夹（`#/fav`）

![收藏夹](research/shot-fav.png)

- 粘链接直接入树（旧流程已改为走资源页同一套接口）。
- 右侧「收藏夹体检」：冗余（已经会的）、降温（久不用的）、覆盖率。

### 2.6 自评（`#/me`）

![自评](research/shot-me.png)

- 五维自评雷达 + 轮次记录，用来给树一个初始形状；不做"考试分数"。

---

## 3. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 贴链接报「没有 BV 号」 | 只认 B 站视频链接，本地文件请用拖拽上传 | 换成视频页链接，或拖文件 |
| 上传报「不支持的格式」 | 扩展名不在白名单 | 转成 mp4 再传 |
| 上传后一直 running | 视频长、CPU 转写慢 | 看阶段文案；默认只处理前 30 分钟 |
| 没有字幕也识别不出 | 无语音/纯音乐/音量太低 | 换片段，或导入 SRT |
| 付费/充电视频只有 50 秒 | 公开流只有试看 | 会如实标注「只拿到 N 秒」，不假装完整 |
| 页面卡 | 大 JSON 重复传输、封面全量加载 | v0.7 已加 gzip/ETag/懒渲染；仍卡就刷新一次 |
| 端口被占用 | 已有实例在跑 | `.\start.ps1 -Port 8903` |
| 前端弹「请求失败 HTTP 404」 | 调了不存在的接口（旧版遗留） | 升级到当前分支，旧「解析」框已修 |

---

## 4. 数据与备份

```
data/yishi.db                 所有资源/章节/claim/变体/证据/事件
data/resources/<id>/          clip.mp4、audio16k.wav、transcript.json、chapters.json、frames/
data/jargon.json              多领域黑话词典
data/core_groups.json         可迁移核候选（侧车，不写库）
```

- 备份：整目录拷走即可；SQLite 单文件 + 媒体文件，无外部服务。
- 清空：删 `data/yishi.db` 与 `data/resources/*`（种子知识在 `data/seed_*.json`，删了会重建）。

---

## 5. 接口速查

```bash
curl http://127.0.0.1:8902/api/state | jq '.nodes | length'
curl -X POST http://127.0.0.1:8902/api/intent -H "Content-Type: application/json" \
     -d '{"query":"明天下午去咖啡店拍人像"}'
curl "http://127.0.0.1:8902/api/jargon?rid=res_xxx"
curl -X POST http://127.0.0.1:8902/api/upload -H "X-Filename: a.mp4" --data-binary @a.mp4
```

- 意图召回返回 `steps[].evidence`（`t`/`frame`/`clip`），可直接拼 `/media/<rid>/clip.mp4#t=<秒>`。
- 变体：`/api/variants`；分层：`/api/strata`；复习：`/api/reminders`、`/api/calendar.ics`。

---

## 6. 已知限制（诚实版）

1. **LLM 只读字幕、不读画面**（v2 计划补视觉复核）。
2. **ASR 在强背景音乐/现场口令下会出错**，这类 claim 会被标为 `noise` 挡在知识层外。
3. **变体判定是保守的**：同场景不同做法才算变体，跨场景相似说法判不出来。
4. **演示种子数据**（`data/seed_*.json`）里的 BV 号是示意，点击不一定对应真实视频；你自己摄入的都是真的。
