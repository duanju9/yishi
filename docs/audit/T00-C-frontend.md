# T00-C 前端与实验口径审计

对象：HEAD `358326bc9dcc7c4934049b7618ea15685d6c1b0f`；2026-12-01。只读代码、日志、JSON和SQLite immutable快照；仅本报告落盘。未修改源码、安装依赖、启动服务、提交或调用收费模型。P0表示已证实的紧急重大问题，P1影响核心真实性，P2为局部口径/潜在风险。静态HTML不自动等于造假。

## 结论（3-5 条）

- 主界面多数计数有API来源，但冷启动种子自带掌握度和使用次数，未评测雷达也有默认分；“有数据来源”不等于真实用户行为（engine.py:137、156、178；seed_visual.json:47）。
- 确认存在硬编码统计：收藏页80%、opened公式、冒烟报告固定98 passed；海报91→57却声称压掉43%，算术不符。未发现证据支持“全部前端数据都是假的”。
- 实验产物内部可核算：36个门控样本、24组策略的72个覆盖值、12条意图评测汇总均通过离线复核。但这不能证明原始远端模型调用身份，也不等于模型重跑。
- 宣传混合手填快照、经验估计与实验结果；研究报告有R2比例及示范时间点错误，耗时混用缓存重跑。未找到本范围“普通大模型 vs 弈识”的定量实验或产品留存率指标。
- tests未发现直接mock LLM/ASR并声称真实模型测试成功；有人工rows的“real_second”命名过强。异常原样输出有路径泄漏面，但所查资源error/meta未检出Windows绝对路径，不能判定已发生泄漏。

## 发现清单（编号 | 文件:行 | 问题 | 类型(假数据/假统计/口径不清/隐私) | 严重度 P0/P1/P2 | 证据）

