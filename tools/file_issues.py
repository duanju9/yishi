"""把设计缺口写成 GitHub issues（token 从 git credential 取，不打印）。"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPO = "duanju9/yishi"
API = "https://api.github.com"


def token() -> str:
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=25,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def call(method, path, tk, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={
        "Authorization": f"token {tk}", "Accept": "application/vnd.github+json",
        "User-Agent": "yishi-issue-bot", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


ISSUES = [
    {
        "title": "[P0] 回溯归并 232 条历史 claim（改造前没有 cid）",
        "body": """## 背景

V0.4 把知识单位从「节点」改成「claim」（见 [docs/DESIGN.md](../blob/main/docs/DESIGN.md)）。
改造前写入的 `moves[]` 没有 `cid`、`sources[]`，所以它们能被检索、却没有资格参与归并。

## 现状

- 当前 69 个 topic / 241 条 claim
- 其中 **232 条没有 cid**，只有 9 条是改造后写入的
- 结果：同一件事在不同节点里重复存在，压缩率上不去

## 要做

写一个一次性迁移脚本 `tools/backfill_claims.py`：

1. 扫描所有没有 `cid` 的 move，按所属枝分组
2. 组内用 `_similar()` 找候选对（阈值 0.30），再交给 DeepSeek 判 same / complement / conflict
3. `same` → 合并：保留质量最高的文本，把另一条的来源并进 `sources[]`
4. `conflict` → 两条都留，补 `status=conflict` 与 `conflictWith`
5. 迁移结果写回 `state.nodes[].moves`，并回填 `knowledge.claim_id`

## 验收

- [ ] claim 总数下降 ≥ 30%（241 → 170 以内）
- [ ] 每条 claim 都有 `cid` 和 ≥1 个 `sources`
- [ ] `--dry-run` 输出待合并对，抽样 20 对人工检查准确率 ≥ 90%
- [ ] 迁移前后跑同一组检索 query，结果集不退化
- [ ] 迁移脚本可重复执行（幂等）

## 风险

误合并会丢掉独立观点。所以必须先 dry-run、人工抽查，再写库；并且合并只改 claim 层，不删原始来源。
""",
    },
    {
        "title": "[P1] topic 聚合：同一主题的两派做法现在挂在两个节点上",
        "body": """## 现象

灌入《又一个养鱼佬被底砂折磨疯了，全部扔掉》后，冲突正确识别了：

- A `马达养了走地鱼`：底砂难清理时可全部捞出，改用石板铺满缸底
- B `铺底沙种植物养鱼法`：底沙中能培养大量硝化细菌，推荐火山石加水草泥再加点溪流沙
- why：一个要捞出底砂，一个推荐铺底砂

**但它们在树上仍然是两个节点**，只有一个节点挂了 `conflicts` 记录。用户看到的是两个孤立的知识点，
而不是「底砂这件事有两种做法」这一个主题。

## 要做

1. 引入 topic 层：节点增加 `topic` 字段（或独立表），同一主题的节点归到同一个 topic 下
2. 冲突对自动建立 `same_topic` 关系，UI 在 topic 视图里并排展示两派做法
3. 树上把同 topic 的节点画成一组（子簇）

## 验收

- [ ] 底砂的两条做法在同一个 topic 视图里并排出现
- [ ] 每个做法下面列出各自来源与质量分
- [ ] 树上能看到「底砂」这个主题下有两个分支

## 备注

topic 的命名需要人工可读（`底砂` 而不是 `n_85ffdf99`），可以考虑用出现频次最高的名词短语 +
DeepSeek 归一化。命名质量差会让这个功能变得没用。
""",
    },
    {
        "title": "[P1] 跨 UP 多来源验证：现在的 support=2 其实是同一个 UP 的两遍",
        "body": """## 现状

claim 层已经支持多来源（`support` 字段），实测有 7 条 claim `support=2`。

但抽查发现：**这 7 条的来源都是同一个 UP**（豚哥爱养鱼），是因为同一支视频重灌了一遍导致的。

也就是说，机制通了，但"不同的人说同一件事"这个真实场景**还没有被验证过**。

## 要做

1. 找 2–3 个不同 UP 讲同一主题的视频（养鱼/摄影都行），灌进同一个枝
2. 观察 `same` 判定是否会把它们合并成一条 claim、`support` 是否累加
3. 记录误判：哪些应该 same 被判成 complement，哪些反之

## 验收

- [ ] 出现 `support≥2` 且 `sources[].up` 不同的 claim
- [ ] 抽样 20 组跨 UP 判定，人工准确率 ≥ 80%
- [ ] 判定失败案例写进 `docs/DESIGN.md` 的"已知缺口"

