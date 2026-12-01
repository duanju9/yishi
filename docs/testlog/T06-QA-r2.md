被测提交：c072060（已核对）

# T06 独立 QA（第二轮）· agent/release 合并候选

> 执行者：独立 QA（非开发）。执行时间：2026-12-01 22:20–22:33（Asia/Shanghai）。
> 被测目录：`D:\yishi-qa2`（detached HEAD，唯一允许的目录）。Python：`C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe`（3.12.14）。
> 服务：在 `D:\yishi-qa2` 下 `python app\server.py --port 8915`（后台作业 `pwsh-685df0d3e6454e83`，重启后为 `pwsh-5e960ff85e764bfd`）。
> 素材：`BV1Fs4y1i7qN`（古法养鱼，90s）、`BV1sDK1zqEQs`（底砂全扔，38.5s），均走 `tools\ingest_cli.py`。
> 数据处置：开测时 `data\` 无 `yishi.db`，未删除/移动 `data\` 任何文件；`data\jargon.json`（11531B）与 `seed_life.json`/`seed_visual.json` 全程保留。未对 `D:\yishi-qa2` 做任何 git 写操作，`git status --porcelain` 收测时仍为空。
> 未触碰：`D:\黑客松\黑客松dsh\data`（用户实时库）、`D:\yishi-h3`（上一轮现场）。本轮唯一写入的用户目录文件就是本报告。

## 一、提交钉死（开测第一件事）

```
PS D:\yishi-qa2> git -C D:\yishi-qa2 log --oneline -1
c072060 Merge branch 'agent/t07-export' into agent/release        (exit 0)
PS> git -C D:\yishi-qa2 branch --contains c072060
* (no branch)          ← detached
+ agent/release
PS> git -C D:\yishi-qa2 status --porcelain    → 空输出 (exit 0)
```

**结论：`c072060` 已核对，detached + `agent/release` 同时包含该提交，工作树干净。** 上一轮「测了旧提交」的前提不复存在。

> 与上一轮报告的差异：上一轮的 3 条 FAIL（#4 重复摄入、#8 认可加掌握度、#9 Markdown 导出）在本提交上**全部复测通过**（下方 #4/#8/#9 有独立命令与退出码）。本轮新发现 1 条上一轮标 PASS 的缺陷（#6 来源错配，见 F1）。

## 二、结论计数

| 状态 | 数量 | 编号 |
|---|---|---|
| PASS | 11 | 1、2、3、4、5、7、8、9、10、11、12 |
| FAIL | 1 | 6 |
| BLOCKED | 0 | — |
| NOT_RUN | 1 | 13 |

## 三、逐条结果

| 编号 | 检查项 | 状态 | 命令 | 退出码 | 证据摘要 |
|---|---|---|---|---|---|
| 1 | 空库启动（无种子节点） | PASS | `python app\server.py --port 8915`（后台）；`curl.exe -s -o NUL -w "%{http_code}" http://127.0.0.1:8915/api/health`；`curl.exe -s .../api/stats`；`curl.exe -s .../` ；种子比对脚本 `qa2_seedcheck.py` | 0；HTTP 200 | 空库首启 `/api/health` → `sources=0, nodes=0, branches=1, moves=0`；`/api/stats` → `resources=0, segments=0, knowledge=0`；首页 200、8925B；`data\seed_life.json`(27530B)+`seed_visual.json`(35213B) 共 **41 个种子节点在盘上**，`/api/state` 中命中 **0 个**（脚本 exit 0），`state.nodes` 只有后续真实摄入的 2 个。种子默认不加载（`YISHI_LOAD_DEMO_SEED=1` 才加载，`app/engine.py:137-171`）。 |
| 2 | 真实视频摄入 | PASS | `python tools\ingest_cli.py https://www.bilibili.com/video/BV1Fs4y1i7qN`；同法 `...BV1sDK1zqEQs` | 0；0 | ① 20.9s（脚本内计时），`res_96025615b9`，1 章 3 claim，`analyzer=deepseek`，`subs=local-asr:sensevoice-small`；② 22.8s，`res_a29357bd63`，2 章 5 claim，`analyzer=deepseek`，`subs=local-asr:sensevoice-small`。真实 B 站下载 + 本地 SenseVoice ASR + DeepSeek 理解，claim 落到 `knowledge` 表（首支：t=29.13/53.63/53.63）。附带质量问题见 F4。 |
| 3 | 证据校验（claim 的 t 落在 segment 区间） | PASS | `qa2_evidence.py`（SQLite 只读巡检：knowledge.t vs segments.start/end） | 0 | **8/8 条 t 落在所属 segment 内**，`OUT_OF_RANGE=0`、`MISSING_SEGMENT=0`；#11 的 `--force` 重灌后复测 11/11 仍全在区间内。逐条：`t=29.13∈[0.59,89.61]`、`53.63∈[0.59,89.61]`×2、`0.0∈[0.0,26.87]`×2、`13.62∈[0.0,26.87]`、`30.71∈[26.87,38.53]`、`35.72∈[26.87,38.53]`。补充：只有 2/8 是字幕原文逐字子串，其余是模型改写（`evidence-gate.md` 的判据是「与某条字幕至少一处二字重合」，明确拒绝提高字面阈值，故不算违规）；`knowledge.quote` 未落库（`evidence` 表 0 行），属该 spec 的「非目标/后续」。 |
| 4 | 重复摄入（同一视频再跑一次） | PASS | 重跑 `python tools\ingest_cli.py https://www.bilibili.com/video/BV1Fs4y1i7qN`；`POST /api/resources`（UTF-8 bytes body，同链接） | 0；HTTP 200 | CLI：打印 `[skip] already ingested: res_96025615b9 status=done（要重跑加 --force，会产生重复知识）` 后**立即返回**；前后快照完全一致 `resources=1, segments=1, knowledge=3, relations=0`，节点 `moves=3, sources=1`。API：`{"ok": true, "id": "res_96025615b9", "duplicate": true, "status": "done"}`，随后全库 `resources=2, segments=3, knowledge=8` 不变。上一轮的「打印 skip 仍继续 `run.process`」缺陷已修（`tools/ingest_cli.py:19-28`）。`--force` 主动重跑的行为另见 F2。 |
| 5 | 个人经历写入 | PASS | `POST /api/commitment`（`json.dumps(...,ensure_ascii=False).encode("utf-8")`）+ `GET /api/state`（`qa2_commit.py`） | HTTP 200；0 | 写入 `nodeId=n_940261b6, agree=yes, scenario=周末在阳台开一个古法缸, when=这个月, note=QA-r2 写入：验证个人经历落库并读回, kind=practical`；读回 `scenario/when/note` **逐字一致**，`due=2026-12-02, stage=0, done=false`，`confirm={agree:yes,count:1,yes:1,no:0}`。`/api/reminders` 当天返回 `[]`（未到期，正确）。未知 node → `{"ok": false, "error": "没有这个知识点"}`。 |
| 6 | 召回带来源 | FAIL | `POST /api/recall`（UTF-8 body，query「家里想开一个古法缸，底沙和植物怎么弄，鱼能养多少」/「底砂太难清理，能不能全部扔掉换石板」） | HTTP 200；0 | 来源字段齐全（title/up/url/at/t），intent=养鱼、2 steps、url 带单一 `&t=`（H3-1 的 `&t=0&t=53` 已不复现）。**但多视频节点的来源标注错配**：来自 BV1sDK1zqEQs 的两步 `source.title` 显示成 BV1Fs4y1i7qN 的标题「告诉你古法养鱼的原理… · P1 底沙植物古法养鱼」，而同一条 source 的 `up=马达养了走地鱼`、`url=BV1sDK1zqEQs?p=1&t=0`。前端 `app/web/app.js:389` 直接渲染 `source.title`，用户看到 A 视频标题 + B 视频链接。详见 F1。 |
| 7 | 冲突识别 | PASS | 摄入第二支视频后 `GET /api/state`（`qa2_state.py`），并读 `resources.conflicts` | 0；HTTP 200 | 节点 `n_940261b6.conflicts` 共 **2 条**：「底砂清理负担过重时，可整体撤除底砂、清空缸底」vs「底沙能培养大量硝化细菌，是分解有害物质的基础」，`why=撤除底砂与底砂培养硝化细菌相矛盾`；第二条为「撤掉底砂后…石板铺满」vs 同一句，`why=一个撤底砂用石板，一个强调底砂培养硝化菌`。资源侧 `res_a29357bd63.conflicts=2`，事件「新增 1 · 补充 3 · 冲突 2」。口径：本库只有「养鱼」一枝，验证的是**跨视频冲突**，不是跨枝/跨领域（见五）。 |
| 8 | 认可是否仍误加掌握度 | PASS | `POST /api/commitment agree=yes` 前后读 `/api/state`；`POST /api/use`；再 `agree=yes`；再 `agree=no`（`qa2_commit.py`） | HTTP 200；0 | `mastery 0 --agree=yes--> 0`（delta **0**）；`/api/use` → `mastery 0→12`、`usedCount 0→1`、`lastUsed=2026-12-01`；`12 --agree=yes--> 12`（delta **0**，`stage`/`due` 未被清零）；`12 --agree=no--> 7`（delta **−5**，否认仍是负向证据，符合 spec）。上一轮「认可 +4」已修（`engine.py:982-995`，`tests/test_engine.py:84-100` 同步改）。附带：`docs/specs/commitment.md:23/:80` 仍是旧口径，见 F3。 |
| 9 | Markdown 导出（`tools/export_vault.py`） | PASS | `python tools\export_vault.py --dry-run`；`python tools\export_vault.py --out %TEMP%\yishi-qa2-vault` | 0；0 | dry-run：`[plan] 2 节点 / 8 条知识 / 2 个来源` + `[dry-run] 未写入任何文件`。真实导出：`[done] 写入 2 个文件 + index.md`，落盘 `index.md`(237B)、`养鱼\底沙植物古法养鱼.md`(1512B)、`养鱼\大家都你甜蜜的皮.md`(571B)；节点文件含 front-matter（id/branch/claims/exported/source）、`⏱ 00:30`、来源链接 `https://www.bilibili.com/video/BV1sDK1zqEQs?t=30`（单一 `t=`，秒数正确）。上一轮「仓库无此脚本」的结论作废：该脚本在本提交存在并可用。导出产物写在 `%TEMP%`，未污染被测目录。 |
| 10 | 重启恢复 | PASS | `job_kill pwsh-685df0d3e6454e83`（服务停）→ 同目录重启 `python app\server.py --port 8915` → `qa2_digest_after.py` 与重启前快照逐字段比对 | 重启后 `/api/health` HTTP 200，比对脚本 exit 0 | 重启前后 digest **完全相同**（`IDENTICAL: True`）：`resources=2, segments=3, knowledge=8, nodes=2, branches=2, events=11`；节点 `n_940261b6` 的 `mastery=7, usedCount=1, conflicts=2, commitment.note=QA-r2 否认` 全部保留；重启后 `/api/recall` 仍返回 2 步带来源结果。 |
| 11 | 模型失败降级（`YISHI_LLM_KEY=bad`） | PASS | ① `qa2_llm_fail.py`（进程内设垃圾 key 直调 `pipeline.llm`）；② `$env:YISHI_LLM_KEY='sk-garbage-qa2-...'; python tools\ingest_cli.py --force https://www.bilibili.com/video/BV1Fs4y1i7qN` | 0；0 | 直调：`available()=True`；`chat` → `HTTPError 401`；`analyze_full`（200+ 字章节）→ `RuntimeError: 模型调用全部失败（1 章，0 批成功）`；`judge_pairs` → `[{"relation":"","why":""}]`；`systemize`/`transfer` → `{}`；`find_conflicts` → `[]`（**全部空结果，无编造**）。整条流水线：`exit 0`、`status=done`、`analyzer=rules`（未冒充 deepseek），事件「DeepSeek 理解失败，回退规则抽取：模型调用全部失败（1 章，0 批成功）」，新增 3 条 claim 均为字幕**逐字子串**且 t 在段内（`literal=True`×3）。代价：`--force` 重灌把 `segments 3→4、knowledge 8→11、moves 8→11`，见 F2。 |
| 12 | 隐私隔离（本机路径/用户名） | PASS | `qa2_privacy.py` + `qa2_privacy2.py`：对 20 个 GET 目标（`/`、`/app.js`、`/styles.css`、`/api/state`、`/api/health`、`/api/resources`、`/api/resources/{rid}`、`/api/resources/res_nope`、`/api/node/{nid}`、`/api/node/n_nope`、`/api/events`、`/api/stats`、`/api/strata`、`/api/variants`、`/api/reminders`、`/api/calendar.ics`、`/api/eval`、`/api/jargon`、`/api/jargon?domain=养鱼`、`/api/jargon?rid=`）+ 3 个 POST（`/api/recall`、`/api/intent`、`/api/tasks`）正则扫描 `DuanJu`/`C:\Users`/`C:/Users`/`yishi-qa2`/`yishi-h3`/`黑客松`/`AppData`；headless Chrome `--dump-dom` + `--screenshot` | 0；Chrome exit 0 | 全部响应命中 **0**（`TOTAL_LEAK_HITS=0`，收测后对 `/api/state` 等 7 个接口复扫仍 0）；`/api/jargon` 不再崩溃（HTTP 200，domain 视图 10209B、rid 视图 674B），上一轮 F4 已不复现。headless DOM 12781B、标题「弈识 YISHI · 个人认知智能体」、可见文本 622 字，仅有「本地 · 无需登录」，无本机路径/用户名；截图 297734B，**未加 `--disable-gpu`**，文字为白色正常渲染（非全黑）。注：`app/pipeline/asr.py:14,17` 仍硬编码 `C:\Users\DuanJu\yishi-models`，运行期未回显，未计入泄漏。 |
| 13 | 普通 LLM 对照 | NOT_RUN | 检索仓库基线：`Select-String docs,tools,tests -Pattern '基线|对照|baseline|普通模型|通用模型'` | — | 没有可用的对照基线：`docs/audit/T00-C-frontend.md:56` 明写「留存率/普通模型对照收益：未发现」，`:115` 写「无用户队列留存、客观掌握测验或普通模型对照数据」；`docs/research/COMPOSITION-PLAN.md:109` 的「对照」是弈识自己的 `/api/intent`（recall@1 0.67/@3 0.75），**不是普通大模型**。缺同题问题集、普通模型原始回答、统一评分/盲评、样本与随机性控制；现在跑只能变成自评，故不跑。 |

