# T00-A 数据真实性审计

审计基线：HEAD `358326bc9dcc7c4934049b7618ea15685d6c1b0f`；读取当前工作树及本机 `data/yishi.db`。只写本报告，未启动服务、未调用摄入、未安装依赖、未提交。数据库通过 SQLite URI `mode=ro` 打开；未调用会建表/迁移的 `store.connect()`。本机库不等同于已核实的线上部署。

## 结论（3-5 条）

1. **时间戳不全部是实测定位。** VAD 空结果会按字数分摊整段音频时间，未传递估算标记；LLM 陈述使用字面相似度定位，无匹配时直接给章节起点。阅读页仍承诺时间来自语音分段（`app/pipeline/asr.py:113-127`、`app/pipeline/run.py:21-36,186-192`、`app/web/app.js:769`）。未发现当前主流水线采用 LLM 返回时间。
2. **无证据模型陈述可进入正式知识库，属本次唯一 P0。** `clean_claims` 只拒绝“非空且不匹配”的引文，空引文及与断言无关的真实词均通过；随后丢弃 quote、生成时间和来源质量分（`app/pipeline/llm.py:264-291`、`app/pipeline/run.py:242-258,294-297,486-498`）。离线复现已通过；不据此断言现存全部模型陈述虚构。
3. **降级会被标为模型成功。** 全批 LLM 调用失败仍返回真值字典，流水线写 `analyzer=deepseek`，实际用规则抽取；用户看到“DeepSeek 理解”（`app/pipeline/llm.py:301-346`、`app/pipeline/run.py:233-269,294`、`app/web/app.js:773`）。规则本身保留字幕句子，可返回零条，未发现其凭空补知识（`app/pipeline/extract.py:71-91`）。
4. **真实像素链路存在，但完整性和覆盖标注不足。** 当前 `vision.probe` 已无 4000 帧运动截断，逐帧解析后按秒聚合；切点仍截前 120 个，ffmpeg 失败/部分输出未校验。试看仅事件警告，超长本地文件记录的时长上限未实际约束转写（`app/pipeline/vision.py:50-56,110-124`、`app/pipeline/run.py:147-188`、`app/pipeline/media.py:78-85`）。
5. **当前树包含初始化数据及来源缺失的带分陈述。** 只读抽样：28 资源、78 章节、185 knowledge；树 103 节点、338 moves，41 个 seed 节点 ID 全部出现，232 moves 无逐条 sources，其中 25 条 q 非零。节点级来源缺失与逐条来源缺失不可混同。初始化无隔离，缺省质量也可非零（`app/engine.py:137-147,170-235`、`app/pipeline/run.py:431-453`）。seed 外链与原片是否一致未验证。

## 发现清单（表格：编号 | 文件:行 | 问题 | 类型(假数据/假统计/静默失败/来源缺失) | 严重度 P0/P1/P2 | 证据）

严重度口径：P0 为直接绕过核心证据闸门并可发布虚构知识；P1 为定位/来源/成功状态失真；P2 为统计口径或辅助完整性问题。风险路径不等于已确认库内内容造假。

