# T00-B 认知与统计真实性审计

审计时间：2026-12-01。根目录：D:\黑客松\黑客松dsh。HEAD=358326b 为委托方提供，未执行 git 核验。仅静态阅读、SQLite mode=ro 查询与禁用持久化的内存复现；未启动服务、未运行迁移/测试套件、未安装依赖。为追踪展示、quality_of 和归并，补读 app/web、app/constants.py、app/pipeline/run.py、app/pipeline/llm.py、tools/backfill_transfer.py。本文 P0 表示直接污染个人认知事实的核心可信性阻断，P1 为重要统计/状态/来源错误，P2 为语义或解释不足；不是安全漏洞等级。

## 结论（3-5 条）

1. **P0：初始化会把预置知识和使用经历当成“你”的树。** 两份 seed 共 41 节点，携带掌握度、调用次数与日期；实际 SQLite 的 103 节点包含全部 41 个种子节点。无示例隔离标记，前端直接显示“掌握”和“收藏”（app/engine.py:170、app/web/app.js:74、app/web/app.js:197）。
2. **P0：个人状态未真正分离。** 认可每次 +4 掌握度，17 次认可可从 0 到 68、无一次实践即停复习；阅读器的 knowledge.mastery 与树的 mastery 又彼此不更新（app/engine.py:932、app/store.py:293、app/intent.py:35）。历史“重复表态清零”仅部分修复。
3. 六维初始分数和 opened 是硬编码，空树仍显示六维分数且 opened=4；空答案也能产生“你的强项/薄弱项”结论（app/engine.py:150、app/engine.py:259、app/engine.py:1171）。前端标“未评测”，但仍绘制数值雷达。
4. 真实计数与缓存已分裂：SQLite habits 为 collects=72/used=36/sunk=3；按当前节点重算为 152/27/1。SQLite 原始行数可核实：28 资源、78 章节、185 claim、5 条 evidence；这些记录数量不能证明用户掌握或内容正确。
5. 不是每条归纳/迁移都可追溯：338 个 moves 中 232 个无逐条 sources，34 条 links 均无直接来源字段，14 个节点的 transfers 是字符串。存在节点级来源与部分 claim 级来源，不能据此宣称“每条有来源与推导依据”（app/pipeline/run.py:502、tools/backfill_transfer.py:41）。

## 发现清单（编号 | 文件:行 | 问题 | 类型(虚构认知/假统计/字段合并/来源缺失) | 严重度 P0/P1/P2 | 证据）