## 四、失败明细

### F1（对应 #6，P1）召回来源「张冠李戴」：多视频节点里 claim 的标题取自第一个来源

- **现象**：同一知识节点合并两支视频后，来自视频 2 的 claim 在 `/api/recall` 的 `source.title` 显示视频 1 的标题，而同一条 `source` 的 `up`/`url`/`at` 指向视频 2。前端 `app/web/app.js:389` 用 `source.title` 作链接文字，用户看到「A 的标题 + B 的链接」。
- **复现命令**（UTF-8 bytes body）：
  ```
  python -c "import json;print(json.dumps({'query':'底砂太难清理，能不能全部扔掉换石板'},ensure_ascii=False))" > q.json
  # 以 UTF-8 bytes POST 到 http://127.0.0.1:8915/api/recall
  ```
  两个 step 的 `source`：
  ```
  {"title": "告诉你古法养鱼的原理，古法养鱼开缸教程（七） · P1 底沙植物古法养鱼",
   "up": "马达养了走地鱼", "url": "https://www.bilibili.com/video/BV1sDK1zqEQs?p=1&t=0",
   "at": "https://www.bilibili.com/video/BV1sDK1zqEQs?p=1&t=0", "t": 0, "label": ""}
  ```
- **根因**（读码定位）：`app/engine.py:556` 写的是 `"title": (ts or {}).get("title") or node_src.get("title")`。`ts = best_timestamp(node, query)`（`engine.py:406-424`）只从 `node.sources[].ts[]` 取候选，而本库所有 `sources[].ts` 都是 `[]` → `ts` 恒为 `None` → 标题永远回退到 `node.sources[0].title`（最早加入的视频）。与此同时 `up`/`url` 用的是 claim 级来源（`engine.py:537-542`），两者口径不一致。
- **影响**：核心卖点「每一条都能回到那一秒」的来源可追溯性被破坏；节点合并越多，错配越普遍。修复面很小。
- **建议 Issue**：`fix(recall): source.title 必须取自 claim 级来源`（P1）。修法二选一：① `title` 改用 `top_src.get("title")`；② 在摄入/合并时把 `ts[]` 真正写入（含 label），让 `best_timestamp` 能返回 title。
- **判定口径说明**：若验收方把 #6 只定义为「来源字段存在」，则本项可判 PASS、F1 降为 P1 附带缺陷；本轮按「来源必须准确」判定为 FAIL。