| 编号 | 文件:行 | 问题 | 类型 | 严重度 | 证据 |
|---|---|---|---|---|---|
| A01 | app/pipeline/llm.py:275-288；app/pipeline/run.py:242-258,294-297 | 无证据 claim 通过，quote 未落库 | 来源缺失 | P0 | `quote and quote not in text` 允许空值；输入 camera exposure，断言 moon is cheese，空 quote 或 camera 均保留。标题/摘要也直接接纳模型文本，未做证据验证。 |
| A02 | app/pipeline/asr.py:75-77,113-127；app/pipeline/run.py:186-192；app/web/app.js:769 | 字数估算时间冒充普通 ASR 定位 | 假数据 | P1 | `d=dur*len(p)/total` 从 0 累加；只有 source/cues，没有 approximate 标志。函数注释声称 UI 标注，阅读页并未实现。 |
| A03 | app/pipeline/run.py:21-36,252 | 模型改写句无匹配也获确定秒数 | 来源缺失 | P1 | 只比 bigram，无最低置信门槛，不用 quote；无匹配复现返回章节 start=12，虽 cue 在 20。 |
| A04 | app/pipeline/llm.py:309-346；app/pipeline/run.py:233-269,294；app/web/app.js:773 | 批次失败/全部预过滤也标 DeepSeek 成功 | 静默失败 | P1 | 批次异常 continue；返回非空 out。失败复现 chapters={}、sent=1、claims=0，但 bool(out)=True。规则及模型混合无逐 claim 标记。 |
| A05 | app/pipeline/run.py:147-188；app/pipeline/chapters.py:31-67；app/pipeline/media.py:78-85 | 处理范围不一致、超范围字幕未过滤 | 假数据 | P1 | 本地 duration=min(full,cap)，但原文件未裁剪，to_wav 无 -t；平台全量 CC 也不按下载范围裁剪，build 的 duration 参数未使用。可能产生视频范围外知识；本次库内未检出 k.t>duration 或 s.end>duration+1。 |
| A06 | app/pipeline/run.py:170-178；app/server.py:200-201；app/web/app.js:763-774 | 试看/截短缺少持久化覆盖状态及显著展示 | 来源缺失 | P1 | 仅当 dur<reported*0.75 且远离 cap 才写 warn；标准 cap 截短不警告。API 仅带全局最近20事件。库内 res_32582115ed 为 50/174 秒、done；res_5dd8123010 为 420/1028 秒、done。并非 duration 冒记174，而是缺完整性标记。 |
| A07 | app/pipeline/vision.py:50-56,119-121；app/pipeline/media.py:64-85,141-145 | ffmpeg 非零退出/残留文件可能被当成功；切点截断 | 静默失败 | P1 | probe 忽略返回码，允许空/部分 analysis；grab 重试后只验存在，to_wav/frame_at 同样未完整验证。strong 已按时间排序再 [:120]，后期切点可丢；freeze[:40]。motion 无4000上限。 |
| A08 | app/pipeline/vision.py:128-166,176-191；app/pipeline/run.py:51-61 | 无运动证据也能输出带分“内容变化”帧计划 | 假统计 | P2 | 固定4%/50%/92%锚点加0.25，零运动仍称“内容变化”；回退 start+2。最终图像仍从视频抽取，并非合成假图。saving 是按每2秒一张的假设基线与计划帧数比较，非实际成功帧/模型成本节省。 |
| A09 | app/pipeline/asr.py:89-95；app/pipeline/run.py:64-115,288-292；app/store.py:165-174 | 识别失败可被解释为“无讲解演示”，kind 丢失 | 静默失败 | P1 | 单段 ASR 异常置空；字幕间隙+平均运动阈值即可 kind=demo，无语音存在复核。模板称“没有讲解…多半是操作”；DB segments 无 kind，API 无此结构标记。未确认库内哪段误判。 |
| A10 | app/pipeline/run.py:431-453,486-510,579-586；app/pipeline/stratify.py:109-131；app/store.py:92 | quality/support/confidence 不是证据可靠度 | 假统计 | P2 | quality=0.42传播+0.38密度+0.20新鲜度；缺日期 fresh=0.6，空元数据零claim仍0.12。support 初始1，追加来源数组长度，无URL去重；q取最大。分类 confidence 固定0.1/0.55/0.7/0.8/0.9，DB默认0.5，未校准概率。 |
| A11 | app/pipeline/run.py:583,495-497；app/server.py:406-407；app/store.py:199-208 | 本地上传的树来源 URL 无法回溯原片 | 来源缺失 | P1 | 上传 url=''，graft 拼成 `?p=1&t=...`；claim source 无 rid/sid。B站 source URL 的 t 是章起点，另存 claim t，两者也不一致。knowledge 表仍可通过 resource_id/segment_id 回溯本地。 |
| A12 | app/engine.py:137-147,170-235；data/seed_visual.json:34-52；app/server.py:168-173 | 空树回填 seed，预置掌握/使用/时间戳未隔离 | 假数据 | P1 | 空 nodes 不被视作合法状态，回退 state.json/seed。示例 mastery=80、usedCount=6、ts=72/241 均是文件常量，不是此用户事件或当前摄入计算。41个seed ID已在库；原片对应性未验证，不能宣称所有种子知识为假。 |
| A13 | app/store.py:38-43,199-208；app/pipeline/run.py:486-498；app/engine.py:218-235 | 既有树陈述缺逐条来源仍有质量分 | 来源缺失 | P1 | 只读库计数25条；例“上头半夜打来电话基本是大事…” t_sec=0、q=0.55，无sources。现代码新建_claim会带sources，旧数据具体生成版本未验证，不能归因于当前函数。 |
| A14 | app/server.py:364-366；app/pipeline/bili.py:156-166,177-186 | 异常输入静默替换/缺少有效性检查 | 静默失败 | P2 | 不存在的page退第一P；seconds浮点无正数/有限值检查；字幕缺时间默认0，无排序/范围校验；播放只取durl[0]，其余放backup而主流程不消费，多段流可能漏片。实际多段流未验证。 |
| A15 | app/pipeline/chapters.py:132-143；app/pipeline/run.py:95-107；app/pipeline/llm.py:259,314,332 | 边界/cues变动后text/summary未同步，模型输入被静默截短 | 来源缺失 | P2 | snap 合并只改end/cues，demo裁剪只改时间/cues；模型仍读旧text且仅前1400字，quote校验却用全章text。可将章外句归于裁后章节，或把未送出的部分当已理解。 |

