# 弈识共享契约（冻结）

> 只描述 **HEAD=358326b 时真实在跑的代码与真实库**，不描述愿望。
> 每个字段、每条路由都标注 `file:line` 出处；代码里找不到的一律写「未实现」，不猜。
> 本文是跨 Worker 的共享契约：任何实现不得单方面偏离本文；偏离 = 改契约（见 §6）。

| 项 | 值 |
|---|---|
| 冻结 commit | `358326b` |
| 冻结日期 | 2026-12-01 |
| 权威库 | `data/yishi.db`（SQLite，只读抽样核对） |
| 代码基线 | `app/store.py` 348 行 / `app/server.py` 505 行 / `app/engine.py` 1223 行 |
| 抽样口径 | 8 张业务表；resources 28 / segments 78 / knowledge 185 / claim_variants 11 / evidence 5 / relations 0 / events 188 / kv 1 |
| 抽样方式 | `file:D:/黑客松/黑客松dsh/data/yishi.db?mode=ro`，只跑 `SELECT` 与 `sqlite_master` |

## 1. 权威数据源声明

| 数据源 | 位置 | 地位 | 读它的代码 | 写它的代码 | 备注 |
|---|---|---|---|---|---|
| SQLite 业务表 | `data/yishi.db`（8 张表） | **唯一权威源** | 全部 API、流水线 | `store.py` 写入函数 | schema 见 §2；建表在 `store.py:19-65` |
| 知识树状态 | `kv` 表 `k='state'` 的 JSON | **唯一权威状态树** | `engine.load_state` `engine.py:221` | `engine.save_state` `engine.py:242` | 只有这一个键（`store.py:105-119`） |
| 回退状态文件 | `data/state.json` | ⚠ **第二事实源（非法）** | `engine.py:226-233` 兜底 | **从不写**：`save_state` 命中 kv 后 `return`（`engine.py:243`） | 实测 41 nodes / 9 branches，kv 里是 103 nodes / 19 branches |
| 初始种子 | `data/seed_life.json` + `data/seed_visual.json` | ⚠ **冒充用户经历（非法）** | `_load_seed_files` `engine.py:137-147`，仅首次 `build_initial` 用 | 无 | 实测 41 个 node，27 个 `mastery≥50`，36 个 `usedCount>0`，`lastUsed` 是过去日期 |
| 黑话词表 | `data/jargon.json`（version 2） | 只读字典，**不是知识事实** | `jargon.load` `jargon.py:33-60`（校验失败抛 `ValueError`） | 无 | `GET /api/jargon` 的数据源；不进 SQLite |
| 离线研究产物 | `data/core_extract.jsonl`、`core_groups.json`、`vibe_decompose.json` | 非运行时数据 | 只有 `tools/`、`exp/` 脚本 | `tools/extract_cores.py` 等 | 不被 `app/` 任何模块导入 |
| 派生物 | `data/resources/<rid>/`（`clip.mp4`、`frames/*.jpg`、`transcript.json`、`vision.json`、`chapters.json`） | 可重算缓存，**不是事实源** | `server.py:192-201`（vision.json）、`/media` | 流水线 `run.py` | 删掉不影响契约；不得据此改判知识 |
| Markdown | `docs/**/*.md` | **单向投影**：人读 | 无代码读取 | 人工/脚本生成 | 不得作为运行时判据；反向改 Markdown 不改变系统行为 |
| 前端 | `app/web/*` | 只读消费者 | — | — | 只准经 §3 的 API 拿数据；不得展示未评测分数（§5 I4） |

### 1.1 当前已知冲突（全部有代码/数据出处）