| 编号 | 文件:行 | 问题 | 类型 | 严重度 | 证据 |
|---|---|---|---|---|---|
| B01 | data/seed_life.json:47；data/seed_visual.json:47；app/engine.py:178；app/web/app.js:197 | 预置经历直接冒充个人历史 | 虚构认知 | P0 | life 首节点预设 mastery=55、usedCount=5、lastUsed=2026-11-20；visual 首节点为 80/6/2026-11-26。build_initial 原样继承 ≥50 节点的经历，返回 profile.name=“你”；种子和真实节点走同一渲染，无“示例”标签。 |
| B02 | app/engine.py:218；app/engine.py:234 | 空记忆不能稳定保持为空 | 虚构认知 | P1 | SQLite state 必须 nodes 非空才接受，否则读旧 state.json；JSON 也空才 build_initial 并保存。首次部署若携带当前 state.json，会直接加载其 41 节点，不一定调用 build_initial；真正无状态时才从 seed 构建。没有自由生成自传，但会自动恢复/注入带个人使用经历的内容。 |
| B03 | app/engine.py:156；app/server.py:170；app/web/app.js:495；app/web/app.js:501 | 六维未评测即有分 | 虚构认知 | P1 | 0.62/0.48/0.55/0.37/0.41/0.52 无测量输入；雷达显示 62/48/55/37/41/52。“未评测”提示存在，但未把分数隐藏或标为示例。state.json:6 的 evalRounds=0 与这些分数并存。 |
| B04 | app/engine.py:253；app/engine.py:208；app/engine.py:213；data/state.json:41 | 伪造打开数，且缓存先算后改 | 假统计 | P1 | opened=int(sources×0.31)+4，与打开行为无关。build_initial 先 recount 再清除低掌握节点 usedCount，内存复现 habits.used=36 而节点实际非零计数仅27；空树 opened=4。未找到主页面直接使用 habits.opened，已确认经 /api/state 暴露。 |
| B05 | app/engine.py:932；app/engine.py:1006；app/engine.py:839 | 认可、记得、实践共用掌握度 | 字段合并 | P0 | 认可 +4/部分 +1/否认 -5；used +12、其他非forgot +6 且都增加 usedCount；复习记得 +4。内存实测 17 次认可=68，usedCount=0，due 列表为空。没有实践证据门槛。 |
| B06 | app/engine.py:919；app/engine.py:927 | 重复表态保护不完整 | 字段合并 | P1 | 同 kind、未结束、旧 agree 非 no、有 due 且 mastery<68 时保留 stage/due，故不能声称旧 bug 全部仍在。实测 stage=2 保留，但整对象覆盖丢 lastReview/stopReason；yes→no 仍保留 due，随后 no→yes 重置 stage=0；改 kind/完成后重表态亦重置。每次仍累加分。当前真实旧 commitment 有缺 kind 的记录，同默认 practical 再表态也不满足 keep。 |
| B07 | app/store.py:42；app/store.py:293；app/server.py:320；app/intent.py:35 | claim 与树两套掌握状态，验证被挤入同一枚举 | 字段合并 | P1 | set_mastery 只改 knowledge.mastery 并加 evidence，不改树；intent 只读 node.mastery。真实 practicing 对应树8分，另一 practicing/understood 共用树19分。demonstrated 与 understood/practicing 是互斥值；evidence 只存 kind/note/时间，不存前后状态或实践产物。 |
| B08 | app/engine.py:1174；app/engine.py:1179；app/engine.py:1206；app/server.py:313 | 空自评/客户端 delta 可改所有节点并给个人结论 | 虚构认知 | P1 | 未校验答案完整性和题目对应 delta；answers=[] 也增轮次、按固定混合权重改分（最低3），返回强弱断言。内存样本从 mastery=0 到7，无答案仍称视觉62%为强项。 |
| B09 | app/constants.py:10；app/constants.py:17；app/engine.py:943；app/engine.py:994；app/pipeline/run.py:747 | 深层口径不一、缓存不刷新 | 假统计 | P1 | layer/deep与停复习用68，habits.sunk用75，检索“复习”用80。commitment/review/eval/graft 保存前不 recount。实际 habits 72/36/3，节点口径152/27/1；≥68为3。分支 mastery 也不随单节点使用更新（engine.py:189、1197）。 |
| B10 | app/engine.py:978；app/web/app.js:224 | 走完复习档位/不认可也被显示“已内化” | 虚构认知 | P1 | 后端明确区分 stopReason=schedule-finished/internalized；前端仅看 done 即显示“已内化”。首次不认可且无排期也 done=True。 |
| B11 | app/engine.py:1084；app/engine.py:1099；app/engine.py:1105；app/store.py:344；app/web/app.js:651 | 来源数、去重比例、时长被过度解释 | 假统计 | P1 | compression=1-节点数/来源条目数，不是实际重复断言率；同一视频多章/重复来源会多计，sources<节点数可为负。health 分钟加总来源时长再截断，store 分钟为章节 end-start 总和四舍五入（实际3472.58秒→58），两者口径不同；“分钟被读懂”没有理解验证。 |
| B12 | app/pipeline/run.py:431；app/pipeline/run.py:437；app/pipeline/run.py:452；app/web/app.js:633 | quality 是启发式而非真伪/理解质量 | 假统计 | P2 | 播放量对数×.42、claim密度×.38、新鲜度×.20，未知发布时间默认.6，未知时长默认60秒；quality_of({},0)=.12（公式可推导）。round(...,2) 隐去小差别，界面仅写“质量”；代码注释明确“不判对错”，不应当作准确率。 |
| B13 | app/engine.py:791；app/pipeline/run.py:502；app/pipeline/run.py:604；app/pipeline/run.py:657 | 归并缺逐条推导与可回放版本 | 来源缺失 | P1 | engine.commit 只并来源/关键词/触发词，事件是标题文字；pipeline same 仅附来源，未保存此合并的判定理由、模型/规则版本与原始 statement 对应关系；_attach 不去重。summary fallback 没有 move.sources；实库232/338 moves无逐条来源，但节点均有来源，不能等同全部无出处。 |
| B14 | app/engine.py:222；app/engine.py:239；app/store.py:118 | SQLite 与 JSON 回退产生两份不同事实 | 字段合并 | P1 | SQLite103节点/2轮自评；JSON41节点/0轮，无commitment。SQLite写成功即return，不同步JSON；异常静默回退可读陈旧副本，空SQLite树也被旧JSON替代。version=3是格式号，不是历史版本。 |
| B15 | app/engine.py:818；app/pipeline/run.py:740；app/pipeline/llm.py:120；tools/backfill_transfer.py:45；app/web/app.js:205 | 跨域迁移候选并非每条带证据 | 来源缺失 | P1 | links 只有a/b/w/why，可间接追到节点来源，但缺支持迁移的具体断言；transfers 是模型给的3个场景字符串，未保存目标领域来源/验证结果。实际34条links全部无sources、14节点有transfers。 |
| B16 | app/intent.py:47；app/intent.py:58；app/store.py:244 | 意图证据有定位，但分P链接可能错页 | 来源缺失 | P1 | evidence 提供rid/t/clip/frame/bili，真实185条claim均能join资源/章节；bili只拼 ?t=，未使用已查询的page。实际资源存在同BV的P3/P5，跳外站可能落P1。6条knowledge.node_id无法对应当前树（包括空引用），_mastery 将其作0而非未知。 |
| B17 | app/jargon.py:198；app/jargon.py:202；app/jargon.py:225 | known只是收藏文本命中 | 假统计 | P2 | 由文本包含词表词语决定known/known_terms，不是用户理解。统计可重算且有videos来源，无虚构行为写入；若消费者将known解读为“已掌握”则不成立。未确认当前前端将其称为掌握。 |

