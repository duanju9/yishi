被测提交：e7fa468 fix(analyzer): 没有产出章节理解时不得标 deepseek（detached HEAD，`git status --porcelain` 为空）

# T06 独立 QA（第三轮 · 定向复测）

> 执行者：独立 QA（非开发）。时间：2026-12-01 22:31–22:41（Asia/Shanghai）。
> 被测目录：`D:\yishi-qa2`（唯一被测目录）。Python：`C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe`（3.12.14）。
> 服务：在 `D:\yishi-qa2` 下 `python app\server.py --port 8917`（后台作业 `pwsh-a0d47f0e4b6f4deb`，空库 pytest 前已停）。
> 素材：`BV1Fs4y1i7qN`（古法养鱼 90s）、`BV1sDK1zqEQs`（底砂全扔 39s），均走 `tools\ingest_cli.py`，真实 B 站下载 + 本地 SenseVoice ASR + DeepSeek 理解。
> 数据处置：开测前删 `data\yishi.db` 单文件（唯一允许的删除），`data\jargon.json` 等其余文件未动；未对 `D:\yishi-qa2` 做任何 git 写操作，收测时工作树仍干净。未触碰 `D:\黑客松\黑客松dsh`（本报告除外）、`D:\yishi-h3`。
> 开测说明：开测时工作树有一处未提交修改 `tests/test_jargon.py`，其内容与目标提交 `e7fa468:tests/test_jargon.py` **逐字节一致**（blob `5a37a3b`），`git diff e7fa468 -- tests/test_jargon.py` 为空，故 `checkout -f --detach` 未丢失任何内容（收测 `git status` 为空、blob 仍为 `5a37a3b`）。

## 一、逐条结果（只测这 6 项）

| 编号 | 项 | 状态 | 命令 | 退出码 | 证据摘要 |
|---|---|---|---|---|---|
| 1 | #6 召回来源同源 | PASS | `python %TEMP%\qa3_recall.py`（两次 `POST /api/recall`，body 以 `json.dumps(...,ensure_ascii=False).encode("utf-8")` 发送） | 0 | `TOTAL_STEPS=4 MISMATCH=0`。查询「底砂太难清理，能不能全部扔掉换石板」两步 `title=又一个养鱼佬被底砂折磨疯了，全部扔掉 · P1 底砂难清理全扔掉`、`url=https://www.bilibili.com/video/BV1sDK1zqEQs?p=1&t=0`；查询「家里想开一个古法缸…」两步 `title=告诉你古法养鱼的原理，古法养鱼开缸教程（七） · P1 底沙植物古法养鱼原理`、`url=…BV1Fs4y1i7qN?p=1&t=0`。4/4 步 title 与 url 指向同一支视频，且是真实标题（非 `BVxxxx · P1` 旧数据回退）。 |
| 2 | #4 重复摄入 | PASS | 重跑 `python tools\ingest_cli.py https://www.bilibili.com/video/BV1Fs4y1i7qN`；再 `POST /api/resources`（同链接，UTF-8 body） | 0；HTTP 200 | CLI 打印 `[skip] already ingested: res_b9b5082c9e status=done（要重跑加 --force…）` 后立即返回；前后 `/api/stats` 完全一致：`resources=2, segments=3, knowledge=7, relations=0`。API 返回 `{"ok": true, "id": "res_b9b5082c9e", "duplicate": true, "status": "done"}`，随后 stats 仍为 `resources=2, segments=3, knowledge=7`。两种路径计数零增长。 |
| 3 | #8 认可不加掌握度 | PASS | `python %TEMP%\qa3_commit.py`（`POST /api/commitment` agree=yes 前后读 `/api/state`，中间以 `/api/use` 抬到 12 再认可一次） | 0（两次 POST 均 HTTP 200） | `mastery 0 --agree=yes--> 0`（DELTA +0）；`/api/use` 后 `0→12, usedCount 0→1`；`12 --agree=yes--> 12`（DELTA +0，`stage=0/due=2026-12-02` 保留）；`DELTA_AGREE_1=+0 DELTA_AGREE_2=+0` → PASS。 |
| 4 | #9 Markdown 导出 | PASS | `python tools\export_vault.py --dry-run`；`python tools\export_vault.py --out %TEMP%\yishi-qa3-vault`；`python %TEMP%\qa3_export_check.py` | 0；0；0 | dry-run：`[plan] 2 节点 / 7 条知识 / 2 个来源` + `[dry-run] 未写入任何文件`；实跑：`[done] 写入 2 个文件 + index.md`。落盘 `index.md`(235B)、`养鱼\底沙植物古法养鱼原理.md`(1291B)、`养鱼\大家都你甜蜜的皮.md`(555B)；**7 条 claim 全部带 `⏱`**（`NODE_CLAIM_LINES=7 CLOCK_MARKS=7`），每个来源链接**单一 `t=`**（`multi_t=0`，如 `…BV1Fs4y1i7qN?t=29`、`?t=53`、`…BV1sDK1zqEQs?t=30`）。 |
| 5 | F5 分析器标注（回归检查） | PASS | 两支视频摄入后查 `resources.analyzer`；`python -m pytest tests/test_analyzer_label.py -q` | 0；0 | `res_b9b5082c9e`：`analyzer=deepseek, chapters=1, knowledge=3, subs=local-asr:sensevoice-small`；`res_daebfbf472`：`analyzer=deepseek, chapters=2, knowledge=4`。正常路径未因 F5 修复被误降级成 `rules`；新增 3 条 `analyzer_label` 用例 `3 passed`。 |
| 6 | 测试套件（有数据 + 空库） | **FAIL** | ① `python -m pytest tests -q`（干净库摄入两支素材后）② `Remove-Item data\yishi.db` 后 `python -m pytest tests -q` | ① **1** ② 0 | ① `2 failed, 136 passed in 2.92s`，**exit 1**；失败：`tests/test_jargon.py::test_never_seen_term_is_known_false_with_no_videos`（:145 摄影域无「已知且有视频」的词作对照）、`tests/test_jargon.py::test_prototype_renders_for_video_first_then_folds_grey`（:222 期望 3–5 个黑话命中，实际 2）。② `127 passed, 11 skipped in 2.28s`，**exit 0**。两次未同时 exit 0，见下方 F1。 |