| 编号 | 冲突 | 证据 | 严重度 |
|---|---|---|---|
| C1 | `state.json` 是回退的第二事实源，且只写不更 | `engine.py:226-233` 读回退、`engine.py:239-245` 只写 kv 就 `return`；实测 kv 103 nodes vs 磁盘 41 nodes（磁盘 mtime 2026-11-30 01:44，DB 2026-12-01 08:41） | 高 |
| C2 | 两套「掌握」并存：`knowledge.mastery`（文本 5 档）与 `node.mastery`（0–100 数值） | `store.py:42`（TEXT DEFAULT 'unknown'）vs `engine.py:186`（int）；`intent.py:19-20,35-44` 混读两者 | 高 |
| C3 | seed 带 `mastery`/`usedCount`/`lastUsed` 冒充用户经历 | `seed_*.json` 41 个 node 中 27 个 `mastery≥50`、36 个 `usedCount>0`；`build_initial` `engine.py:178-186` 原样保留，只在 `mastery<50` 时清零 `usedCount`（`engine.py:211-213`） | 高 |
| C4 | `resources.analyzer` 有三个取值，但枚举未冻结 | 建表与 ALTER 默认 `'rules'`（`store.py:28,77`）、成功写 `'deepseek'`（`run.py:276`）、降级写 `'rule'`（`run.py:283`）；实测 `deepseek` 26 / `rules` 2 / `rule` 0 | 中 |
| C5 | `relations` 是死表 | `add_relation`（`store.py:306-311`）无任何调用方；实测 0 行；`relations_of`（`store.py:314`）也没有路由暴露 | 中 |
| C6 | 引文 `quote` 未落库，证据闸门只在内存里生效 | `knowledge` 无 `quote` 列（§2）；`llm.clean_claims` 校验后丢弃（`llm.py:276,284`）；`run.py:310-311` 只落 5 个字段；`docs/specs/evidence-gate.md:7,44` 已登记 | 高 |
| C7 | 一批字段无写入点（遗留） | `knowledge.activation`、`knowledge.variant_of`、`commitment.reminders`、`node.surface/core/transfers` | 中 |
| C8 | `knowledge.t ⊂ segments` 没有任何代码校验 | `add_knowledge`（`store.py:199-209`）不校验；实测 185/185 有覆盖属**巧合式成立** | 中 |
| C9 | 前端展示未经评测的数值掌握度 | `app.js:169,197`、`tree.js:98,193,214,247` 直接渲染 `mastery%` | 高 |
| C10 | 一个按钮语义跨两类状态：「学会了」既算认知确认又加实践计数 | `app.js:248` 发 `kind='learned'` → `engine.py:839,843-845` 掌握 +6 且 `usedCount+1` | 高 |

## 2. 数据库契约

建表：`store.py:19-65`；老库补列：`store.py:77-96`（`ALTER TABLE`，失败静默）。所有 `TEXT` 主键由 `new_id` 生成（`store.py:100-101`，`prefix_+10hex`）。
「可空」按 `PRAGMA table_info` 的 `notnull=0` 取值：除主键按语义标「否」，其余全部「是」（SQLite 无 NOT NULL 约束）；「默认」为该 pragma 的 `dflt_value` 原文。