### F2（对应 #4/#11 的 `--force` 分支，P2）主动重灌会新增同 range 重复 segment 与语义重复 claim

- **现象**：`--force` 重跑已完成资源：`segments 3→4`（新增一条 `start=0.59, end=89.61`、正文同为 503 字的 segment，与原段完全重合）、`knowledge 8→11`、节点 `moves 8→11`，其中 3 条是新规则抽取的语义重复（「第3个，放鱼不要太多…」 vs 已有「无过滤无水流时鱼要少…」）。
- **复现**：`$env:YISHI_LLM_KEY='sk-garbage-qa2-...'; python tools\ingest_cli.py --force https://www.bilibili.com/video/BV1Fs4y1i7qN`（exit 0），对照 `qa2_snap.py` 前后快照。
- **说明**：CLI `--force` 的帮助已注明「会产生重复知识，慎用」，`docs/specs/ingest.md` 的「不新增行」约束针对默认路径（#4 已 PASS）；但同一资源出现两条同 range 的 segment 会让 `/api/resources/{rid}` 的章节列表重复，且 `resources.knowledge` 计数虚高。
- **建议 Issue**：`fix(ingest): --force 重跑先清理该资源旧 segments/knowledge 再写`（P2）。

### F3（对应 #8 的文档面，P2）规格未同步：`commitment.md` 仍写「认可 +4」