## 真实数据路径追踪（前端→API→DB→模型→原始证据，逐段写明字段与来源）

- **前端→API**：`app/web/app.js:452-463,667-676,722-725` 提交链接/文件；`app/server.py:349-381` 调 bili.view，按 P 元数据创建 queued resource，线程 process；上传 `:389-440` 检查扩展名、大小和字节收齐。POST 的 ok=true 表示入队，不代表处理成功。
- **API→DB**：`app/store.py:123-143` 保存 meta、原URL和初始时长；`app/pipeline/run.py:147-172` 用本地 probe/cap 覆盖 resource.duration。GET `app/server.py:184-201` 直接回 resource/segments/knowledge、vision.json 和全局事件；不存在资源404。无专门“证据验证成功”字段。
- **DB→模型**：流水线从资源 meta 与字幕章节生成 payload；`app/pipeline/llm.py:303-321` 每批6章，短于40字跳过，每章最多1400字，纯文本模型不接收像素。返回的 title/summary/statement 是模型输出，不是原字幕；claim 引文闸门见A01，引用落库丢失。
- **模型→原始证据**：`app/pipeline/bili.py:156-166` 读取 CC from/to/content；AI字幕属性在 `:150-151` 取得，但 `run.py:161` 只保存语言，没有保留 ai 属性。无CC时 `media.py:78-85` 取真实音频，`asr.py:61-69,83-98` 用VAD毫秒/1000与分段识别文本，merge保留首尾时间；VAD空值才字数分配，VAD抛异常不走该回退。原始 transcript.json 保存 source/cues（`run.py:190-192`）。
- **章节与图像证据**：`chapters.py:38-65` 依字幕停顿/跨度/话题差切分；`:110-143` 用像素切点对齐。`vision.py:42-94` 的 scdet、帧差YAVG来源于ffmpeg解码；motion按秒平均，非均匀生成运动数据。固定锚点只决定取样位置，图片通过 `media.frame_at` 实际抽取；storyboard 镜头超过预算仅取最长若干（`vision.py:265-279`），不代表全片镜头。demo依据字幕空档与运动，不是视觉语义识别；demo不抽claim（`run.py:291-292`）。
- **claim→DB/树**：`run.py:294-297` 优先非空模型knowledge，否则原字幕规则句；`store.py:199-208` 保存 statement/t/resource_id/segment_id，未存quote、提取方法及匹配置信。`run.py:486-510,579-586` 在kv.state树内生成sources、support、q；sources只标视频和秒数，不能证明断言被字幕蕴含。资源quality用全资源claim数，来源quality用单章claim数却除全片元数据时长，两个分口径不同。`stratify.py:215-225` 再用词表标层级；why未由set_strata持久化。
- **失败与空数据**：无CC并ASR无结果会抛错，`run.py:120-127,187-188` 写status=error/error字符串；GET详情仍正常返回该资源及已写数据，不事务回滚。链接解析失败返回默认HTTP200、ok=false；route_post未捕获异常由 `server.py:297-300` 返回500。模型批失败会降级并最终done；关系模型失败分别返回空判定/空冲突（`llm.py:161-166,196-201`），不是证明“没有冲突”。规则extract、chapters.build允许[]；无新claim在 `run.py:644-646` 跳过新节点，因此`:657`的summary占位分支在该路径不可达。不能把它误报为已执行的填充逻辑。树初始化则确实不保留空nodes（A12）。

