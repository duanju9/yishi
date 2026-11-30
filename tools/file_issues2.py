"""补提本轮新增的需求（人物视图、时间轴、证据类型、平台适配层、导出 Markdown）。"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPO = "duanju9/yishi"
API = "https://api.github.com"


def token():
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
        "title": "[P0] 导出 Markdown：让 claim 能落进 Obsidian",
        "body": """## 为什么这是 P0

我们不做笔记软件，也不该把知识锁在 SQLite 里。Obsidian 生态（obsidian-skills 55k★、
obsidian-wiki 3.8k★）已经把"人维护的 Markdown 库"做得很好，我们缺的是**从 claim 到 Markdown 的那一步**。

做完这个，弈识就从"一个独立的东西"变成"一个进料口"。

## 目标格式

每个 topic 一个 `.md`：

```markdown
# 铺底沙种植物养鱼法

> 靠底沙硝化细菌和植物根系分解有害物质，鱼少即可平衡。

## 说法
- 底沙中能培养大量硝化细菌，推荐火山石加水草泥再加点溪流沙。 ^c-a073
  - 来源：[古法养鱼开缸教程（七）](https://www.bilibili.com/video/BV1Fs4y1i7qN?t=1) · 圣光高照 · 01:29
- 种植大量植物，利用植物根系吸收有害物质。 ^c-6bb3
  - 来源：[同视频](…?t=41) · 01:29

## 冲突
- ⚠ 与 [[底砂难清理全扔掉]] 冲突：一个要捞出底砂，一个推荐铺底砂
  - [马达养了走地鱼](…?t=0) 说：底砂难清理时可全部捞出，改用石板铺满缸底。
```

## 要做

1. `tools/export_vault.py --out ./vault`：生成目录结构 + 每个 topic 一个 md
2. claim 用块引用 `^c-xxxx`，来源写 markdown 链接带 `?t=` 秒数
3. 冲突写成一段显式文字 + 双方链接
4. topic 之间用 `[[双链]]`，与 `state.links` 对齐
5. 生成一个 `index.md`，列出所有枝与 topic

## 验收

- [ ] 导出的目录能直接拖进 Obsidian，双链可点、块引用可跳
- [ ] 每个 topic 文件里 claim 数、来源数与库里一致
- [ ] 冲突条目在两边都出现（不是单向）
- [ ] 重复导出结果稳定（幂等），不产生无意义 diff
""",
    },
    {
        "title": "[P1] 人物视图：把「倒推一个人的知识树」做成产品功能",
        "body": """## 现在的状态

`tools/persona_report.py` 已经能按 UP 聚合 claim，生成一页对比 HTML
（样例：`docs/persona-demo.html`，豚哥爱养鱼 vs 马达养了走地鱼，含真实冲突）。

但它是**离线脚本**，不在产品里。

## 要做

1. `GET /api/persona?branch=<bid>` → 按 UP 聚合：claim 数、主题覆盖、结论密度、参数密度、平均质量
2. `GET /api/persona/compare?branch=<bid>&a=<up1>&b=<up2>` → 两个人的差异 + 冲突对 + 互相的盲区
3. 前端「人物」页：列表 + 选中两人并排对比
4. 措辞规则：只报"没覆盖"，**不许出现"他不会"**

## 验收

- [ ] 任意枝下能看到该枝所有 UP 的树
- [ ] 选两个 UP 能出对比页，含「盲区」与「对撞点」
- [ ] 盲区的定义写进 UI 说明（"这两支视频的覆盖差，不代表这个人的全部"）
- [ ] 样本量 < 3 支时给出"样本不足"提示

## 依赖

issue #2（topic 聚合）做完之后，盲区的粒度才有意义。
""",
    },
    {
        "title": "[P2] 时间轴：同一个人的认知变化",
        "body": """## 洞察

同一个人两年前说 A、今年说 B，这本身是最有价值的信息之一——比"他讲了什么"更值钱。

我们已经存了 `pubdate`（视频发布时间）和 `lastUsed`，缺的是把它用起来。

## 要做