| 表名 | 字段 | 类型 | 可空 | 默认 | 写入函数(file:line) | 备注 |
|---|---|---|---|---|---|---|
| kv | k | TEXT | 否（主键） | — | `store.py:105-119` get_kv/set_kv | 全库唯一键 `"state"`（`engine.py:221,242`） |
| kv | v | TEXT | 是 | — | `store.py:118-119` set_kv | 整棵状态树 JSON；解析失败静默回落（`store.py:110-113`） |
| resources | id | TEXT | 否（主键） | — | `store.py:124-132` create_resource | `res_` 前缀 |
| resources | bvid | TEXT | 是 | — | `store.py:124-132` | 本地文件为空串（`server.py:406`） |
| resources | page | INTEGER | 是 | — | `store.py:124-132` | 分 P 页码；查重键 `store.py:158-161` |
| resources | cid | INTEGER | 是 | — | `store.py:130` | 上传资源为 None |
| resources | title | TEXT | 是 | — | `store.py:130` | 上传时为文件名 |
| resources | up | TEXT | 是 | — | `store.py:131` | 上传时固定 `本地文件` |
| resources | cover | TEXT | 是 | — | `store.py:131` | 上传为空串 |
| resources | duration | INTEGER | 是 | — | `store.py:131`；`run.py:154,177` 覆盖为实际处理时长 | 可能与原片时长不同（试看/截断） |
| resources | part | TEXT | 是 | — | `store.py:131` | 分 P 标题 |
| resources | url | TEXT | 是 | — | `store.py:131` | 上传为空串 |
| resources | status | TEXT | 是 | `'queued'` | `store.py:129`（queued）；`run.py:140`（running）、`run.py:129`（error）、`run.py:330`（done）；`server.py:429`（error） | 合法值 `queued/running/done/error`；实测 28 done |
| resources | stage | TEXT | 是 | `''` | `run.py:51` _stage；`run.py:129,330`；`server.py:429` | 人读进度文案 |
| resources | progress | INTEGER | 是 | `0` | `run.py:51,140,330` | 0–100 |
| resources | error | TEXT | 是 | — | `run.py:129`；`server.py:430` | 失败原因 |
| resources | transcript_source | TEXT | 是 | — | `run.py:195` | `bilibili-cc:<lan>` 或 `local-asr:sensevoice-small` |
| resources | has_video | INTEGER | 是 | `0` | `run.py:154,177`；`server.py:433` | 0/1 |
| resources | chapters | INTEGER | 是 | `0` | `run.py:331` | 完成后快照 |
| resources | knowledge | INTEGER | 是 | `0` | `run.py:332` | 完成后快照（与 knowledge 表行数同源） |
| resources | created_at | TEXT | 是 | — | `store.py:132` now() | `%Y-%m-%dT%H:%M:%S`（`store.py:68-69`） |
| resources | updated_at | TEXT | 是 | — | `store.py:132`；`store.py:140` 每次 update 自动刷 | — |
| resources | meta | TEXT | 是 | — | `store.py:132`；`server.py:433` 上传覆盖 | 全量 info JSON；流水线读它判 `source=file`（`run.py:138,143`） |
| resources | analyzer | TEXT | 是 | `'rules'` | `run.py:276`（`deepseek`）；`run.py:283`（`rule`） | ⚠ 三值不一致，见 C4；`'rules'` 只来自默认值 |
| resources | overview | TEXT | 是 | — | `run.py:274` | DeepSeek 整片概述 |
| resources | tags | TEXT | 是 | — | `run.py:275` | JSON 数组字符串；无读取函数解析该列 |
| resources | added | INTEGER | 是 | `0` | `store.py:80` 加列；`run.py:333` | 本次新增节点数 |
| resources | merged | INTEGER | 是 | `0` | `store.py:81` 加列；`run.py:333` | 本次并入已有节点数 |
| resources | conflicts | INTEGER | 是 | `0` | `store.py:82` 加列；`run.py:333` | 冲突对数 |
| resources | quality | REAL | 是 | `0` | `store.py:83` 加列；`run.py:335` quality_of（`run.py:445-467`） | 0–1，只用于排序 |
| segments | id | TEXT | 否（主键） | — | `store.py:168` add_segment | `seg_` 前缀 |
| segments | resource_id | TEXT | 是 | — | `store.py:165-175` | 索引 `idx_seg_res`（`store.py:62`） |
| segments | idx | INTEGER | 是 | — | `store.py:165-175`（来自 `run.py:302`） | 从 0 连续；演示段会重排（`run.py:119-121`） |
| segments | title | TEXT | 是 | — | `store.py:165-175` | ≤18 字（`run.py:252`） |
| segments | start | REAL | 是 | — | `store.py:165-175` | 秒 |
| segments | end | REAL | 是 | — | `store.py:165-175` | 秒；与相邻章不重叠（`run.py:88-118`） |
| segments | summary | TEXT | 是 | — | `store.py:165-175` | ≤80 字（`run.py:254`） |
| segments | text | TEXT | 是 | — | `store.py:165-175` | 章内字幕原文；引文闸门比对的就是它（`llm.py:269,276`） |
| segments | keywords | TEXT | 是 | — | `store.py:165-175` | JSON 数组；读时解析（`store.py:193`） |
| segments | frame | TEXT | 是 | — | `store.py:165-175`（值来自 `run.py:289`） | 相对 `RES_DIR` 的 `frames/*.jpg` |
| segments | storyboard | TEXT | 是 | — | `store.py:165-175`；老库补列 `store.py:178-183`；值来自 `run.py:291-300` | 分镜拼图相对路径 |
| knowledge | id | TEXT | 否（主键） | — | `store.py:201` add_knowledge | `kn_` 前缀 |
| knowledge | resource_id | TEXT | 是 | — | `store.py:199-209` | 索引 `idx_k_res`（`store.py:63`） |
| knowledge | segment_id | TEXT | 是 | — | `store.py:199-209`（当前必传，`run.py:310`） | 指向 `segments.id`，**无外键约束** |
| knowledge | name | TEXT | 是 | — | `store.py:199-209` | ≤14 字（`run.py:263`） |
| knowledge | statement | TEXT | 是 | — | `store.py:199-209` | ≤80 字（`run.py:264`） |
| knowledge | kind | TEXT | 是 | — | `store.py:199-209` | 白名单 `concept/method/principle/point`（`run.py:265-266`）；前端映射 `app.js:804` |
| knowledge | t | REAL | 是 | — | `store.py:199-209`（值来自 `run._locate` `run.py:260-262`） | 必须落在同 resource 的某条 segment `[start,end]` 内（§5 I1） |
| knowledge | keywords | TEXT | 是 | — | `store.py:199-209` | JSON 数组；读时解析（`store.py:218`） |
| knowledge | domains | TEXT | 是 | — | `store.py:199-209` | JSON 数组；当前只写 `[meta.tname]`（`run.py:311`） |
| knowledge | node_id | TEXT | 是 | — | `store.py:199-209`（None）；`store.py:300-302` set_node（`run.py:704-706`） | 索引 `idx_k_node`（`store.py:64`） |
| knowledge | mastery | TEXT | 是 | `'unknown'` | `store.py:293-297` set_mastery（唯一调用 `server.py:320-321`） | ⚠ 文本枚举 `unknown/exposed/understood/practicing/demonstrated`（`app.js:739-742`）+ 只读映射 `got`（`intent.py:20`）；**无白名单校验** |
| knowledge | activation | TEXT | 是 | `'active'` | **未实现**：无写入点 | 也无读取方 |
| knowledge | created_at | TEXT | 是 | — | `store.py:199-209` now() | — |
| knowledge | level | TEXT | 是 | `'foundation'` | `store.py:88` 加列；`store.py:231-237` set_strata（`stratify.py:225`） | 取值 `foundation/scenario/noise`（`stratify.py:111,121,125`） |
| knowledge | scene_tags | TEXT | 是 | — | `store.py:231-237` set_strata | JSON 数组 |
| knowledge | uses | TEXT | 是 | — | `store.py:231-237` set_strata | JSON 数组，元素是 foundation 的 claim id；被 `intent.py:122-130` 用作前置 |
| knowledge | variant_of | TEXT | 是 | — | **未实现**：无写入点 | 变体实际存 `claim_variants`（C7） |
| knowledge | confidence | REAL | 是 | `0.5` | `store.py:92` 加列；`store.py:231-237` set_strata | 取值 0.1/0.55/0.7/0.8/0.9（`stratify.py:112,123,128`） |
| evidence | id | TEXT | 否（主键） | — | `store.py:296-297`（set_mastery 内） | `ev_` 前缀 |
| evidence | knowledge_id | TEXT | 是 | — | `store.py:296-297` | 指向 `knowledge.id`，无外键 |
| evidence | kind | TEXT | 是 | — | `store.py:293-297`（`server.py:321` 传 `body.kind` 或 `'manual'`） | store 默认 `'auto'`，但无调用方用默认值；实测仅 `manual` 5 行 |
| evidence | note | TEXT | 是 | — | `store.py:296-297`（`server.py:321` 传 `body.note`） | 前端固定写「阅读器里标记」（`app.js:828`） |
| evidence | created_at | TEXT | 是 | — | `store.py:296-297` now() | — |
| events | id | INTEGER | 否（主键自增） | — | `store.py:322-325` log | `AUTOINCREMENT`，另有 SQLite 内部表 `sqlite_sequence`（不算业务表） |
| events | ts | TEXT | 是 | — | `store.py:322-325` now() | — |
| events | type | TEXT | 是 | — | `store.py:322-325`（实参名 `kind`） | 已出现取值：`intake/queue/upload/error/warn/vision/understand/llm/ingest/stratify/evidence/graft/merge/use/decay/commit/review/eval` |
| events | text | TEXT | 是 | — | `store.py:322-325` | 人读一句 |
| events | payload | TEXT | 是 | — | `store.py:322-325` | JSON 对象，缺省 `{}` |
| relations | id | TEXT | 否（主键） | — | **未实现**：`store.py:306-311` add_relation 无调用方 | 死表，实测 0 行（C5） |
| relations | src | TEXT | 是 | — | **未实现** | 设计意图是 node/claim id |
| relations | dst | TEXT | 是 | — | **未实现** | — |
| relations | type | TEXT | 是 | — | **未实现** | — |
| relations | weight | REAL | 是 | — | **未实现** | — |
| relations | why | TEXT | 是 | — | **未实现** | — |
| relations | created_at | TEXT | 是 | — | **未实现** | — |
| claim_variants | id | TEXT | 否（主键） | — | `store.py:270-276` add_variant（`stratify.py:257`） | `var_` 前缀 |
| claim_variants | a | TEXT | 是 | — | `store.py:270-276`（`stratify.py:257`） | `knowledge.id`；`clear_variants`（`store.py:265-267`）每次全表重建 |
| claim_variants | b | TEXT | 是 | — | 同上 | `a`/`b` 无固定先后，查询用 `a=? OR b=?`（`store.py:281`） |
| claim_variants | kind | TEXT | 是 | — | 同上 | 白名单 `same/near`（`stratify.py:143-179`）；`different` 不入库（`stratify.py:248-249`） |
| claim_variants | score | REAL | 是 | — | 同上 | 0–1 相似度 |
| claim_variants | why | TEXT | 是 | — | 同上 | 人读理由 |
| claim_variants | created_at | TEXT | 是 | — | 同上 now() | 实测 11 行（near 9 / same 2） |

