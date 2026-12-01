# T06 独立 QA 测试记录

> 执行者：独立 QA（非开发）。执行时间：2026-12-01 22:05–22:20（Asia/Shanghai）。
> 被测目录：`D:\yishi-h3`（独立 worktree，HEAD `a72015a`）。Python：`C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe`（3.12.14）。
> 服务：`python app\server.py --port 8913`（cwd 必须是 `D:\yishi-h3`）。素材：`BV1Fs4y1i7qN`（89.6s）、`BV1sDK1zqEQs`（38.5s）。
>
> 数据处置：开测时 `D:\yishi-h3\data` 里已有上一轮修复自测留下的库（`res_d8efa4f45b` / `res_8ee9d36c82`，22:00 生成）。为拿到本轮独立证据，已整体移到 `D:\yishi-h3\data\_pre_qa_20261201_2200\`，从空库开测；未改动 `D:\黑客松\黑客松dsh\data`。

## 结论（PASS 9 / FAIL 3 / BLOCKED 0 / NOT_RUN 1）

| 状态 | 数量 | 编号 |
|---|---|---|
| PASS | 9 | 1、2、3、5、6、7、10、11、12 |
| FAIL | 3 | 4、8、9 |
| BLOCKED | 0 | — |
| NOT_RUN | 1 | 13 |

## 逐条结果

| 编号 | 检查项 | 状态 | 命令 | 退出码 | 证据/输出摘要 |
|---|---|---|---|---|---|
| 1 | 空数据库启动：页面/API 正常、无别人知识（种子 41 节点） | PASS | `$py app\server.py --port 8913`（后台）；`curl.exe -s -o NUL -w "%{http_code}" http://127.0.0.1:8913/`；同法请求 `/api/health` | 0；HTTP 200 | 空库首启 `/api/health` → `sources=0, nodes=0, branches=1, moves=0`；首页 8925B、`/styles.css` 46213B、`/app.js` 53529B 全 200。首支视频摄入事件为「新增 1」，即树 0→1，不是 41。headless DOM（Chrome `--dump-dom`，exit 0，DOM 8537B）标题「弈识 YISHI · 个人认知智能体」，可见「2 根枝 · 2 个知识点」（当时已摄入 2 支），无种子节点。注：本 worktree 的 `data/seed_*.json` 已在工作树删除（`git status` 显示 `D`），未构造「种子文件存在」的对照。 |
| 2 | 真实视频摄入（命令/退出码/耗时/章节/claim） | PASS | `& $py tools\ingest_cli.py https://www.bilibili.com/video/BV1Fs4y1i7qN`；`...BV1sDK1zqEQs` | 0；0 | ① BV1Fs4y1i7qN：20.2s（脚本内 19.2s），1 章，3 claim，`analyzer=deepseek`，`subs=local-asr:sensevoice-small`；② BV1sDK1zqEQs：21.6s（内 20.7s），2 章，4 claim，`analyzer=deepseek`，真实 B 站下载 + 本地 ASR + DeepSeek 理解。 |
| 3 | 真实知识提取及证据校验（t 是否在所属 segment 内） | PASS | 附录 A1（SQLite 巡检脚本） | 0 | 首轮 3/3：t=29.13 / 53.63 / 53.63 全部 ∈ segment [0.59, 89.61]，`MISSING_EVIDENCE=0`；当前全库 7/7 条 t 均在所属 segment 内。附注：video2 有一条 t=13.62 ∈ [0, 26.87]，但断言与最近字幕的 bigram 重合仅 0.14（断言由两句字幕综合而成），属「时间正确、字面支撑弱」，见 F8。 |
| 4 | 重复知识归并（再摄入一次：新增 0 / 并入 N） | FAIL | API：`POST /api/resources` 同链接；CLI：重跑 `ingest_cli.py` 同链接 | 0 / 0 | API 路径：`duplicate=true`，resources/segments/knowledge 前后不变（2/3/7），整条被查重挡掉、没有发生「并入」。CLI 路径：打印 `[skip] already ingested: res_e1a9659ab2 done` 后仍继续执行 `run.process`，knowledge 3→6、segments 1→2、`added=0 / merged=3`，但节点 moves 3→4（多出 1 条同义 claim「底沙能培养大量硝化细菌，是分解有害物质的基础」）。再次重灌后 moves 累计 9，其中 3 条是「放鱼不要太多」的同义变体。与 `docs/specs/ingest.md:15/107`「已完成资源直接返回 duplicate、第二次不重跑、不新增行」不一致。 |
| 5 | 个人真实经历写入（/api/commitment 写入并读回） | PASS | `POST /api/commitment`（UTF-8 bytes body）+ `GET /api/state` | 0；HTTP 200 | 写入 `nodeId=n_3adef993, agree=yes, scenario=周末在阳台开一个古法缸, when=这个月, note=QA 写入：想验证个人经历能落库并读回`；读回逐字一致，`due=2026-12-02, stage=0, done=false`，`/api/reminders` 当天为空（未到期，正确）。副产物：mastery 0→4（见 #8）。 |
| 6 | 记忆归纳与来源追溯（视频/UP/秒数） | PASS | `POST /api/recall`（UTF-8 body） | 0；HTTP 200 | query「家里想开一个古法缸，底沙和植物怎么弄，鱼能养多少」→ intent=养鱼、2 steps；每步 `source={title: 告诉你古法养鱼的原理… · P1 底沙植物古法养鱼, up: 圣光高照, url: https://www.bilibili.com/video/BV1Fs4y1i7qN?p=1, at: ...&t=53 / &t=29, t: 53.63 / 29.13}`。H3-1 的 `&t=0&t=53` 重复参数已修复（单一 `t=`）。 |
| 7 | 跨领域/跨视频碰撞（node.conflicts） | PASS | `& $py tools\ingest_cli.py ...BV1sDK1zqEQs`；`GET /api/state` | 0；HTTP 200 | 第二支视频 20.7s（墙钟 21.6s）、2 章 / 4 claim 入树后，`n_3adef993.conflicts` 共 2 条：A「底砂清理不动时，直接清空底砂、改用石板铺底是可行做法」vs B「底沙能培养大量硝化细菌，推荐火山石加水草泥再加点溪流沙」，why「一个清空底砂，一个推荐保留底砂」；另一条 why「清空底砂与底砂培养硝化细菌矛盾」。资源侧 `conflicts=2`。注：两支视频同属「养鱼」枝，本轮验证的是跨视频冲突，不是跨枝/跨领域冲突（见「未能验证」）。 |
| 8 | 用户反馈：/api/use、/api/commitment 改变状态；认可是否误加掌握度 | FAIL | `POST /api/use`；`POST /api/commitment` | 0；HTTP 200 | `/api/use`：mastery 4→16（+12）、usedCount 0→1、lastUsed=2026-12-01，未知 id → `ok=false`。但 `agree=yes` 仍使 mastery 16→20（+4）——**认可误加掌握度仍在**。`agree=no` 在 0 掌握度节点上 0→0（−5 被 clamp），`due` 为空。另：`docs/specs/commitment.md:24` 与 `tests/test_engine.py` 都把 +4 写成预期，说明这是规格层面的产品判定，只改代码会打红测试。 |
| 9 | Markdown 导出能力 | FAIL | `Get-ChildItem -Recurse` 查 `export/vault/compose`；`curl.exe ... /api/export`、`/api/markdown`、`/api/compose` | 0 / HTTP 404 / 404 / 404 | 仓库没有 `tools/export_vault.py`（唯一匹配是 `decompose_vibe.py`）；`/api/export`、`/api/markdown`、`/api/compose` 全 404；`POST /api/compose` → `{"error":"unknown endpoint"}`。仓库自己的 `app/web/compare.html` 写着「0 导出到 Obsidian 的能力（待做）」「导出能力还没做（已知短板）」。能力确实不存在，不是参数问题。 |
| 10 | 重启恢复 | PASS | 停 job → 重新 `$py app\server.py --port 8913` | 0 | 重启前后完全一致：`resources=2, segments=4, knowledge=10, nodes=2, branches=2`；n_3adef993 `mastery=20, usedCount=1, conflicts=2, commitment.scenario=客厅换水时顺手看看底砂` 保留；重启后 `/api/recall` 仍返回带来源步骤。（随后 #11 的垃圾 key 重灌改动了 video1 资源，属后续用例。） |
| 11 | 模型失败及异常输入（不编造） | PASS | `$env:YISHI_LLM_KEY='sk-garbage-...'` 后直接调 llm + 重灌；异常输入 | 0 | 直接调用：`available=True`，`chat` → `HTTPError 401`，`analyze_full` → `RuntimeError: 模型调用全部失败（1 章，0 批成功）`，`judge_pairs` → `[{'relation':'','why':''}]`，`systemize` → `{}`（空结果，无编造）。垃圾 key 重灌 BV1Fs4y1i7qN：exit 0、status=done、`analyzer=rules`（未冒充 deepseek），事件「DeepSeek 理解失败，回退规则抽取」；3/3 条 claim 是字幕原文逐字子串、t 均在段内（`FABRICATED_OR_OUT_OF_RANGE=0`）。异常输入：空 query → `empty=true`；无关 query「量子计算与深海采矿」→ `empty=true, steps=0`；非法链接 → `ok=false` 中文提示；未知 node → `ok=false`；非法 BV → `ok=false`。 |
| 12 | 用户隐私隔离（本机路径/用户名） | PASS | 附录 A2（15 个目标，14 个成功响应 + 正则扫描） | 0 | `/`、`/app.js`、`/api/state`、`/api/health`、`/api/resources`、`/api/resources/{rid}`、`/api/node/{nid}`、`/api/events`、`/api/stats`、`/api/strata`、`/api/variants`、`/api/reminders`、`/api/calendar.ics`、`/api/eval` 的响应中，`DuanJu`、`C:\Users`、`yishi-h3`、`黑客松`、`AppData` 命中 **0**（`/api/jargon` 本身崩溃，见 F4，不计入响应）；DOM 只显示「本地 · 无需登录」。注：源码 `app/pipeline/asr.py:14,17` 硬编码 `C:\Users\DuanJu\yishi-models`，运行期未回显；异常路径是否泄漏见 F9。 |
| 13 | 普通 LLM 与弈识同题对照 | NOT_RUN | 检索仓库基线 | — | 没有对照基线：`docs/audit/T00-C-frontend.md`（F12）明写「无通用模型基线」，`docs/audit/T00-C-frontend.md:115` 也写「无普通模型对照数据」。缺：固定的同题问题集、普通 LLM 的原始回答、统一评分规则/盲评、样本与随机性控制、独立测试集；现在跑只会变成自评，因此不跑。 |