补充口径：复习档位 practical=[1,3,7,15,30]、curiosity=[7,30,90] 是固定策略（app/engine.py:891），stage 由用户 remembered 反馈推进/回零；due 列表真实按 agree/done/mastery/日期过滤（998），不是行为测量。review 不检查是否到期或已完成即可再次加分（948）；curiosity 忘记后仍排7天，但提示“明天”（966）。layer 是分数阈值投影，不是独立验证；knowledge.level 则是内容的 foundation/scenario/noise 分类，不能混作用户熟练度（app/store.py:231）。

种子 sources 含 URL、UP、标题、时间点（如 data/seed_life.json:51），证明“写了出处”，不能证明视频存在、标题匹配或结论在该秒出现；本审计未联网验证，**不判这些URL全为假**。但用户调用次数/日期确为固定输入，不因来源真实就成为用户经历。

## 数据事实源盘点（SQLite 表 / state.json / seed_*.json / Markdown，哪个是权威，哪些冲突）

| 载体 | 权威与内容 | 已确认冲突/限制 |
|---|---|---|
| SQLite kv.k=state | engine 正常读取的树/profile/links/commitment 事实源；整体JSON覆盖 | 和同库 knowledge.mastery 独立；内嵌habits陈旧；内嵌events仅6条，不等于events表188条 |
| SQLite resources / segments / knowledge | 视频来源、章节原文、claim及阅读器状态 | claim关联资源/章节均完整；6条node关联缺失；树moves有裁剪/合并，不能等价计数 |
| SQLite evidence / events / claim_variants / relations | 行为注记、流水、claim变体和关系 | evidence5条只证明标记操作；variants11条保留a/b/score/why；relations为空 |
| data/state.json | engine失败/空树时启用的旧副本（218） | 41节点、27links、0events、0轮；SQLite为103/34/6/2；不是同步投影 |
| data/seed_life.json / seed_visual.json | 初始化模板：20+21节点，4+4枝，14+13links | 不是用户行为账本，却带调用历史；实际树全部保留 |
| Markdown | 未发现运行时知识Markdown读写/投影机制；data下仅模型README.md | app/web/compare.html:389 有导出.md宣传，tools/file_issues2.py:47 描述待办；不能当已实现能力。未发现Markdown与SQLite实际双向同步冲突，已确认冲突是JSON回退与同库双状态。 |