## 3. API 契约

实现均在 `app/server.py`。所有 JSON 响应带 `ETag`、`Cache-Control: no-store`，>2048B 且客户端支持时 gzip（`server.py:44-56,100-120`）；`POST` 抛异常统一 `500 {"ok":false,"error":"<Type>: <msg>"}`（`server.py:297-300`）；未知 `/api/*` → `404 {"error":"unknown endpoint"}`（`server.py:276-278,346`）。请求体解析失败按 `{}` 处理（`server.py:152-157`），非 dict 包成 `{"answers": ...}`（`server.py:295-296`）。

稳定性判据：**稳定** = 有前端调用方且被 `tests/` 覆盖或落在 §5 不变量内；**实验** = 仅调试/研究脚本使用，返回结构未冻结。

| 方法 | 路径 | 请求参数 | 返回字段 | 实现位置(file:line) | 稳定性 |
|---|---|---|---|---|---|
| GET | `/api/state` | 无 | `profile`、`branches`、`nodes`、`links`、`events`（前 24 条）、`resources`（= `store.stats()`） | `server.py:168-174` | 稳定 |
| GET | `/api/health` | 无 | `counts{sources,nodes,branches,used,unused,deep,mid,surface,moves,minutes}`、`compression`、`redundant[]`、`cold[]`、`insights[]` | `server.py:175-177`；`engine.py:1076-1109` | 稳定 |
| GET | `/api/eval` | 无 | `questions[][]`（`id/q/opts[{label,delta}]`）、`followups{维度:[...]}`、`dims[{key,name}]` | `server.py:178-180`；`engine.py:1161-1168` | 稳定 |
| GET | `/api/resources` | 无 | `items`（resources 全列）、`stats` | `server.py:181-183`；`store.py:152-155,334-348` | 稳定 |
| GET | `/api/resources/{rid}` | 路径 `rid` | `resource`、`segments`、`knowledge`、`vision`（`data/resources/<rid>/vision.json` 或 null）、`events`（20 条）；未知 → `404 {"error":"no such resource"}` | `server.py:184-202` | 稳定 |
| GET | `/api/node/{nid}` | 路径 `nid` | `knowledge[]`、`segments[]`、`resource` | `server.py:203-213` | 稳定 |
| GET | `/api/reminders` | 无 | `due[{nodeId,title,kind,kindLabel,scenario,due,stage,essence}]` | `server.py:214-217`；`engine.py:998-1016` | 稳定 |
| GET | `/api/calendar.ics` | 无 | `text/calendar`，`VCALENDAR` + 每节点 `VEVENT(UID,DTSTAMP,DTSTART;VALUE=DATE,SUMMARY,DESCRIPTION)` | `server.py:218-227`；`engine.py:1042-1074` | 稳定 |
| GET | `/api/events` | `?n=`（默认 40） | `items[{id,ts,type,text,payload}]` | `server.py:228-230`；`store.py:328-331` | 实验 |
| GET | `/api/variants` | `?n=`（默认 200） | `items[{kind,score,why,a{id,statement,rid,t,title},b{...}}]`；任一端 claim 缺失的对被丢弃 | `server.py:231-246` | 稳定 |
| GET | `/api/strata` | 无 | `total`、`foundation`、`scenario`、`variants` | `server.py:247-253` | 实验 |
| GET | `/api/stats` | 无 | `resources,done,segments,knowledge,relations,evidence,minutes,frames` | `server.py:254-256`；`store.py:334-348` | 实验 |
| GET | `/api/jargon` | `?domain=`、`?rid=`，可同时给 | `version`、`total`、`domains[{code,name,terms,known_terms}]`；带 `domain` 时加 `domain{code,name,requested,fallback}` + `terms[]`；带 `rid` 时加 `rid`、`video{id,title,part}`、`video_terms[]`（≤5）；JSON 校验失败 → `500` | `server.py:257-264`；`jargon.py:237-261` | 实验 |
| GET | `/api/cover` | `?u=`（http 开头） | 图片字节（`image/jpeg` 或 `image/png`）；非 http → `400 {"error":"bad url"}`；拉不到回 1x1 透明 PNG | `server.py:265-267,443-475` | 稳定 |
| POST | `/api/upload` | 头 `X-Filename`（URL 解码）+ `Content-Length`；body 为原始字节 | `{ok,id,size,filename,cap_seconds}`；扩展名不支持/空/超 800MB → `400/413 {"ok":false,"error"}`；落盘失败 → `500` | `server.py:291-293,384-440` | 稳定 |
| POST | `/api/recall` | `{query}` | `query`、`empty`、`intent{branch,name,color,confidence}`、`steps[{nodeId,nodeTitle,branch,branchName,color,move,why,badge,mastery,layer,support,conflict,source{title,up,url,at,t,label}}]`、`gaps[{title,hint}]`、`links[{why,a,b,to,w}]`、`stats{sources,minutes,nodes,seconds}`、`path[]`；无命中时 `empty=true` 且 `intent=null` | `server.py:303-305`；`engine.py:392-565` | 稳定 |
| POST | `/api/intent` | `{query}` | `ok`、`intent{raw,tags,groups,scenes,styles,subjects,poses}`、`steps[{kind,id,statement,why,score,mastery,scene_tags,evidence{rid,t,title,up,frame,clip,bili},variants[]}]`、`gaps[{need,why}]`、`stats{rows,scenario_hits,foundation}` | `server.py:306-308`；`intent.py:84-178` | 实验 |
| POST | `/api/use` | `{id,kind}`；`kind` 缺省 `used` | `{ok,node,msg,crossed}`；未知 id → `{ok:false,error}`（HTTP 200） | `server.py:309-311`；`engine.py:834-863` | 稳定 |
| POST | `/api/eval` | `{answers:[{id,label,delta{维度:数值}}]}` | `{ok,profile,reading[],weak}` | `server.py:312-314`；`engine.py:1171-1223` | 稳定 |
| POST | `/api/resources` | `{url,page?,seconds?}`（`seconds` 缺省 420） | 成功 `{ok,id,duplicate,page}` 或 `{ok,id,duplicate:true,status}`；失败 `{ok:false,error}` | `server.py:315-317,349-381` | 稳定 |
| POST | `/api/knowledge/{kid}` | `{mastery,note,kind}`；`mastery` 缺省 `understood`，`kind` 缺省 `manual` | `{ok:true}` | `server.py:318-324`；`store.py:293-297` | 稳定（⚠ 枚举无校验，C2） |
| POST | `/api/commitment` | `{nodeId,agree?,scenario?,when?,kind?,note?}`；`agree` 缺省 `yes`，`kind` 缺省 `practical` | `{ok,node,due,msg}`；未知节点 → `{ok:false,error}` | `server.py:325-333`；`engine.py:905-945` | 稳定 |
| POST | `/api/review` | `{nodeId,remembered}` | `{ok,node,msg}`；无 commitment → `{ok:false,error}` | `server.py:334-337`；`engine.py:948-995` | 稳定 |
| POST | `/api/tasks` | `{url}` | `{ok:true,info}`（B 站元数据预览）或 `{ok:false,error}`（已翻译成人话，`server.py:59-75`） | `server.py:338-345` | 稳定 |