## 失败与阻塞明细

### F1（对应 #4，P1）重复摄入不幂等：CLI 打印 skip 仍重跑，重复写 segment/knowledge/来源

- **现象**：同一支视频再跑一次 `tools/ingest_cli.py`，输出 `[skip] already ingested`，但紧接着仍执行 `run.process`：knowledge 3→6、segments 1→2；`added=0/merged=3`，但节点 moves 3→4（新增同义 claim）；再经 #11 的垃圾 key 重灌后节点 `sources` 变成 4 条记录但只有 2 个不同 URL，`support` 被重复计数（UI 显示「4 源」「压缩自 5 条收藏」，而实际资源只有 2 条）。
- **复现**：
  ```powershell
  cd D:\yishi-h3
  & $py tools\ingest_cli.py https://www.bilibili.com/video/BV1Fs4y1i7qN   # 第一次：knowledge=3
  & $py tools\ingest_cli.py https://www.bilibili.com/video/BV1Fs4y1i7qN   # 第二次：仍重跑
  ```
  ```powershell
  # API 路径对照（这条是符合 spec 的）
  Invoke-RestMethod -Uri http://127.0.0.1:8913/api/resources -Method Post `
    -Body ([Text.Encoding]::UTF8.GetBytes('{"url":"https://www.bilibili.com/video/BV1Fs4y1i7qN"}')) `
    -ContentType 'application/json; charset=utf-8'
  # → {"ok":true,"id":"res_...","duplicate":true,"status":"done"}，stats 不变
  ```