| 编号 | 文件:行 | 问题 | 类型 | 严重度 | 证据 |
|---|---|---|---|---|---|
| F01 | app/engine.py:137,170,178,218；data/seed_visual.json:47；app/web/index.html:58 | 种子预填用户掌握和调用行为 | 假数据 | P1 | seed_visual节点mastery=80、usedCount=6；69/91/113行另有56/3、38/1、64/5。load_state无有效nodes时build_initial并保存，页面称“你的知识树”，不是当前用户行为证据。 |
| F02 | app/web/app.js:425；app/engine.py:259 | 固定80%及编造opened | 假统计 | P1 | 文案固定“80%的重复”；opened=int(sources*0.31)+4，零来源也得4。opened进入/api/state.profile；未发现当前页面读取opened，不把API字段冒称可见统计。 |
| F03 | app/engine.py:156,834,962,1088；app/web/app.js:197,445,501 | 默认能力分及“已经会了”缺客观测验 | 口径不清 | P1 | 未评测雷达默认62/48/55/37/41/52；记得+4、忘了-3；health凭枝mastery≥60把未调用节点列redundant，页面称“你已经会了”。是规则积分/自报，不是知识掌握概率。 |
| F04 | exp/feature_smoke.py:61,110,123；docs/research/FEATURE-TEST-LOG.md:4,29 | 自动报告未跑pytest就附成绩 | 假统计 | P1 | 直接拼入“98 passed”，无pytest执行；gzip“未压缩189KB”也是常量；上传500也通过。16/16是接口冒烟，不是端到端正确率。 |
| F05 | app/web/poster.html:154-157 | 43%与同页数字矛盾 | 假统计 | P1 | 91→57应为37.36%，非43%；0次手工整理未绑定事件证据。 |
| F06 | app/web/pitch.html:77-80；app/web/compare.html:291,393-396 | 当前规模和30秒宣传缺快照条件 | 口径不清 | P2 | 107/69/241/2、30s为HTML字面量，无API；当前快照不同，可能历史值，不据差异判造假。来源引用数也不等于视频数。 |
| F07 | app/engine.py:1078,1084,1105；app/web/index.html:149 | 将来源引用/主题比称重复率 | 口径不清 | P1 | sources汇总节点来源、不按URL去重；compression=1-nodes/sources。主题聚合不是重复内容真值；“真实数据，不是估算”过强。 |
| F08 | app/engine.py:410,563；app/web/app.js:377,398 | 检索百分比不是命中准确率 | 口径不清 | P2 | confidence=min(.97,最高枝投票/总投票+.3)；seconds=max(20,steps*11)，无校准；阅读时间标“约”，属于明确估计。 |
| F09 | docs/research/v2-pose-bench.md:67；exp/bench.py:196-211；exp/vlm.py:90 | 缓存墙钟与模型延迟混用 | 口径不清 | P1 | “8并发76张1.8秒”对应bench2.log:1；bench.log:62为9.4秒。缓存直接返回历史latency，wall为本次耗时，p50为历史请求，不能当冷启动性能。 |
| F10 | docs/research/v2-pose-bench.md:92-93 | 示例时间及R2比例错误 | 假统计 | P2 | V1 D点实际88.56/113.86/189.76，非63/89/164；37/76=48.68%非51%，79/98=80.61%非19%（19%是节省比）。 |
| F11 | exp/vlm.py:31,69,90；exp/metrics.py:25-32 | 模型身份/失败口径不足 | 口径不清 | P1 | 缓存键未含model/endpoint/max_tokens/detail；temperature=0但未锁模型版本/种子。metrics丢error字段，解析失败空dict→pred=False，可能影响特异度；未证实当前36行有HTTP失败。 |
| F12 | exp/intent_eval.py:43-50；app/web/app.js:364 | 评测口径及路线不等于产品 | 口径不清 | P1 | any关键词匹配claim+scene_tags，实为query级hit@k；无通用模型基线。测intent.recall_intent，主界面却调用/api/recall→engine.recall，不能拿0.75当主页面命中率。 |
| F13 | app/pipeline/run.py:124；app/store.py:148,154；app/server.py:182,200,229,300；app/web/app.js:637 | 原样异常及SELECT *暴露面 | 隐私 | P2 | resources.error/events可含文件系统异常，API返回meta/error，页面显示error前80字符；异常str(exc)可能含目录/用户名。当前资源error/meta未检出绝对路径，未诱发验证。 |
| F14 | app/web/app.js:361-368,435-438,486 | 加载/图形长度不完全代表数据 | 口径不清 | P2 | 检索固定30%是加载装饰，失败清空、空结果给说明，无假结果；漏斗最小6/3/2%、雷达半径至少10，零值可能仍有面积；sources=0有除零风险。styles.css:394是骨架动画，未发现CSS假数值。 |
| F15 | tests/test_intent_recall.py:13,64；tests/test_vision.py:25,39 | 测试名称/证明范围过强 | 口径不清 | P2 | real_second用人工rows仅断言t>0/URL格式；motion测试真ffmpeg但仅12秒×15fps=180帧，未到历史4000帧截断门槛，不能证明391秒长片回归已覆盖。 |

## UI→API→字段→来源 追踪表（至少 8 个可见指标）

`kv(k='state').v`是JSON状态，不是客观测量表；可回退data/state.json及seed文件（engine.py:218-235）。