路由合计 **24** 条（GET 14 + POST 10）。另有两个非 API 出站口，不属于本契约但前端依赖：`GET /media/<相对 RES_DIR 的路径>`（`server.py:268-275`，越界 403，带 Range 与 1 天缓存）与静态文件（`server.py:280-286`，越界 403）。

## 4. 状态机契约

四类状态**必须分开**：它们的事实源、字段、写入点都不同。下面先各自列出，再列出当前被合并污染的位置。

### 4.1 收藏（collected）

| 字段 | 合法取值 | 写入点(file:line) | 读取点(file:line) |
|---|---|---|---|
| `resources.status` | `queued` / `running` / `done` / `error` | `store.py:129`；`run.py:140,330,129`；`server.py:429` | `server.py:369`（查重）；`app.js:644` |
| `resources.id` | `res_` + 10 hex | `store.py:123-134` | `/api/resources`、`find_resource` `store.py:158-161` |
| `nodes[].sources[]` | 对象数组 `{title,up,url,duration,cover,quality,ts}` | `run.py:594-602,604,613,649`；`engine.py:790-792`（合并） | `engine.py:487-492,1078`；`app.js:241-245` |
| `knowledge` 行（claim 入库） | 每条 claim 一行 | `store.py:199-209`（`run.py:310`） | `store.knowledge_of` `store.py:212-221`；`knowledge_all` `store.py:240-262` |
| `events.type` | `intake/queue/upload/ingest` 等 | `store.log` `store.py:322-325` | `/api/events`、`/api/state` 的 `events` |