- **严重度**：P1（用户重复贴同一链接/工具重跑会累积重复证据与 claim，越跑越脏）。
- **建议归属**：`tools/ingest_cli.py` 的 skip 分支（打印 skip 后仍 `run.process`）与 `docs/specs/ingest.md:15/107` 的验收条款；claim 层去重见 claim-merge 已知限制 #5。

### F2（对应 #8，P1）认可（agree=yes）仍给掌握度 +4，「认可」被当成「用过」

- **现象**：同一节点 16% 时再点「认可」，返回 `msg=记下了，2026-12-02 回来复习一次`，mastery 16→20。认可只代表「我同意这条说法」，不是「我调用过」，不应与 `/api/use`（+12、usedCount+1）共用掌握度通道。
- **复现**：
  ```powershell
  # 先 /api/use 把 mastery 提到 16，再 /api/commitment agree=yes
  Invoke-RestMethod -Uri http://127.0.0.1:8913/api/commitment -Method Post `
    -Body ([Text.Encoding]::UTF8.GetBytes('{"nodeId":"n_3adef993","agree":"yes"}')) `
    -ContentType 'application/json; charset=utf-8'
  (Invoke-RestMethod http://127.0.0.1:8913/api/state).nodes | ? id -eq 'n_3adef993' | % mastery
  # → 20（此前 16）
  ```