## 应隔离或标注的 fixture / 降级路径

- `data/seed_visual.json`、`data/seed_life.json` 与 legacy `data/state.json`：初始化导入应与摄入知识分开，来源时间、预置掌握度/使用次数标“预置，未验证”。未核实外链，不能按链接外观认定伪造。
- `app/engine.py:680-688,731-768` 的 PLAYBOOK/“拆成3条要点”是旧 ingest 草稿回退，带 draft 标记；当前 server POST 路由使用 pipeline（`app/server.py:315-317`），未发现其作为本次摄入失败回退被调用。列为遗留隔离对象，不列当前主流程虚构产物。
- ASR估时、ASR部分失败、LLM全部/部分失败、短章跳过、规则填回模型空knowledge、视觉失败/固定锚点、demo推断，应分别保留方法及覆盖范围；空knowledge的模型判断目前会被规则重抽覆盖（`run.py:294`），但规则仍可能返回[]。
- 本地库“测试上传.mp4”（res_745af514d2）为done、quality=0.5；名称只提示测试用途，不足以判假，生产隔离状态未验证。不得把本次只在内存中的离线反例写入库。

## 未验证项（明确写"未验证"，不要猜）

- 未验证线上部署版本、所有视频真实台词、seed链接标题/UP/时间点对应性、185条knowledge逐条语义正确性；未调用网络或模型，未读取密钥。
- 未验证真实无VAD音频、坏文件、超过1800秒本地上传、分段durl在端到端运行时的具体结果；相关发现为已读代码路径，不是实片复现。
- 未重新运行 vision.probe（它会在临时目录写analysis，超出唯一写文件限制）。现存vision.json抽样：300.13秒/9003帧、366.27秒/10986帧、303.62秒/7589帧；证明保存的计数可超过4000，不证明每个运动点/原始像素均完整。当前源码运动聚合没有帧数上限，600秒超时及返回码问题另列。
- 未验证25条缺逐条来源带分陈述的历史生成脚本；未将q与经验证正确率等同。数据库evidence的5条记录属于掌握状态证据写入路径（`store.py:293-297`），不是5条原视频引文。
- 未运行pytest/gate：此次为限定只读审计，测试可能创建缓存/写库，且无实现修改。没有把静态审计表述为全套测试通过。

## 复现命令（实际跑过的命令 + 退出码）

环境为PowerShell；Python路径 `C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe`，全部使用 `-B -`、内存AST加载，未import app/store/server。为避免PowerShell管道中文编码损失，最终有效复现设置 `$OutputEncoding=[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new()` 与 `$env:PYTHONIOENCODING='utf-8'`。

1. `git rev-parse HEAD`、`git status --short`：各失败，dubious ownership（该组合shell末尾Get-Content使整体退出码0，未记录两个git的独立数字码）。随后 `git -c safe.directory=D:/黑客松/黑客松dsh rev-parse HEAD`：退出0，得到基线；只作单次配置，未改git配置文件。
2. 文件上下文读取：`Get-Content -Encoding utf8 app/pipeline/run.py`；对 `bili.py/chapters.py/extract.py/media.py/llm.py/vision.py/stratify.py`、`app/store.py` 逐行编号读取，退出0。原始asr首次未指定编码乱码，后以UTF8编号重读73-127。server/engine/web用以下实际循环读取指定范围（退出0）：

```powershell
$ranges = @(@('app/server.py',150,215),@('app/server.py',270,445),@('app/engine.py',130,245),@('app/engine.py',670,780),@('app/web/app.js',745,825))
foreach($r in $ranges){Write-Output "FILE $($r[0])"; $a=Get-Content -Encoding utf8 $r[0]; for($i=[int]$r[1];$i -le [int]$r[2];$i++){ '{0}: {1}' -f $i,$a[$i-1] }}
```