### 4.2 认知确认（acknowledged）

| 字段 | 合法取值 | 写入点(file:line) | 读取点(file:line) |
|---|---|---|---|
| `nodes[].commitment.agree` | `yes` / `partial` / `no` | `engine.py:915,927-931`（`server.py:325-333`） | `due_reminders` `engine.py:1004`；`calendar_ics` `engine.py:1053`；`app.js:226,270-280` |
| `commitment.kind` | `practical` / `curiosity` | `engine.py:916,927-931` | `engine.py:956-957,1011-1012`；`app.js:262-277` |
| `commitment.scenario/when/note` | 字符串（截 60/40/120 字） | `engine.py:928-929` | `due_reminders` `engine.py:1013`；`calendar_ics` `engine.py:1064-1065` |
| `commitment.at/stage/due/done` | ISO 时间 / int / `YYYY-MM-DD`\|null / bool | `engine.py:930-931`（`stage` 保进度见 `engine.py:919-925`） | `due_reminders`、`calendar_ics` |
| `commitment.lastReview/stopReason` | ISO 时间 / `internalized`\|`schedule-finished` | `engine.py:970-987` | 无（仅人读） |
| `knowledge.mastery`（文本） | `unknown/exposed/understood/practicing/demonstrated`（+遗留 `got`） | `store.py:293-297`（唯一经由 `server.py:320-321`） | `app.js:739-742,809`；`intent.py:19-20,35-44` |

### 4.3 知识掌握（mastery）