| UI元素（app/web行） | API路由（server.py行） | 字段 | 来源表/代码 |
|---|---|---|---|
| 知识/枝数 app.js:71-74 | GET /api/state:168 | nodes/branches.length | kv.state；engine.load_state:218 |
| 收藏数 app.js:72 | GET /api/state:168 | Σnodes.sources.length | kv.state来源引用，非resources行数 |
| 已沉深层 app.js:67-69 | GET /api/state:168 | nodes.layer | kv.state；engine.layer_of:264；包括种子积分 |
| 从未调用 app.js:68-70 | GET /api/state:168 | !nodes.usedCount | kv.state；mark_use:834及种子 |
| 节点掌握 app.js:197 | GET /api/state:168 | nodes.mastery | kv.state；mark_use/review/apply_eval:834/948/1171 |
| 枝掌握 tree.js:193 | GET /api/state:168 | branches.mastery | kv.state；build_initial:189、apply_eval:1182，并非总按当前节点平均 |
| 雷达 app.js:495,501 | GET /api/state:168 | profile.dimensions.score | kv.state；default_profile:150、apply_eval:1171 |
| 压缩率 app.js:444 | GET /api/health:175 | insights/compression | engine.health:1076，从kv.state计算引用/主题比 |
| 识别百分比 app.js:377 | POST /api/recall:303 | intent.confidence | engine.recall:410，文本枝投票，无准确率表 |
| 召回来源/分钟/阅读时间 app.js:397-398 | POST /api/recall:303 | stats.sources/minutes/seconds | kv.state chosen.sources按URL去重；engine.py:545-563；秒数经验值 |
| 资源/章节/知识/分钟 app.js:648-651 | GET /api/resources:181 | stats.resources/segments/knowledge/minutes | resources/segments/knowledge COUNT；SUM(segments.end-start)/60；store.py:334，“被读懂”实为章节时长 |
| 处理进度 app.js:616,635 | GET /api/resources:181 | items.progress/stage | resources；pipeline/run.py:45,135,185,316，阶段权重4→32+34p→100，非实际总耗时占比 |
| 阅读器掌握 app.js:809,828 | GET /api/resources/{rid}:184；POST /api/knowledge/{id}:318 | knowledge.mastery | knowledge表；store.set_mastery:293并写evidence；自报，区别于topic数值分 |
| 到期数 app.js:83-101 | GET /api/reminders:214 | due[] | kv.state.nodes.commitment；engine.py:998 |
| 变体 app.js:308-315 | GET /api/variants:231 | items.a/b/kind | claim_variants连接knowledge；store.py:286，不是准确率 |
| persona比例 | 生成时GET /api/state | nodes.moves.from/t/q | tools/persona_report.py:35-52,98-100；最终HTML静态 |
| pitch/poster/compare | 无 | HTML字面量 | 未绑定实时表，见下表 |
| 留存率/普通模型对照收益 | 未发现 | 未发现 | 无队列留存/A/B结果；C-data-structures.md:200是未来计划 |

当前只读数据：resources=28、segments=78、knowledge=185、events=188；kv.state=103节点、19枝、152来源引用、evalRounds=2。habits却为collects=72/opened=26/used=36/sunk=3，派生快照可能未重算，不能混用。immutable连接忽略WAL，若有并发写或未合并WAL，不代表服务最新状态。

## 对比/宣传数字核查表（数值 | 出处行号 | 真实/手填/无法验证）

“手填”仅指字面量且未找到对应批次生成链，不推断主观造假。

| 数值 | 出处行号 | 真实/手填/无法验证 |
|---|---|---|
| 80%重复 | app/web/app.js:425 | 手填，无实验绑定 |
| 91/57/43%/0次整理 | app/web/poster.html:118,154-157 | 手填；43%算术不符 |
| 新增3/已有1/冲突1 | app/web/poster.html:169,172,175 | 手填演示，无资源ID/运行批次 |
| 107来源/69主题/241 claim/30s | app/web/pitch.html:77-80 | 手填快照及耗时，无法验证历史条件 |
| 11枝69主题；80秒ASR用5秒 | app/web/pitch.html:112,158 | 静态声称，未找到绑定的复现记录 |
| 69/241/107/2冲突/0导出 | app/web/compare.html:393-397 | 手填；0导出为功能描述，不是效果实验 |
| 55k/16k/8k/5.5k/3.8k/58星 | app/web/compare.html:170-175 | 静态写入，无抓取时刻/快照关联；未联网核对 |
| video1/youtube0/bilibili0/timestamp0/conflict0/mastery0/ingest11 | app/web/compare.html:180 | 未固定所查commit/检索命令，无法重现 |
| persona 9/3/0.6、67%/11%/11%；4/2/0.86、0%/0%/0% | docs/persona-demo.html:55-75 | 有状态生成代码，不是无来源硬编；词表/正则计数（tools/persona_report.py:18-31），未逐条认证历史快照 |
| persona各1视频 | docs/persona-demo.html:101-102 | 明示小样本限制；quality来自moves.q，不是独立人工质量评测 |
| gate .778/.652/1.0 | exp/metrics.json:2-11 | 已重算36行一致；仅内部一致性 |
| gate上限.806/.696 | docs/research/v2-pose-bench.md:101-102 | 当前metrics未支持上限，需另一批完整记录 |
| U覆盖100%；R2比例51/93/72/19% | docs/research/v2-pose-bench.md:90,93 | 覆盖限9个D点±2秒；R2正确约49/93/72/81% |
| V1 D点63/89/164秒 | docs/research/v2-pose-bench.md:92 | 与points+labels不符，实际88.56/113.86/189.76 |
| intent @1=.6667/@3=.75，覆盖子集.7273/.8182 | exp/intent_eval.json 顶层字段 | 已复算8/12、9/12、8/11、9/11；关键词hit，非人工语义质量 |
| 16/16、98 passed | docs/research/FEATURE-TEST-LOG.md:4,29 | 16项有检查代码但未重跑；98为脚本硬填 |
| 92 passed/81+11 | docs/research/V0.7-DELIVERY.md:4,36 | 历史声称，本次未核对完整pytest执行日志 |
| FTS5 300–500倍、12对precision1/recall.43、$0.36 | docs/research/C-data-structures.md:34,121,123 | 前两项未找到本范围绑定产物；成本明确估计，非模型实测 |
| DMR94.8%、LongMemEval+15.2/+18.5% | docs/research/A-memory-systems.md:66 | 外部论文自报，非弈识结果；未联网认证 |

