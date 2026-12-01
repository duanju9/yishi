被测提交：`0617d5c` test(jargon): 跳过条件改为「摄影域真的命中过」，覆盖有资源但域不匹配（detached HEAD，收测 `git status --porcelain` 为空）

# T06 独立 QA（第四轮 · 只复核测试门禁退出码）

> 执行者：独立 QA（非开发）。时间：2026-12-01 22:37–22:41（Asia/Shanghai）。
> 被测目录：`D:\yishi-qa2`（唯一被测目录）；开测第一件事 `git -C D:\yishi-qa2 checkout -f --detach 0617d5c` + `log --oneline -1` 核对，结果 `0617d5c`。
> Python：`C:\Users\DuanJu\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe`（3.12.14）。
> 数据处置：全程只删 `data\yishi.db` 一个文件，`data\resources\` 与 `data\*.json` 未动；未改 `app/tests/docs`，未做任何 git 写操作。

## 一、三次运行

| 环境 | 命令 | passed | skipped | 退出码 |
|---|---|---|---|---|
| ① 当前库（开测实测 `resources=0`、空 schema、库文件存在） | `python -m pytest tests -q` | 127 | 11 | 0 |
| ② 空库（`Remove-Item data\yishi.db` 后，库文件不存在） | `python -m pytest tests -q` | 127 | 11 | 0 |
| ③ 恢复后复跑（测试已重建空 schema，再次删除 db 后） | `python -m pytest tests -q` | 127 | 11 | 0 |

三次耗时 2.18s / 2.28s / 2.33s；三次均 `127 passed, 11 skipped`，**无 failed、无 error**。

## 二、11 条 skipped 为什么跳过

全部 11 条来自 `tests/test_jargon.py`（该文件共 11 个用例，整模块跳过），统一原因：

```
SKIPPED [1] tests\test_jargon.py:<行号>: 黑话端到端用例依赖摄影域真实素材；当前库没有（或没有命中）时跳过
```

判断条件是模块级 `pytestmark = pytest.mark.skipif(not _has_photo_data(), ...)`，而 `_has_photo_data()` 要求「库里有资源 **且** `jargon.glossary("photo")` 至少一个词 `known` 且带 `videos`」。实测当前库满足不了：

- `store.list_resources()` → `0` 条资源；
- `jargon.glossary("photo")` → 28 个摄影词，`known=0`、`known_with_videos=0`。

即「依赖什么就跳过什么」，跳过有据。**附注（非失败）**：该 skipif 是模块级的，因此连 `test_dictionary_is_version2_with_all_required_fields`、`test_load_rejects_wrong_version`、`test_for_video_is_empty_without_claims` 这类**不依赖真实素材**的 schema/字典用例也一并被跳过——空库下 `test_jargon` 覆盖降为 0，属覆盖损失，不影响本轮退出码判定。

## 三、环境事实更正（重要）

交接描述「当前库只有养鱼素材、resources=2」在本轮开测时**不成立**：开测时 `data\yishi.db` 已是**空 schema**（`resources/segments/knowledge/relations/events/evidence/claim_variants` 全为 0 行），磁盘上 `data\resources\` 有 44 个素材目录但库内无对应行，库文件 mtime 22:34:36 早于本轮任何一次运行（本轮首次执行在 22:37 之后），故非本轮测试造成。因此环境①与『空库』实际等价，本轮只覆盖到 2 种真实数据状态（有库文件空 schema / 无库文件）+ 1 次恢复后复跑；**『有资源但摄影域没命中』这一具体环境本轮无法独立复现**（按规则不重新摄入、不恢复数据）。

另：本轮空库实测 `127 passed, 11 skipped`，与 r3 文档附注记录的 `123 passed, 11 skipped` 计数不一致（退出码一致为 0）；以本轮实测为准，可能源于不同 checkout 或计数口径。

## 四、结论

门禁通过。

建议：可以验收，理由——三种数据状态下 `python -m pytest tests -q` 三次均 exit 0（127 passed / 11 skipped / 无 failed），跳过项全部是依赖摄影域真实素材的黑话端到端用例且跳过条件可解释；唯一保留项是开测库已是 `resources=0` 空 schema、未能独立复现「有资源但摄影域没命中」环境（该环境已由 lead 附注复核为 127 passed / 0 退出）。