| 字段 | 合法取值 | 写入点(file:line) | 读取点(file:line) |
|---|---|---|---|
| `nodes[].mastery` | int 0–100 | `mark_use` `engine.py:842`；`set_commitment` `engine.py:933`；`review` `engine.py:962,966`；`decay` `engine.py:874`；`apply_eval` `engine.py:1206`；`build_initial` `engine.py:186`；`run.py:673`（新节点 0） | `engine.py:435,467,484,502,520,523,1079-1090,1204-1207`；`app.js:169,197`；`tree.js:98,214,247` |
| `nodes[].layer` | `surface`(<50) / `mid`(50–67) / `deep`(≥68) | `layer_of` `engine.py:264-269`，在每次写 mastery 后同步（`engine.py:846,934,990,1207`） | `engine.py:1079-1083`；`app.js:98`（前端自行再判一次） |
| 阈值常量 | `MASTERY_MID=50`、`MASTERY_DEEP=68`、`MASTERY_REVIEWED=80`、`MASTERY_SUNK=75`、`STALE_DAYS=45`、`STALE_MIN_MASTERY=10` | `constants.py:9-21` | `engine.py:28-29` 导入 |

### 4.4 实践验证（practiced）

| 字段 | 合法取值 | 写入点(file:line) | 读取点(file:line) |
|---|---|---|---|
| `nodes[].usedCount` | int ≥0 | `mark_use` `engine.py:844`（仅 `kind != forgot`） | `engine.py:255,1079-1080`；`tree.js:246`；`app.js:68,198` |
| `nodes[].lastUsed` | `YYYY-MM-DD` / null | `mark_use` `engine.py:845` | `engine.py:870,1085-1086,1103` |
| `evidence` 行 | `kind` ∈ 实测 `manual`（store 默认 `auto` 无调用方） | `store.py:296-297`（唯一触发：`POST /api/knowledge`） | 只有 `store.stats()` 计数 `store.py:343`，**无读取路由** |
| `commitment.stage`（复习档位实践） | int，上限为档位表长度 | `review` `engine.py:958-971` | `due_reminders` `engine.py:1014` |

### 4.5 当前被合并污染的位置（冻结前必须先认账）

| 编号 | 位置 | 代码行为 | 被污染的两类状态 | 后果 |
|---|---|---|---|---|
| P1 | `engine.py:932-934` | 认可 `yes/partial/no` → 掌握度 `+4/+1/−5` | 认知确认 → 知识掌握 | 「同意一句话」被计成「掌握 +4%」 |
| P2 | `engine.py:839,843-845` + `app.js:248` | 前端「学会了」发 `kind='learned'`；非 `forgot` 一律 `usedCount+1` 且 `mastery+6` | 认知确认 → 实践验证 | 没实践过也算「调用 1 次」，`health.unused`、降温、检索徽章全部失真 |
| P3 | `engine.py:1206-1207` | 自评后 `mastery = mastery*0.86 + 枝均值*0.14` | 自评 → 知识掌握 | 一次问卷改写全树数值，与任何使用行为无关 |
| P4 | `engine.py:874-876` | `decay` 直接扣 `mastery`（最多 12） | 时间 → 知识掌握 | 没有新证据也能掉分，`layer` 随之翻转 |
| P5 | `engine.py:962` | 复习「记得」`mastery+4` | 自我报告 → 知识掌握 | 回忆 ≠ 实践，却直接推进「内化 68」 |
| P6 | `engine.py:178-186,211-213` | seed 的 `mastery/usedCount/lastUsed` 原样入树，仅 `mastery<50` 时清 `usedCount` | 种子数据 → 知识掌握 + 实践验证 | 冷启动即「41 条里 27 条≥50 分、36 条用过」 |
| P7 | `server.py:320-321` | `body.mastery` 原样写库，无白名单 | 任意写入 → 认知确认 | 任意字符串可成状态，前端高亮失配 |
| P8 | `intent.py:19-20,35-44` | `node.mastery` 若是 int 直接用，否则查 `MASTERY_SCORE` | 两套掌握混读 | 文本 5 档与 0–100 被当作同一刻度排序 |

> 冻结要求：P1–P8 在契约里是**已知债务**，不是可复制的先例。任何 Worker 不得新增同类合并写入；修复需按 §6 改本文 + ADR。

## 5. 不变量（Invariants）

任何 Worker 不得破坏以下 12 条。破坏 = 契约违规，必须回滚或先改契约。