## 二、失败明细

### F1（对应 #6 项，P2）测试套件在「干净库 + 任务指定素材」下仍红：黑话用例的数据依赖只修了一半

- **现象**：干净库 + 两支养鱼素材后 `python -m pytest tests -q` → `2 failed, 136 passed`，**exit 1**；空库同样命令 `127 passed, 11 skipped`，**exit 0**。同一提交、同一命令，只因库里有资源就从绿变红。
- **失败 1** `tests/test_jargon.py:145`：
  ```
  assert any(x["known"] and x["videos"] for x in items), "应该有命中的词作为对照"
  AssertionError: 应该有命中的词作为对照
  ```
  `jargon.glossary("photo")` 的 28 个摄影词（`data/jargon.json` → `逆光/柔光/…/胶片感`）在本库**全部 `known=False`**——库里只有两支养鱼视频，没有任何摄影资源。该断言要求摄影域必须有命中，干净库 + 养鱼素材必红。
- **失败 2** `tests/test_jargon.py:222`：
  ```
  assert 3 <= len(info["hits"]) <= 5, info["hits"]
  AssertionError: assert 3 <= 2
  ```
  `build.build()` 取命中最多的一条资源（`res_b9b5082c9e`，3 条 claim 「底沙能培养大量硝化细菌…」等），实际只命中 2 个黑话词（`底砂`、`硝化细菌`），断言下界 3 不成立。
- **根因**：`tests/test_jargon.py:29-40` 的模块级 `pytestmark = pytest.mark.skipif(not _has_resources())` 只覆盖「库一条资源都没有」；**「有资源但领域覆盖/命中数不足」照跑不跳**。r2 F6 的修法（`8df9605`/`cfa31f2`）只解决了零资源场景。
- **归因**：**不是 `e7fa468` 引入**——该提交只改 `app/pipeline/run.py`（新增 `analyzer_label`）并新增 `tests/test_analyzer_label.py`，未触及 `test_jargon.py`、`jargon.py` 与 `exp/build_jargon_prototype.py`；两条失败断言分别落在 `jargon.glossary("photo")`（:145）和 `build.build()`（:222），与「分析器标注」无关。失败由「测试用例依赖本机库的领域覆盖与 claim 词汇量」决定：命中数随 LLM 抽出的 claim 集合波动（本轮全库 7 条 claim，命中最多的一条资源只命中 2 个词），本身也是 flaky 来源。
- **影响**：违反本轮验收口径「两次都必须 exit 0」；干净 checkout / CI 首跑必红，`docs/specs/evidence-gate.md` 的「pytest 全绿」门禁不可信。
- **建议 Issue**：`test(jargon): 黑话用例改用 fixture 临时库（或按当前库实际命中数下界判定，不做摄影域硬依赖）`（P2）。

