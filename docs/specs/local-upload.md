# spec · 本地上传 + 前端响应速度

> 触发：用户报「主动上传的视频会报错」，以及「前端还是有点卡顿」。
> 复现：`POST /api/ingest` → 404（旧「解析」框调的是不存在的接口）；`POST /api/resources` 传本地路径
> → 「链接里没有 BV 号」；`POST /api/upload` → 404（根本没有上传入口）。

## 目标

1. 能把自己电脑上的视频拖进「资源」页并走完整流水线（ASR → 章节 → claim → 抽帧 → 入树 → 分层），
   失败时给出可读原因，不假装成功。
2. 首屏与轮询不再明显卡顿：`/api/state` 这类大 JSON 走 gzip + ETag（304），
   页面不可见时暂停轮询，旧「解析」框改调真实接口。

## 非目标

- 不做断点续传、不做多文件并发上传（一次一个）。
- 不做 B 站之外平台的链接解析。
- 不改数据库表结构（复用 `resources.meta` 存 `source=file`）。
- 不重写前端框架（仍是原生 JS）。

## 方案

1. **上传**（`app/server.py`）
   - `POST /api/upload`：请求体为**原始字节**，文件名放 `X-Filename`（URL 编码）；
   - 校验扩展名（mp4/mkv/mov/webm/flv/m4v/avi）与体积（≤800MB），超限返回可读错误；
   - 先 `store.create_resource`（`bvid=""`、`up="本地"`、`meta.source="file"`），再流式写入
     `data/resources/<rid>/clip.mp4`（分块读，不整段进内存），最后启动 `pipeline_run.process`。
2. **流水线本地分支**（`app/pipeline/run.py`）
   - `meta.source == "file"` 时跳过 B 站字幕与 playurl，直接 `probe` 本地 `clip.mp4` 取时长，
     后续 ASR/章节/抽帧/入树逻辑**完全复用**；
   - 文件缺失或 <1KB 时抛「上传文件不存在或太小」，由现有错误处理落到 `status=error`。
3. **前端**
   - 资源页加拖拽区 + 文件选择（`input type=file accept="video/*"`），上传时显示进度文案，
     完成后轮询资源状态并跳阅读器；
   - 旧「解析」框（`doIngest`）改调 `/api/resources`，不再 404。
4. **响应速度**
   - `send_json` 在客户端支持且体积 >2KB 时 gzip（`/api/state` 187KB → 约 20KB）；
   - `/api/state` 附 `ETag`，支持 `If-None-Match` 返回 304；
   - `api()` 缓存 ETag；304 时保留旧状态、不重绘；
   - 资源页轮询在 `document.hidden` 时跳过。

**被否掉的方案**

| 方案 | 否掉理由 |
|---|---|
| 用 multipart/form-data | stdlib 的 `cgi` 已废弃，手写 multipart 解析易错；原始字节 + 文件名头更稳 |
| 上传先落临时目录再建资源 | 建资源需要先知道 rid 才能落盘；反过来会留下无主大文件 |
| 引入前端框架/虚拟滚动 | 当前 103 节点规模不值得换框架；先做 gzip+ETag+暂停轮询，收益已够 |
| 把视频转码成 720P 再存 | 用户要「原样能回看」，转码会改变证据；且 CPU 成本高 |

## 验收

- [ ] `POST /api/upload` 传一个真实 mp4：返回 `{ok:true,id}`，`data/resources/<id>/clip.mp4` 存在且大小一致
- [ ] 该资源最终 `status=done`，有章节与 claim（本地文件走 ASR，不再出现「没有 BV 号」）
- [ ] 上传非视频扩展名 → 返回可读错误，不创建资源；超过 800MB → 返回可读错误
- [ ] `GET /api/ingest` 不再被前端调用（旧框改调 `/api/resources`），资源页无 404 toast
- [ ] `Accept-Encoding: gzip` 时 `/api/state` 响应体 <40KB 且可正常解压；`If-None-Match` 命中返回 304
- [ ] `document.hidden` 时资源页不发轮询请求（代码可读性 + 手动验证）
- [ ] `python -m pytest tests -q` 全绿（新增 ≥4 条）；`python tools/check.py` 全过

## 依赖

- **无新增**：只用标准库（`gzip`/`hashlib`/`urllib.parse`/`shutil`），复用 `store`、`media`、`pipeline_run`。