- **严重度**：P1（掌握度是排序/提醒/内化的核心信号，认可即加分会让「同意过」冒充「内化」）。
- **建议归属**：commitment 规格与实现（`docs/specs/commitment.md:24`、`app/engine.py:982`、`tests/test_engine.py` 的 `test_agree_adjusts_mastery_up_disagree_down`）。这不是回归，是规格本身把 +4 写成预期，需要先改 spec 再改代码与测试。

### F3（对应 #9，P1）Markdown 导出能力不存在

- **现象**：没有导出命令、没有 API、UI 也没有入口；仓库自述为「待做」。
- **复现**：
  ```powershell
  curl.exe -s -o NUL -w "%{http_code}`n" http://127.0.0.1:8913/api/export      # 404
  curl.exe -s -o NUL -w "%{http_code}`n" http://127.0.0.1:8913/api/markdown    # 404
  curl.exe -s -o NUL -w "%{http_code}`n" http://127.0.0.1:8913/api/compose     # 404
  Get-ChildItem D:\yishi-h3 -Recurse -File -Include *.py | ? Name -match 'export|vault'
  # → 0 个导出脚本（只有 decompose_vibe.py）
  ```
- **严重度**：P1（FAQ/README 把「导出进 Obsidian」当卖点，实际点不出来；按本轮清单判定为能力缺失）。
- **建议归属**：导出 issue（`docs/RELEASE-v0.5.md` 记为 issue #7 P0；`docs/ROADMAP-v0.6.md` 也列在第一位）。

### F4（额外发现，P2）`GET /api/jargon` 直接抛异常断开连接，返回不了 JSON

- **现象**：`curl` 得到 `http=000`，exit 52；服务端 traceback `FileNotFoundError: 'D:\\yishi-h3\\data\\jargon.json'`（`app/jargon.py:74` 经 `server.py:260`）。主页面未调用该端点，因此不影响首页渲染，但 API 契约里的端点不可用。
- **复现**：
  ```powershell
  curl.exe -s -o NUL -w "http=%{http_code}`n" --max-time 10 http://127.0.0.1:8913/api/jargon
  # http=000，curl exit 52；服务端日志见 FileNotFoundError data/jargon.json
  ```
- **严重度**：P2。
- **建议归属**：jargon 数据依赖 / T05 前端数据接口；`data/jargon.json` 在 worktree 已删除（`git status` D），端点应返回结构化 404/500 而不是断连。

### F5（额外发现，P1）ASR 噪声成为节点名，并把噪声 claim 排到召回最前

- **现象**：第二支视频第 2 章标题为「大家都你甜蜜的皮」（ASR 误识），直接成为节点名；其两条 claim「接下来把小花盆放回来。」「搞定了，这样缸里干净多了。」在召回「底砂要不要全部扔掉」时排在第 1、2 位，真正相关的「底砂清理不动时，直接清空底砂、改用石板铺底是可行做法」排第 3。H6-2 仍未修复。
- **复现**：
  ```powershell
  # POST /api/recall {"query":"底砂要不要全部扔掉"}
  # → steps[0]=接下来把小花盆放回来。 steps[1]=搞定了，这样缸里干净多了。 steps[2]=底砂清理不动时…
  ```
- **严重度**：P1（核心召回被噪声占位）。
- **建议归属**：#16「枝名生成收紧」；同时 `chapterize`/`analyze_full` 对短章节的跳过策略（见 F6）。

### F6（额外发现，P2）被模型跳过的短章节仍用规则抽 claim，产出无知识价值条目

- **现象**：video2 第 2 章因字幕太短被 `_prefilter` 跳过（事件「送 1 章，跳过 1 章」），但流水线仍对该章执行 `extract.extract()`，于是「接下来把小花盆放回来。」「搞定了，这样缸里干净多了。」进入知识表并成为节点 moves。
- **复现**：`python tools/ingest_cli.py https://www.bilibili.com/video/BV1sDK1zqEQs`，查看 `knowledge` 中 `t=30.71/35.72` 两条。
- **严重度**：P2（噪声知识，且与 F5 联动）。
- **建议归属**：`app/pipeline/run.py` 的 `items = ch.get("knowledge") or extract.extract(...)` 分支 / #16。