1. claim 上记录 `spokenAt`（来源视频的 pubdate）
2. 同一 topic 下按时间排序：`2024-03 说 A → 2025-11 说 B`
3. 若 A 与 B 冲突，标成 `evolved`（认知演进），而不是 `conflict`（观点对立）
4. 人物页加一条时间轴视图

## 验收

- [ ] 同一 UP 在不同年份的相反说法，被标成「演进」而不是「冲突」
- [ ] 时间轴按年/月分组，能看出立场变化
- [ ] 跨 UP 的冲突仍然是 conflict（那是两个人的分歧）

## 为什么不是现在

需要同一个 UP 跨年份的语料，目前只有 3 支视频，验证不了。
""",
    },
    {
        "title": "[P2] 证据类型：区分「给案例」「给数据」「只给结论」",
        "body": """## 问题

两条 claim 可能都是对的，但一条有案例支撑、一条只有断言。现在它们在库里长得一样。

## 要做

claim 增加 `evidence` 字段（多选）：

- `case`：讲了具体案例/场景（"我在 XX 店拍的时候…"）
- `data`：给了数字/参数（"f/2.8、1.5 米、3 天"）
- `quote`：引用了别人的说法
- `assert`：只有断言

由 DeepSeek 在抽 claim 时一起标注，规则做兜底（数字 → data）。

## 用到哪

- 检索排序：有案例/数据的 claim 权重更高
- 人物分析：一个人是"讲道理型"还是"给方法型"
- 冲突裁决：默认倾向证据更强的一方

## 验收

- [ ] 抽样 30 条 claim，标注准确率 ≥ 80%
- [ ] 检索结果里能显示证据类型
- [ ] 冲突块的"默认倾向"改成按证据强度算，而不是按质量分
""",
    },
    {
        "title": "[P1] 平台适配层：多平台不是并列的加法",
        "body": """## 背景

目标平台：B 站（已接）、小红书、公众号、视频号、抖音、X、GitHub。

它们不是同一类东西：

| 类型 | 平台 | 产物形态 | 定位方式 |
|---|---|---|---|
| 视频 | B 站 / 视频号 / 抖音 | 字幕 + 关键帧 | 秒数 |
| 图文 | 小红书 | 图片 OCR + 正文 | 图序 + 段号 |
| 长文 | 公众号 | 正文分段 | 段落号 |
| 短文本 | X | 推文即章节 | 推文序号 |
| 代码/文档 | GitHub | README / issue | 文件路径 + 行 |

## 要做

1. 抽出 `Source` 抽象：`fetch() → [{segments:[{locator, text, media}]}]`
2. `locator` 统一成一种可跳转的字符串（`?t=95`、`#p=12`、`#L40`）
3. 每个平台一个 adapter，只负责"拿到正文并切段"，理解层完全复用
4. 先做公众号（正文抽取最容易、合规风险最低）

## 验收

- [ ] 新增一个平台的 adapter 不需要改 `run.py`
- [ ] 文章类 claim 带 `#p=12` 定位，点开能回到原文那一段
- [ ] 同一 topic 下可以同时挂视频来源和文章来源

## 备注

小红书反爬最强，登录态敏感，**不碰 Cookie** 这条底线要守住；抓不到就说抓不到。
""",
    },
]


def main():
    tk = token()
    st, me = call("GET", "/user", tk)
    print("auth:", st, (me or {}).get("login"))
    st, data = call("GET", f"/repos/{REPO}/issues?state=all&per_page=100", tk)
    existing = {i["title"] for i in (data or [])} if st == 200 else set()
    created = []
    for spec in ISSUES:
        if spec["title"] in existing:
            print("skip:", spec["title"][:40])
            continue
        st, res = call("POST", f"/repos/{REPO}/issues", tk, spec)
        if st == 201:
            created.append((res["number"], res["html_url"]))
            print("created #%s %s" % (res["number"], spec["title"][:44]))
        else:
            print("FAIL", st, (res or {}).get("message"))
    print("\nnew issues:", len(created))


if __name__ == "__main__":
    main()