- **现象**：实现已改为「认可只记录、不推进掌握度」（`app/engine.py:982-995`），测试也已改名并断言 10→10（`tests/test_engine.py:84-100`），但 `docs/specs/commitment.md:23` 仍写「增量 `+4 / +1 / −5`」，`:80` 验收项仍是「`test_agree_adjusts_mastery_up_disagree_down`：10 → 14（认可）、10 → 5（不认可）」。
- **影响**：代码/测试/规格三方不一致，下一轮容易照着旧 spec 把 +4 改回来。
- **建议 Issue**：`docs(spec): 同步 commitment.md 的「方案」「验收」两段`（P2，纯文档）。

### F4（对应 #2 的质量面，P2）收尾寒暄章被当知识入树

- **现象**：视频 2 第 2 章（26.87–38.53s）标题为 ASR 误识别的「大家都你甜蜜的皮」，正文是「大家都你甜蜜的皮。接下来把小花盆放回来。搞定了，这样缸里干净多了。」；该章产出 2 条无知识价值的 claim，并因此新建节点 `n_0acc98fe`（树里多一根「大家都你甜蜜的皮」）。
- **复现**：`python tools\ingest_cli.py https://www.bilibili.com/video/BV1sDK1zqEQs`（exit 0）→ `GET /api/state`；导出后也落成 `%TEMP%\yishi-qa2-vault\养鱼\大家都你甜蜜的皮.md`。
- **建议 Issue**：`feat(extract): 寒暄/过短章节不入树，或按内容价值过滤 claim`（P2）。