### F7（额外发现，P2）来源与 claim 去重缺失：同 URL 重复计入 support，同义 claim 并存

- **现象**：节点 `n_3adef993` 有 4 条 `sources` 但只有 2 个唯一 URL（BV1Fs4y1i7qN 被重复挂 2 次）；moves 9 条里有 3 条是「放鱼不要太多」的同义变体（第 2、6、7 条），`support` 也没有合并。
- **严重度**：P2（UI「4 源」「压缩自 5 条收藏」与 2 条真实资源不符，指标失真）。
- **建议归属**：claim-merge 已知限制 #5（`_attach` 不去重）；`graft` 对同一视频重复来源也未去重。

### F8（额外发现，P2）断言的时间在段内，但字面证据弱

- **现象**：video2 的 claim「底砂清理不动时，直接清空底砂、改用石板铺底是可行做法」t=13.62，落在 segment [0, 26.87] 内；但它与最近字幕「可算清理干净了，缸底…石板铺满」的 bigram 重合仅 0.14，前半句来自更早的字幕。`_locate` 只保证「有字面重合」，不保证断言整体被该秒字幕支撑。
- **严重度**：P2（证据链在形式上成立、语义上偏弱，容易让用户点开秒数后对不上原话）。
- **建议归属**：evidence-gate 规格（`docs/specs/evidence-gate.md`）；本轮不把它算作 #3 失败（#3 只要求 t ∈ segment）。

### F9（额外发现，P2）源码硬编码本机绝对路径（运行期未回显，但错误路径有泄漏风险）

- **现象**：`app/pipeline/asr.py:14,17` 默认值写死 `C:\Users\DuanJu\yishi-models\...`；本轮 14 个成功响应的页面/API 未命中该路径（`/api/jargon` 崩溃，见 F4），但 ASR 异常若被写进 `resources.error`，`/api/resources` 会原样返回（本轮未触发）。
- **严重度**：P2（分发/录屏时暴露本机用户名；错误路径是潜在泄漏面）。
- **建议归属**：隐私/配置清理（可用环境变量或 `~` 展开，不要写死用户名）。