| 编号 | 不变量 | 可执行判定 | 当前守护 | 现状 |
|---|---|---|---|---|
| I1 | `knowledge.t` 必须能被同一 `resource_id` 的某条 `segments` 行 `[start,end]` 覆盖 | `SELECT count(*) FROM knowledge k WHERE NOT EXISTS (SELECT 1 FROM segments s WHERE s.resource_id=k.resource_id AND k.t BETWEEN s.start AND s.end)` 必须为 0 | **无代码校验**（`store.py:199-209` 不查） | 实测 185/185 通过（属巧合式成立） |
| I2 | 无引文、或引文不在本章字幕原文里的 claim 不得入库 | `llm.clean_claims` 对空引文/对不上的引文返回空；`run._locate` 返回 `None` 时跳过该条 | `llm.py:264-291`、`run.py:260-262,309-311`、`tests/test_evidence_gate.py:22-54`、`tests/test_understanding.py:32-46` | 代码已守住；但 `quote` 未落库（C6），事后无法复核 |
| I3 | 模型调用失败不得把资源标成 `analyzer=deepseek` | 有送审章节且零批次成功时 `analyze_full` 抛错；`run.py` 走降级并显式写 `analyzer="rule"` | `llm.py:348-350`、`run.py:281-283`、`tests/test_evidence_gate.py:57-64` | 已守；⚠ 枚举未统一（`rules`/`rule`/`deepseek`，C4） |
| I4 | 前端不得展示未经评测的数值分数 | 代码审查 + 渲染快照：不得出现 `mastery%` 之类未标注「内部排序分」的数值 | **无守护，且当前违反**：`app.js:169,197`、`tree.js:98,193,214,247` | 违反（C9） |
| I5 | 未发生实践证据不得判「掌握」（`layer=deep` / `mastery≥68`） | 任何把 `mastery` 抬到 ≥68 的写入，必须同时存在 `usedCount≥1` 或 `evidence` 行 | **无守护**：P1/P3/P5 均可在零实践下抬到 deep | 违反风险（P1/P3/P5） |
| I6 | SQLite 是唯一权威源；Markdown/JSON 只能单向投影，不得反向覆盖库 | 启动与读路径只能读 kv（+首次 `build_initial`）；不得存在第二处 `save_state` 目标 | 部分违背：`engine.py:226-233` 读 `state.json` 回退（C1） | 违反（回退路径存在即违约） |
| I7 | `knowledge.segment_id` 必须存在且属于同一 `resource_id` | 对 `knowledge` 左连 `segments`，`s.id IS NULL OR s.resource_id != k.resource_id` 必须为 0 | 无代码校验，无外键 | 实测 0 违规（当前流水线必传，`run.py:302-311`） |
| I8 | 同 resource 的 `segments` 时间窗不重叠，`idx` 从 0 连续且唯一 | `run._demo_chapters` 裁掉重叠（`run.py:88-118`），最后统一重排 `idx`（`run.py:119-121`） | `run.py:88-121` | 已守 |
| I9 | 枚举必须白名单：`resources.status`、`resources.analyzer`、`commitment.agree`、`commitment.kind`、`knowledge.mastery`、`knowledge.kind`、`knowledge.level`、`claim_variants.kind` | 写入处用 in 判断；不合格拒绝或归一到默认 | 部分：`engine.py:915-916`、`run.py:265-266`、`stratify.py:278`；`server.py:320` 与 `analyzer` 无（C4/P7） | 部分违反 |
| I10 | `claim_variants` 只能连「不同视频」的两条 claim，且每条最多 2 个变体 | 同 resource 不判（`stratify.py:244-245`），`max_per_claim=2`（`stratify.py:230,255-259`） | `stratify.py:230-261` | 已守（实测 11 行） |
| I11 | 单一写入口：所有写库必须经 `store.py` 的写入函数；状态树只经 `engine.save_state` | grep 断言：`app/` 内不得出现 `sqlite3.connect`、`open(...,'w')` 直写 `.db` | `store.py:72-97` 是唯一 `connect()` | 已守 |
| I12 | `data/resources/<rid>/` 下的派生物（`frames/`、`vision.json`、`transcript.json`、`chapters.json`）不是事实源，不得据此改判知识或掌握度 | 任何把 `vision.json`/`chapters.json` 当结论写库的路径视为违规 | 目前仅 `server.py:192-199` 原样透传给前端 | 已守 |

## 6. 变更流程

改契约 = 改本文 + 写 ADR + 架构角色审批 + 通知受影响 Worker，一步不能省。

| 步骤 | 动作 | 产出 | 谁做 |
|---|---|---|---|
| 1 | 提交契约差异：改哪张表/哪条路由/哪条不变量，为什么 | 本文件对应章节的 diff | 提案 Worker |
| 2 | 写 ADR：背景、被否方案、影响面、回滚方案 | `docs/adr/ADR-xxx.md` | 提案 Worker |
| 3 | 架构角色审批：确认没有第二权威源、没有跨类状态写入、不变量仍自洽 | ADR 上的批准记录 | architecture 角色 |
| 4 | 影响面通知：列出所有读/写该字段的 Worker 与前端调用方 | 受影响清单（§2/§3 的 `file:line` 即索引） | 提案 Worker |
| 5 | 按新契约实现 + 补测试（`tests/`，`python -m pytest tests -q` 全绿） | 代码 + 测试 | 实现 Worker |
| 6 | 回填本文：更新 `file:line`、枚举、冲突表；重新冻结 commit 与日期 | 新版 `docs/specs/contracts.md` | 提案 Worker |

禁止：不改本文直接改 schema/接口语义；在对话里口头豁免；把「顺手重构」夹带进契约变更（`AGENTS.md` 第三条同样适用）。

本文件冻结于 commit 358326b，2026-12-01