### F5（#11 附带，代码级，P3）全部章节被预筛时 `analyze_full` 返回「空的成功」，会被标成 deepseek

- **现象**：当所有章节 `text` 长度 < `MIN_CHAPTER_CHARS=40` 时，`analyze_full` 不抛错（`llm.py:348` 的条件是 `if send and ok_batches == 0`），返回 `{"chapters":{},"sent":0,"skipped":N}`；`run.py:246` 的 `if llm_info:` 为真，随后 `run.py:276` 写 `analyzer="deepseek"`、`llm_ok=True`，**但一条 claim 都没有**——与 `docs/specs/evidence-gate.md`「模型整体失败时不允许把规则兜底标成模型结果」的口径相反（反向：把空结果标成模型结果）。
- **复现**：`python qa2_llm_fail.py`（垃圾 key + 8 字短章）→ `analyze_full -> OK {"sent": 0, "skipped": 1}`；同脚本换成 200+ 字章节 → `RuntimeError: 模型调用全部失败（1 章，0 批成功）`。**未做端到端复现**（本轮两支素材的章节都 > 40 字），属代码路径推断，故只列 P3。
- **建议 Issue**：`fix(run): send==0 时同样走 rules 降级`（P3）。

### F6（补充，非 13 项之一，P2）测试非自包含，空库必红

- **现象**：`cd D:\yishi-qa2; python -m pytest tests -q` → **exit 1**，`1 failed, 132 passed`；失败项 `tests/test_jargon.py:130` `assert any(x["known"] and x["videos"] for x in items)`（摄影域必须有「已知且有视频」的黑话命中）。该断言依赖本机 `data/yishi.db` 里已有摄影素材，本轮空库 + 养鱼素材必然红。
- **影响**：CI/换机首跑必红，而 `docs/specs/evidence-gate.md` 把「pytest 全绿」当验收项。
- **建议 Issue**：`test(jargon): glossary 断言改用 fixture/临时库`（P2）。

### 附带观察（不建议单开 Issue）