## 未能验证的项

1. **种子 41 节点的显式加载路径**：本 worktree 的 `data/seed_*.json` 已被删除（`git status` 显示 `D data/core_extract.jsonl / core_groups.json / jargon.json / seed_life.json / seed_visual.json / vibe_decompose.json`），空库本就没有种子可加载，因此「文件存在 + 未设 `YISHI_LOAD_DEMO_SEED`」的对照未构造；只能证明本环境空库 0 节点、首支视频新增 1。
2. **页面像素级渲染**：只做了 headless `--dump-dom`（已验证 JS 执行后的 DOM 与文案），没有落盘截图、没有检查文字颜色/对比度；受「只允许写 T06-QA.md」约束未产出图片。
3. **跨枝/跨领域冲突**：两支视频都落在「养鱼」枝，只验证了跨视频冲突；`_conflict_snapshot` 的「同枝优先 + 补其它枝」跨枝路径没有实测（需要两条不同领域的对立说法）。
4. **长视频/更多领域**：只测 89.6s 与 38.5s 两支；未测 >5 分钟、多 P、无字幕、充电试看片段等路径。
5. **模型部分失败/超时**：只测了 401 全失败；没有测「部分批次成功、部分失败」、429 重试、超时后的行为。
6. **复习闭环**：只做了首次 `/api/commitment` 与 `/api/reminders`，没有跑 `/api/review`（记得/忘了）、档位推进、内化停提醒、重复表态保留进度。
7. **普通 LLM 同题对照**：无基线（见 #13），NOT_RUN。
8. **隐私异常路径**：正常响应无路径/用户名；未构造 ASR 失败把路径写进 `error` 的场景。

## 附录：关键复现命令

```powershell
$py = "C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"
cd D:\yishi-h3
& $py app\server.py --port 8913        # 后台 job
```

### A1 证据链校验（摘要输出）

```powershell
$code = @'
import sqlite3, json, re, os
c = sqlite3.connect(r"D:\yishi-h3\data\yishi.db"); c.row_factory = sqlite3.Row
def grams(s):
    s = re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9]", "", s or "")
    return {s[i:i+2] for i in range(len(s)-1)}
bad = 0; total = 0
for r in c.execute("select id from resources"):
    for s in c.execute("select id,start,end from segments where resource_id=?", (r["id"],)):
        tpath = os.path.join(r"D:\yishi-h3\data\resources", r["id"], "transcript.json")
        cues = json.load(open(tpath, encoding="utf-8"))["cues"] if os.path.exists(tpath) else []
        for k in c.execute("select id,statement,t from knowledge where resource_id=? and segment_id=?", (r["id"], s["id"])):
            total += 1
            inside = s["start"] - 0.01 <= k["t"] <= s["end"] + 0.01
            cue = min(cues, key=lambda x: abs(x["start"]-k["t"])) if cues else {"text":"","start":-1}
            ov = len(grams(k["statement"]) & grams(cue["text"])) / max(1, len(grams(k["statement"])))
            ok = inside and ov >= 0.25
            if not ok:
                bad += 1
                print("WEAK/BAD", k["id"], k["t"], s["start"], s["end"], "overlap=%.2f" % ov)
print("TOTAL", total, "MISSING_OR_UNGROUNDED", bad)
'@
$code | & $py -
# 首轮输出：3/3，t=29.13/53.63/53.63 ∈ [0.59,89.61]，MISSING_EVIDENCE=0
# 全库输出：TOTAL 7，唯一一条弱支撑是 video2 t=13.62 overlap=0.14（t 仍在段内）
```

### A2 隐私扫描（15 个目标，`/api/jargon` 失败）