协议：bench.py:218-240给rids、fps=2、U/U8/S/P/R/R2；labels.py:17-28固定3片×12等距点，D9/P14/T13，第四片参与策略对照。README:42-53给命令及小样本声明，无随机抽样/独立测试集/多标注一致性。等距采样无需种子，但模型版本与随机性未锁定。bench.frames记录error（183-193），metrics只保留预测/GT，失败可按pred与GT定位，但无法区分网络失败。intent记录12条query/keys/top/gaps/hit/has_source，无通用模型基线，实际匹配scene_tags比“claim原文”说明更宽。

日志：exp下13个.log（bench、bench2…10及3个pip日志）。bench.log:62-64与bench2.log:1-3的gt_events、姿态图片数不同，是不同阶段协议；bench7.log:62-65有对照结果/done。缺统一run-id、git SHA、环境和退出码关联。NativeCommandError可能只是PowerShell记录stderr，不能直接等于失败；pip日志不是效果证据。

## 测试 mock 清单（测试文件 | mock 对象 | 是否冒充真实调用）

| 测试文件 | mock/固定输入 | 是否冒充真实调用 |
|---|---|---|
| tests/test_engine.py:15-17 | monkeypatch save_state为空函数、人工state | 否，规则测试，非学习效果 |
| tests/test_store.py:15-18 | DB_PATH/DATA临时目录 | 否，真实临时SQLite，非LLM |
| tests/test_upload.py:1,27-30 | DB_PATH/DATA/RES_DIR及文件元数据 | 否，明示不跑ffmpeg/ASR |
| tests/test_stratify.py:3,32,79-83 | 12条人工标注、临时DB | 否，规则一致率≥80%，不是模型准确率 |
| tests/test_intent_recall.py:13-39,64-70 | 人工ROWS/STATE/VARIANTS、虚构资源路径 | real_second命名过强；只证URL/正时间，文件开头明示离线 |
| tests/test_understanding.py:18-59 | 人工字幕/响应，执行过滤清洗 | 未见请求mock；也没执行真实LLM，不能算模型理解测试 |
| tests/test_pipeline.py:21-170 | 人工cues/moves/运动参数 | 否，运行规则函数，非ASR端到端 |
| tests/test_vision.py:25-46 | ffmpeg合成12秒视频 | 否，真实ffmpeg；不覆盖4000帧边界 |
| tests/test_gates.py:17-20 | patch scan_imports加入假包 | 否，门禁测试 |
| tests/test_api.py:1-36,116 | 运行服务请求，不可用整体skip | 无模型mock；验证既有结果，不重新摄入/推理 |
| tests/test_jargon.py:35,168 | 实库选资源/HTTP及人工词典样例 | 无LLM/ASR mock，检索路由测试 |

未证实“mock冒充真实模型测试”；已证实“报告不跑pytest却写98 passed”。两者不能混同。

## 未验证项