3. 只读schema/数据抽样：`@'…Python…'@ | & '<上述python路径>' -B -`，退出0；关键实际SQL/连接如下（未执行写SQL）：

```python
p=pathlib.Path('data/yishi.db').resolve()
c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
# select name,sql from sqlite_master where type='table'
# select count(*) from resources / segments / knowledge / evidence （逐表执行）
# select id,title,duration,status,analyzer,transcript_source,quality,meta from resources
# select k.id,k.resource_id,k.t,r.duration from knowledge k join resources r on r.id=k.resource_id where k.t>r.duration
# select s.id,s.resource_id,s.start,s.end,r.duration from segments s join resources r on r.id=s.resource_id where s.end>r.duration+1
# select v from kv where k='state'
# select id,type,text from events where type in ('warn','error') order by id desc limit 12
```

4. 最终有效离线漏洞复现，完整Python输入如下，使用上述PowerShell here-string管道执行，退出0：

```python
import ast,pathlib,json,sqlite3
ns={}
for f,names in [('llm.py',{'clean_claims','analyze_full','_prefilter'}),('run.py',{'_locate','quality_of'}),('extract.py',{'extract'}),('chapters.py',{'build'})]:
 p=pathlib.Path('app/pipeline')/f;t=ast.parse(p.read_text(encoding='utf-8')); nodes=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name in names];exec(compile(ast.Module(body=nodes,type_ignores=[]),str(p),'exec'),ns)
print('empty_quote',ns['clean_claims']('camera exposure',[{'statement':'moon is cheese','quote':''}]))
print('unrelated_quote',ns['clean_claims']('camera exposure',[{'statement':'moon is cheese','quote':'camera'}]))
print('unmatched_time',ns['_locate']({'start':12,'cues':[{'start':20,'text':'camera'}]},'zzzz'))
ns.update(MIN_CHAPTER_CHARS=40,json=json,FULL_SYS='',FULL_SCHEMA_HINT='',_json=json.loads)
def fail(*a,**k):raise RuntimeError('offline failure')
ns['chat']=fail;r=ns['analyze_full']({},[{'idx':0,'start':0,'end':60,'text':'camera '*20}]);print('failure_result',bool(r),r)
print('empty_quality',ns['quality_of']({},0));print('empty_extract',ns['extract']({'cues':[]}));print('empty_chapters',ns['build']([],0))
c=sqlite3.connect(pathlib.Path('data/yishi.db').resolve().as_uri()+'?mode=ro',uri=True)
s=json.loads(c.execute("select v from kv where k='state'").fetchone()[0]); seeds=[]
for p in pathlib.Path('data').glob('seed_*.json'):seeds+=json.loads(p.read_text(encoding='utf-8')).get('nodes',[])
ids={n['id'] for n in seeds};print('seed_ids_in_state',sum(n['id'] in ids for n in s['nodes']));print('unbacked_q_sample',next((m for n in s['nodes'] for m in n.get('moves',[]) if m.get('q') and not m.get('sources')),None))
for p in pathlib.Path('data/resources').glob('*/vision.json'):
 d=json.loads(p.read_text(encoding='utf-8'))
 if d.get('duration',0)>300:print('vision_sample',p.parent.name,{k:d.get(k) for k in ['duration','frames_measured','picked_frames']})
c.close()
```

结果：两种无关断言均保留；无匹配时间12；失败返回真值字典；空质量0.12；空extract/build均[]；41个seed ID在当前树。

5. 辅助定位 `rg -n '4000|motion|probe' tests/test*vision* tests/test*demo*`：退出2（Windows通配路径错误），该批工具整体退出1；未据此得出任何测试结论。同批首次中文AST反例受管道编码影响显示问号，已以上方ASCII复现替代。`rg -n ... data/seed_visual.json data/seed_life.json` 后续得到行号，读取结果已与seed JSON上下文核对。
6. `git -c safe.directory=D:/黑客松/黑客松dsh status --short`：退出0，写报告前仅见既有未跟踪 `data/yishi.db.bak-20261201-2045`、`docs/superagent/`；git同时提示用户ignore和pytest缓存目录无访问权限，未更改权限。

P0 共 1 项；最严重的是空引文或无关引文可让虚构模型断言通过证据闸门，并获得正式时间戳、来源和质量分（A01）。