SQLite schema实际核验：kv(k,v)；resources(id,bvid,page,cid,title,up,url,status,chapters,knowledge,meta,quality等)；segments(id,resource_id,idx,title,start,end,text,frame等)；knowledge(id,resource_id,segment_id,statement,t,node_id,mastery,activation,level,scene_tags,uses,variant_of,confidence等)；evidence(id,knowledge_id,kind,note,created_at)；events(id,ts,type,text,payload)；relations(id,src,dst,type,weight,why,created_at)；claim_variants(id,a,b,kind,score,why,created_at)。另有sqlite_sequence。没有个人认知确认、实践验证或版本历史的独立表。来源字段是普通TEXT，建表SQL未定义外键约束（app/store.py:19）。

## 四类状态分离核查表（收藏/确认/掌握/验证：字段、写入点、是否独立）

| 类别 | 字段 | 写入点 | 是否独立 |
|---|---|---|---|
| 收藏 | resources/knowledge记录；node.sources | app/store.py:123、199；app/engine.py:784；app/pipeline/run.py:543 | 有独立来源记录，但自动入树；seed同样计为收藏，无用户收藏动作门槛 |
| 认知确认 | node.commitment.agree/scenario/note/at | app/server.py:325 → app/engine.py:905 | 有字段，但同时改mastery，且重建复习对象；不能独立保持 |
| 知识掌握 | node.mastery/layer；knowledge.mastery枚举 | engine.py:834、932、948、1171；store.py:293 | 两套状态，互不同步；前者混认可/复习/使用/自评，后者含看过/懂了/在练/做出来了 |
| 实践验证 | node.usedCount/lastUsed；knowledge.mastery=demonstrated；evidence.note/kind | engine.py:843；app/web/app.js:741、828；store.py:296 | 无独立验证对象/产物/验收；非实践按钮也可增加usedCount；demonstrated覆盖原状态，evidence未存此次枚举值，不能重放状态历史 |

## 真实数据抽样（表名、行数、抽样 3 条原文）

只读URI：file:///D:/黑客松/黑客松dsh/data/yishi.db?mode=ro。计数：kv=1；resources=28；segments=78；knowledge=185；relations=0；evidence=5；events=188；claim_variants=11；sqlite_sequence=1。knowledge 状态分布 unknown=182、practicing=2、understood=1。resources缓存knowledge合计185、chapters合计78，与行数相符；duration合计3499秒，与章节覆盖3472.58秒不是同一口径。

knowledge 原文抽样3条（查询返回顺序，未改写）：

1. kn_d7a218c90a，t=17.34，unknown，node=n_14c999fe：“如果你现在不知道怎么区分定焦和变焦，那么请你观察一下这两只镜头的长相设计有什么区别？”
2. kn_0003a21aad，t=0，unknown，同节点：“那么这么多镜头，如果我们要去玩好它，首先我们要先学会对镜头进行分类。”
3. kn_d834015713，t=17.34，unknown，同节点：“那么咱们镜头分类呢，今天我们可以先玩一个一级分类，这个一级分类可以把我们的镜头分别分为定焦镜头和变焦镜头。”

evidence 抽样3条原文均为“阅读器里标记”：ev_d5ad8368d6（2026-11-30T20:45:25）、ev_e39a904833（20:45:26）、ev_145c2fc094（20:45:35），均指向kn_21c5255bcf，kind=manual；连续标记不等于三次实践。

claim_variants 抽样3条：var_d9a5e319e3 same/0.9336/“字面几乎一致”；var_b9159a5f22 same/0.8846/“字面几乎一致”；var_c4691287d3 near/0.5725/“同一姿势的不同说法”。这部分有双端claim ID与理由，不能将整个系统概括为完全无来源。

## 未验证项