```powershell
$urls = @('/', '/app.js', '/api/state', '/api/health', '/api/resources',
  '/api/resources/res_02b10e9d50', '/api/node/n_3adef993', '/api/events',
  '/api/stats', '/api/strata', '/api/variants', '/api/jargon', '/api/reminders',
  '/api/calendar.ics', '/api/eval')   # res id 用当前库里的；扫描时用的是当时的 res_e1a9659ab2
$patterns = 'DuanJu|C:\\Users|yishi-h3|黑客松|AppData|dsh-runtimes'
foreach ($u in $urls) {
  try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:8913$u" -UseBasicParsing -TimeoutSec 20
    $text = [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray())
    "{0} -> {1} len={2} matches={3}" -f $u, $r.StatusCode, $text.Length, ([regex]::Matches($text, $patterns)).Count
  } catch { "{0} -> ERR {1}" -f $u, $_.Exception.Message }
}
```

### A3 headless DOM（页面实际渲染）

```powershell
# Chrome 通过 python subprocess 调起，stdout 直接读；DOM 未落盘（Chrome 自身 profile 在 %TEMP%）
# 结果：exit=0，dom_len=8537，TITLE=弈识 YISHI · 个人认知智能体
# 可见文本含「2 根枝 · 2 个知识点」「底沙植物古法养鱼 20% · 4源」
```

## 结论与是否建议验收

本轮真实链路能跑通的部分是扎实的：两支真实视频都走到 `analyzer=deepseek`、claim 的 t 全部落在所属 segment 内、召回带视频/UP/秒数、两支视频的对立说法被识别为 2 条 `node.conflicts`、重启后数据完整、垃圾 key 下如实降级为规则抽取且 0 编造。H3-1（`&t=0&t=53`）也确认修复。

但仍有三个清单内失败：**重复摄入会重复写数据（#4）**、**认可仍误加掌握度（#8）**、**Markdown 导出能力不存在（#9）**；另有 `/api/jargon` 崩溃、ASR 噪声节点污染召回等额外缺陷。按本轮验收口径，不建议通过。

建议：不可验收，认可仍会 +4 掌握度、重复摄入会重复写数据，且 Markdown 导出能力不存在。

---

## 复核更正（lead，2026-12-01 22:30）

QA 的三条 FAIL 里有两条是**测试环境问题，不是产品缺陷**。逐条复核如下，原文保留不删。

### #8 认可仍 +4 —— **结论失效（应为 NOT_RUN）**

- 原因：QA 跑的 `D:\yishi-h3` 停在 `a72015a`，**不包含**状态分离修复 `ec937f7`
  （该修复在 `agent/t32-state-separation`）。
- 复测（在含修复的分支 HEAD，直接调用）：
  ```
  after agree: mastery= 16 confirm= {'agree': 'yes', 'count': 1, ...}
  ```
  `mastery` 16 → 16，未变化；只增加 `confirm` 计数。
- 对应测试：`test_agree_records_confirmation_without_touching_mastery`、
  `test_seventeen_agreements_do_not_make_a_node_mastered`。

### `/api/jargon` 抛 FileNotFoundError —— **测试环境问题**

- 原因：QA 开测前把整个 `data/` 归档到 `_pre_qa_...`，`data/jargon.json` 因此不在原位。
- 事实：该文件是 git 跟踪的（`git ls-files data/jargon.json` 有输出），
  干净 checkout 下存在，接口正常。
- 结论：不记为产品缺陷；但"运行期依赖的文件不在代码里"这种误判容易发生，保留记录。

### #4 重复摄入、#9 导出缺失 —— **确认成立**

- `tools/ingest_cli.py` 打印 `[skip]` 后仍调用 `run.process()`：已修（`should_skip()`，`--force` 才重跑）
- Markdown 导出能力确实不存在：已补 `tools/export_vault.py`（单向投影，只写不读）

### 其余 QA 发现

`/api/use` 正常、冲突 2 条、重启一致、垃圾 key 降级不编造、隐私未回显 —— 与本轮修复一致，保留。
`asr.py` 硬编码 `C:\Users\DuanJu` 属真实缺陷（P1），已记录待修。