- **改判为「不认可」后 `commitment.due` 仍保留**：`engine.py:968-975` 的 `keep` 分支把旧的 `stage/due` 留下来，所以 `agree=no` 之后 `commitment.due=2026-12-02, done=false` 还在。但 `due_reminders`（`engine.py:1065`）与 `calendar_ics`（`engine.py:1114`）都跳过 `agree=="no"`，实测 `/api/reminders=[]`、`/api/calendar.ics` 为空日历——**不会真的提醒**，只是状态字段冗余；个人判断是刻意保留（改回 yes 时不清零进度），不算缺陷。
- **`resources.analyzer` 单一取值**：视频 2 的第 2 章被预筛跳过、其 claim 来自规则抽取，但资源整体标 `deepseek`。这是「资源级 analyzer + 章节级降级」的既有设计，未发现冒充证据，仅记录口径。

## 五、本轮未验证 / 范围限制（不算 BLOCKED，但结论别外推）

1. **跨枝/跨领域冲突**：本库只有「养鱼」一枝，只验证了跨视频冲突（#7 口径已注明）。
2. **长视频**：两支素材 90s / 38.5s，`max_seconds` 截断、多 P（`--page`）、长视频 motion 覆盖等路径**未触发**。
3. **模型失败的其它形态**：只测了 401（坏 key）；429/500 的重试（`llm.py:54-62`）与超时未测。
4. **升级/迁移**：本轮从空库起测，老库（上一轮的 185 条 claim 库）迁移未测。
5. **前端交互**：只做了首页 headless DOM + 截图；召回、表态、导出、资源页的点击链路未走 UI（API 级已覆盖）。

## 六、附录：命令与产物

- 巡检脚本（均在 `%TEMP%`，不写入被测目录）：`qa2_db_probe2.py`、`qa2_evidence.py`、`qa2_snap.py`、`qa2_state.py`、`qa2_digest.py`/`qa2_digest_after.py`、`qa2_recall.py`、`qa2_commit.py`、`qa2_llm_fail.py`、`qa2_privacy.py`/`qa2_privacy2.py`、`qa2_seedcheck.py`、`qa2_after_fail.py`、`qa2_seedcheck.py`。
- 导出产物：`%TEMP%\yishi-qa2-vault\`（`index.md` + `养鱼\*.md`）。
- 截图：`%TEMP%\qa2_home.png`（1440×1600，297734B，无 `--disable-gpu`）。
- 测试后状态（供下一轮对照）：`resources=2, segments=4, knowledge=11, nodes=2, branches=2`；`n_940261b6` mastery=7 / usedCount=1 / conflicts=2 / agree=no；`n_0acc98fe` mastery=0。
- 收测时 `git -C D:\yishi-qa2 status --porcelain` 为空（exit 0），HEAD 仍是 `c072060`。

建议：不可验收，理由一句话——#6 召回来源在多视频节点上把 A 视频标题配到 B 视频链接上（P1，用户可见、破坏「来源可追溯」核心承诺），需按 F1 修复后重测 #6。

---

## 修复后复测（lead，2026-12-01 22:55，提交 cfa31f2）

| QA 项 | 处理 | 复测证据 |
|---|---|---|
| #6 来源标题张冠李戴（P1） | 已修：`run.py` 写入 `title`；`engine._source_label` 优先 claim 来源，同 url 才用节点标题，否则退成 `BV号 · P1` | 旧数据实测：`title= BV1sDK1zqEQs · P1`，`url= ...BV1sDK1zqEQs?p=1&t=0`，一致；新用例 `test_legacy_source_without_title_falls_back_to_bv_not_wrong_video` 覆盖 |
| F6 测试不自包含（P2） | 已修：`test_jargon` 模块级 `skipif`（无资源时 11 条跳过并注明原因） | 空库：`123 passed, 11 skipped, exit 0`；有数据：`135 passed, exit 0` |
| F3 文档与实现矛盾（P2） | 已修：`docs/specs/commitment.md` 改为「认可不改掌握度 / 10→10」 | 与 ADR-001、`test_agree_records_confirmation_without_touching_mastery` 一致 |
| F2 `--force` 重灌产生重复 segment（P2） | **未修**，仍存在 | 需在 store 层做幂等或删除旧 segment，属独立改动 |
| F4 ASR 噪声标题（P2） | **未修**（#16） | — |
| F5 全短章节时空成功标 deepseek（P3） | **未修**，代码级观察，未端到端复现 | — |
| #13 普通 LLM 对照（NOT_RUN） | 仍缺基线 | — |

复测命令：

```
$ python -m pytest tests -q          # 有数据
135 passed in 3.14s                  # exit 0

$ cd D:\yishi-qa2 && python -m pytest tests -q   # 空库
123 passed, 11 skipped in 2.29s      # exit 0
```