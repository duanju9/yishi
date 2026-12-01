# Markdown 导出（export-vault）

## 目标
把 SQLite 里的知识单向导出成 Obsidian 可读的 Markdown 库：一个节点一个文件，每条知识带秒数、来源链接与生成它的分析器，另附 `index.md` 总览。

## 非目标
- **不做双向同步**：导出只写，系统不读回（`docs/contracts.md` §1：Markdown 是单向投影）。
- 不做在线 API（`/api/export`）——本轮只要命令行工具，避免为导出开放写接口。
- 不做增量/冲突合并，每次全量覆盖。
- 不导出原始视频与关键帧。

## 方案
1. `tools/export_vault.py`：
   - `load()` 只读打开 SQLite（`mode=ro`），把 `knowledge` 与 `resources`/`segments` 连起来
   - 按 `node_id` 分组，每个节点一个 `<out>/未分类/<节点名>.md`
   - 文件头 YAML frontmatter：`id` / `branch` / `claims` / `exported` / `source`
   - 每条知识一行 checkbox + 缩进元信息：`⏱ mm:ss · analyzer · [标题](带秒数链接)`
   - `index.md` 汇总节点、分枝、条数
   - `--dry-run` 只报计划不写盘
2. 链接用 `with_t()` 处理：已有 `t=` 参数就替换，避免 `&t=0&t=53`（H3 实测过的坑）。
3. 文件名用 `safe_name()` 去掉 Windows 非法字符并截断 60 字。

被否掉的方案：
- 「导出为一个大 JSON」：用户要的是 Obsidian 可读，不是机器格式。
- 「在 app 里加 /api/export」：导出是低频操作，开放写接口反而增加攻击面与契约负担。

## 验收
- [ ] `test_render_node_has_frontmatter_and_claims`：frontmatter 字段齐全，每条 claim 有秒数
- [ ] `test_with_t_replaces_existing`：`...&t=0` 追加后只有 1 个 `t=`
- [ ] `test_safe_name_strips_illegal_chars`：`/ \ : * ? " < > |` 全部替换
- [ ] `test_stamp_formats`：29.13 → `00:29`，65 → `01:05`
- [ ] 真实库上 `--dry-run` 能报出节点数与知识数
- [ ] `python -m pytest tests -q` 全绿

## 依赖
无新增依赖：只用 Python 标准库 `argparse` / `os` / `re` / `sqlite3` / `sys` / `time`。
不引入 Obsidian 相关包，也不调用外部服务。

## 变更记录

- 2026-12-01 初版：T06 QA 实测「#9 Markdown 导出不存在」、Issue #7（P0）