- 未联网校验种子与真实视频内容/时间戳；未逐帧核验ASR与claim是否忠实。数据库存在来源不等于结论成立。
- 未启动浏览器/API；页面结论依据渲染代码，未检查部署版本或浏览器缓存。
- 未执行git，故提交号、工作区是否偏离该HEAD未验证；未执行pytest（测试可能写数据库/缓存，不符合本次只读约束）。
- 未运行回退加载、store.connect 或HTTP写接口：store.connect会执行DDL（app/store.py:72），所谓读取也不保证只读。内存复现直接覆盖engine.save_state为no-op，未调用engine.load_state。
- 未证明每次归并都错误；确认的是逐条来源/推导/版本保留不完整。Markdown扫描未覆盖仓库外部工具。
- 数据抽样不是用户身份或行为真实性的外部证明；数据库已有记录可能来自演示/测试，不能归因到真实最终用户。

## 复现命令（实际命令 + 退出码）

所有命令在项目根目录执行。以下为实际执行的关键内存复现及只读计数命令，退出码 **0**；-B禁止生成pyc，save_state在内存禁用。未把脚本另存为文件。

~~~powershell
@'
import sys,copy,json,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path('app').resolve()))
import engine
engine.save_state=lambda state: None
s=engine.build_initial()
print('INITIAL',len(s['nodes']),s['profile']['habits'],sum(bool(n.get('usedCount')) for n in s['nodes']))
empty={'nodes':[],'branches':[],'profile':engine.default_profile()}
engine.recount(empty);print('EMPTY',empty['profile'])
n={'id':'audit','title':'audit','mastery':0,'usedCount':0}
s={'nodes':[n],'branches':[],'events':[],'profile':engine.default_profile()}
for _ in range(17):engine.set_commitment(s,'audit')
print('17_AGREEMENTS',n['mastery'],n['usedCount'],n['commitment'],engine.due_reminders(s))
n.update(mastery=20,commitment={'agree':'yes','kind':'practical','stage':2,'due':'2099-01-01','done':False,'lastReview':'2026-01-01'})
engine.set_commitment(s,'audit');print('REPEAT',n['commitment'])
engine.set_commitment(s,'audit',agree='no');print('NO',n['commitment'])
engine.set_commitment(s,'audit');print('YES_AGAIN',n['commitment'])
n.update(mastery=0);print('EMPTY_EVAL',engine.apply_eval(s,[])['reading'],n['mastery'])
c=sqlite3.connect(Path('data/yishi.db').resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
for r in c.execute("select name from sqlite_master where type='table'"):
 t=r[0];print('TABLE',t,c.execute('select count(*) from "'+t+'"').fetchone()[0])
st=json.loads(c.execute("select v from kv where k='state'").fetchone()[0])
for r in c.execute("select id,statement,node_id,mastery from knowledge where mastery<>'unknown'"):
 d=dict(r);d['tree_mastery']=next((n['mastery'] for n in st['nodes'] if n['id']==d['node_id']),None);print('SPLIT',json.dumps(d,ensure_ascii=False))
print('LINKS',len(st['links']),sum(not x.get('sources') for x in st['links']))
print('TRANSFERS',sum(bool(n.get('transfers')) for n in st['nodes']))
c.close()
'@ | & 'C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe' -B -X utf8 -
~~~

关键输出：INITIAL=41/used缓存36/节点27；EMPTY.opened=4；17_AGREEMENTS=68/usedCount0/due[]；REPEAT.stage=2且lastReview消失；YES_AGAIN.stage=0；EMPTY_EVAL仍输出62%/37%强弱结论；TABLE行数见上。

另实际执行的静态定位命令（退出码 **0**）：

~~~powershell
rg -n "^def |mastery|layer|profile|recount|quality_of|commitment|merge|due|markdown|seed|认可|验证" app/engine.py app/store.py app/server.py app/intent.py app/jargon.py
~~~

初始目录枚举中执行了 `rg --files -g AGENTS.md -g '*.*' app docs/audit | Select-Object -First 90`，因docs/audit尚不存在，该工具调用退出码 **1**；不影响代码读取。一次包含`Select-Object -First 85`的批量rg截取调用亦返回 **1**，已改用Python逐行读与独立rg核实，未将它当作“无匹配”证据。其余Python读取/SQLite schema抽样调用退出码均为 **0**。唯一写入为本报告及其目录；未运行git、安装、应用持久化或数据库写语句。

P0 共 2 条；最严重的是 B01：预置知识及使用次数、日期未经用户行为证据就进入个人树，并以用户自己的收藏和掌握状态呈现。