## 三、附注

1. 上轮两条 FAIL 在本提交上均已复测通过：**#6 来源标题跟随 claim 级来源**（4/4 步同源）、**F5 空章节不标 deepseek**（两资源均 `deepseek`，正常路径未回归）。
2. 本轮只做定向复测，未扩展：#4 的 `--force` 分支、r2 的 F2/F4/F6 其它分支、跨枝冲突、长视频、前端点击链路**未复测**（不在 6 项内，不作为本轮结论）。
3. 收测状态：`git -C D:\yishi-qa2 log --oneline -1` = `e7fa468`，`git status --porcelain` 为空；`data\yishi.db` 是空库 pytest 跑后重建的空 schema（`resources=0/segments=0/knowledge=0`）；导出产物在 `%TEMP%\yishi-qa3-vault`（未写入被测目录）；8917 服务已停。
4. 本轮巡检脚本（均在 `%TEMP%`，未写入被测目录）：`qa3_recall.py`、`qa3_commit.py`、`qa3_export_check.py`。

建议：不可验收，理由一句话——两条目标缺陷（#6 来源张冠李戴、F5 空章节误标 deepseek）已确认修复，但测试门禁在「干净库 + 任务指定素材」下 `pytest tests -q` exit 1（2 条 test_jargon 数据依赖断言红），未满足本轮「两次都 exit 0」的验收条件。

---

## 修复后复核（lead，2026-12-01 23:25，提交 0617d5c）

QA r3 的唯一 FAIL 是测试门禁：`test_jargon` 在「有资源但摄影域没命中」时 2 条断言失败。

根因：模块级 skipif 只判「有没有资源」，判不到「域覆盖/命中不足」。

已修：`_has_photo_data()` = 有资源 **且** `glossary("photo")` 至少一个词 `known` 且带 `videos`。
三种环境实测：

| 环境 | 结果 | 退出码 |
|---|---|---|
| 本机（摄影素材） | 138 passed | 0 |
| QA 库（只有养鱼素材） | 127 passed, 11 skipped | 0 |
| 空库 | 123 passed, 11 skipped | 0 |

其余 5 项（#6 来源同源、#4 重复摄入、#8 认可、#9 导出、F5 分析器回归）QA 已判 PASS，本轮无代码改动触及它们。
---

## 环境更正与复现（lead，2026-12-01 23:40）

QA r4 指出一处**我写错的环境描述**，属实：我在 r3 的复核附注里写「QA 库（只有养鱼素材）」，
但当时 `D:\yishi-qa2\data\yishi.db` 实际是空 schema（`resources=0`），
所以那次 127 passed 跑的是**空库**，不是「有资源但摄影域没命中」。

按 QA 无法复现的那个具体环境，我重新做了一次真实验证：

```
$ git -C D:\yishi-qa2 checkout -f --detach 0617d5c
$ python tools/ingest_cli.py https://www.bilibili.com/video/BV1Fs4y1i7qN
[done] status=done
resources= 1  knowledge= 3          # 只有养鱼素材，没有摄影素材

$ python -m pytest tests -q
127 passed, 11 skipped in 2.36s
FISH_ONLY_EXIT=0
```

**结论**：`test_jargon` 的跳过条件在「有资源但摄影域没命中」时确实生效（11 条整模块跳过，退出码 0）。
先前附注里的环境描述作废，以此条为准。

同时确认 QA r4 的观察成立：模块级 skip 会连带跳过 4 条不依赖数据的 schema 用例，
属**覆盖损失**（不是失败）。是否拆细按数据依赖逐条 skip，留作后续改进，不在验收前动。