- 未联网验证星数、外部论文/价格；未OCR核查PNG截图，也未浏览器验收布局。
- 未运行bench/metrics原入口（收费调用、写缓存/结果）；intent_eval写JSON且load_state/store.connect可能写库；feature_smoke上传伪视频并写报告。sizes.py:4用普通SQLite连接，未原样执行，改以只读统计核查。
- 未跑完整pytest，避免临时文件/缓存、服务和数据库副作用违反唯一写入限制。不把静态检查当作测试通过。
- 路径风险为代码链路推断；当前资源error/meta未检出C:/D:绝对路径，未诱发异常，未确认远程可利用性。正常媒体URL用资源ID相对路径（app.js:298/server.py:268）。
- 未验证GT标注者身份/画面对齐、原始账单、模型身份。缓存及JSON一致性不是外部真实性认证。
- 无用户队列留存、客观掌握测验或普通模型对照数据，不能给出这类收益。

## 复现命令（实际命令 + 退出码）

工作目录为项目根目录。初次git rev-parse HEAD被dubious ownership拒绝（git退出128，与文件枚举合并调用整体退出1）。随后命令级放行，不修改git配置：

```powershell
git -c safe.directory=D:/黑客松/黑客松dsh rev-parse HEAD
git -c safe.directory=D:/黑客松/黑客松dsh status --short
```

均退出0；HEAD如页首。status有ignore/.pytest_cache读取警告，原已存在未跟踪data/yishi.db.bak-20261201-2045和docs/superagent/，未触碰。

实际执行的低成本只读断言（退出0）：

```powershell
@'
import json,pathlib,sqlite3
L=lambda f:json.loads(pathlib.Path(f).read_text(encoding='utf-8'))
m=L('exp/metrics.json'); b=L('exp/bench/summary.json'); p=L('exp/labels/points.json'); lab=L('exp/labels/labels.json')['labels']; g=m['gate_rows']
pos=[x for x in g if x['gt'] in ('D','P')]; neg=[x for x in g if x['gt']=='T']; tp=sum(x['pred'] for x in pos); tn=sum(not x['pred'] for x in neg)
assert m['gate']==dict(pos=len(pos),neg=len(neg),tp=tp,fn=len(pos)-tp,fp=len(neg)-tn,tn=tn,accuracy=round((tp+tn)/len(g),3),recall_evidence=round(tp/len(pos),3),specificity=round(tn/len(neg),3))
for r in m['strategies']:
 s=b[r['rid']]['strategies'][r['strategy']]
 for k in ('images','prompt_tokens','cost_usd','latency_p50','latency_p95'): assert r[k]==s[k]
 for k,label,w in [('cover_D_1s','D',1),('cover_D_2s','D',2),('cover_P_2s','P',2)]:
  ps=[x for x in p if x['rid']==r['rid'] and lab[str(x['idx'])]==label]
  v=round(sum(any(abs(f['t']-x['t'])<=w for f in s['frames']) for x in ps)/len(ps),3) if ps else None
  assert r[k]==v
print('PASS gate=36 strategy_rows=24 coverage_cells=72')
e=L('exp/intent_eval.json'); rows=e['items']; cov=[x for x in rows if x['has_source']]
for suffix,key in [('1','hit1'),('3','hit3')]:
 assert e['recall_at_'+suffix]==sum(x[key] for x in rows)/len(rows)
 assert e['covered_recall_at_'+suffix]==sum(x[key] for x in cov)/len(cov)
print('PASS intent n=',len(rows),'covered=',len(cov),'hits=',sum(x['hit1'] for x in rows),sum(x['hit3'] for x in rows))
c=sqlite3.connect(pathlib.Path('data/yishi.db').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
st=json.loads(c.execute("select v from kv where k='state'").fetchone()[0]); print('DB',[(t,c.execute('select count(*) from '+t).fetchone()[0]) for t in ('resources','segments','knowledge')]); print('STATE nodes,branches,sources',len(st['nodes']),len(st['branches']),sum(len(n.get('sources',[])) for n in st['nodes']))
'@ | & 'C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe' -B -
```

输出：PASS gate=36 strategy_rows=24 coverage_cells=72；PASS intent n=12 covered=11 hits=8 9；DB=28/78/185；STATE=103/19/152。仅复算统计与核对成本/延迟抄录，不复算模型生成、真实计费或现算法排名。

报告首次PowerShell写入因嵌套here-string语法错误退出1，解析阶段未执行；随后apply_patch写入本文件。

P0 数量：0；最严重的一条为 F04（P1）：自动测试报告未执行 pytest 却直接写入“98 passed”，使通过声明缺失执行证据。