## 为什么重要

"三个人都说窗边 45°"和"一个人说了三遍"是完全不同的可信度。做不到这个，
质量分里的"一致性"信号就是假的。
""",
    },
    {
        "title": "[P1] 检索排序接入质量分与 claim 粒度",
        "body": """## 现状

`engine.recall()` 的打分是：字 bigram TF-IDF + 触发句命中 + 手写本体消歧 + 枝级门控 + 前置展开。
质量分 `quality` 目前**只用来给冲突做默认倾向**，没有进入检索排序。

## 要做

1. 最终排序改成：`score × (0.6 + 0.4×掌握度加成) × (0.8 + 0.2×质量)`
2. 支持"只要被 N 个来源确认过的说法"这类过滤（`min_support`）
3. 返回结果里带上 `support`，UI 上显示"3 个来源"

## 验收

- [ ] 同一个 query，高质量来源的 claim 排在前面（人工对比 10 组）
- [ ] `min_support=2` 过滤可用
- [ ] 已掌握（mastery≥80）的 claim 只给一句复习，不占步骤位

## 依赖

依赖 #1（历史 claim 归并）先完成，否则大部分 claim 没有 support 值，排序权重没有意义。
""",
    },
    {
        "title": "[P2] 文章 / PDF 接入统一 claim 模型",
        "body": """## 背景

现在的摄入只支持 B 站视频。但 claim 模型本身与媒介无关——一条 claim 加来源即可，
视频的来源是「时间戳」，文章的来源是「段落/页码」。

## 要做

1. 新增 `pipeline/article.py`：抓正文（或读本地 md/txt/pdf）→ 去噪 → 按语义分段
2. 复用 `llm.analyze()` 的提示词，把"章节"换成"段落"，"时间戳"换成"段落序号 + 页码"
3. `knowledge` 表增加 `locator` 字段（`t=95` 或 `p=12§3`）
4. 阅读器支持文章模式：左侧段落导航，中间正文 + 高亮，右侧 claim

## 验收

- [ ] 至少一篇中文长文（≥3000 字）能拆出章节与 claim
- [ ] PDF 能保留页码
- [ ] 文章和视频的 claim 能合并到同一个 topic 下（跨媒介）

## 备注

PDF 解析优先用 `python-docx`/`pypdf` 之外的最小方案；扫描件不做 OCR（见 #6）。
""",
    },
    {
        "title": "[P2] 关键帧 OCR：让模型也能看见板书和参数表",
        "body": """## 问题

DeepSeek 只读字幕。视频里的板书、软件界面、参数表、前后对比图，模型完全看不到——
这些恰恰是教学内容密度最高的部分。

## 现状

关键帧已经真实抽取（`media.frame_at`），但只用于给人看，没有进入理解链路。

## 要做

1. 接一个本地 OCR（PaddleOCR / RapidOCR 的 ONNX 版，不依赖 torch）
2. 对每章 1–2 张关键帧做 OCR，文本与字幕一起交给 DeepSeek
3. claim 上标注 `evidence: ["subtitle", "frame"]`，区分"他说的"和"屏幕上写的"

## 验收

- [ ] 参数表类画面（如相机档位、滤镜数值）能被 OCR 出 ≥70% 的关键数字
- [ ] 带 OCR 的章节，claim 里出现字幕中不存在的参数
- [ ] 不引入 GPU 依赖，CPU 上单帧 < 2s

## 为什么值得做

现在「视频 → 知识」丢掉了视觉信息，等于把视频当播客在听。
""",
    },
]


def main():
    tk = token()
    if not tk:
        print("没有 token")
        sys.exit(1)
    st, me = call("GET", "/user", tk)
    print("auth:", st, (me or {}).get("login"))

    existing = set()
    st, data = call("GET", f"/repos/{REPO}/issues?state=all&per_page=100", tk)
    if st == 200:
        existing = {i["title"] for i in data}

    created = []
    for spec in ISSUES:
        if spec["title"] in existing:
            print("skip (exists):", spec["title"])
            continue
        st, res = call("POST", f"/repos/{REPO}/issues", tk, spec)
        if st == 201:
            created.append(res["html_url"])
            print("created #%s %s" % (res["number"], spec["title"]))
        else:
            print("FAIL", st, (res or {}).get("message"), spec["title"][:30])
    print("\ncreated:", len(created))
    for u in created:
        print(" ", u)


if __name__ == "__main__":
    main()
