"""提：写作+发布、老师形态与进化路线。"""
import json
import os
import subprocess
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
        "title": "[P1] 写作：热点 + 我的视角，输出可追溯的文章并通过 MCP 发布",
        "body": """## 场景

我有写文章的习惯。看到一个热点，我想用自己的知识视角去补充，写一篇**像我**的文章，写完直接发出去。

通用 AI 也能写，但它写的是**模型的公共知识**——读起来是一个"平均博主的观点"。
我们要写的是：**你的知识 + 你的立场 + 能点回去的出处。**

## 大纲生成的四段结构

```
热点事实  →  我的判断（引用我认可且掌握度高的 claim）
         →  别人可能怎么说（库里冲突的另一方）
         →  我的结论（哪些有依据，哪些是猜的）
```

每条观点带角标，能点回原视频的秒数：

```markdown
底砂该不该铺，争论了很多年[1]。
主张铺的人说它能养硝化细菌[2]，主张撤的人说它难清理、会积粪[3]。
我的看法是：看你的鱼密度——密度大就撤，密度小就留[1]。

[1] BV1sy… @02:15  [2] BV1Fs… @01:29  [3] BV1sD… @00:12
```

## 要做

1. `POST /api/compose` { topic/url, platform, length, tone } → 返回 markdown + 引用表
2. 选材：只取 `commitment.agree != "no"` 且 `mastery` 高的 claim 作为"我的观点"
3. 冲突那段必须写——**不写反方观点的文章是在自我说服**
4. 输出纯 Markdown，引用用脚注，脚注里带 `url?t=秒`
5. 发布走 MCP，不由我们直连平台：
   - `obsidian`：写进 vault 目录
   - `公众号 / 知乎 / 小红书`：生成草稿到平台 MCP server，人工确认后发

## 验收

- [ ] 给一条热点链接，能产出 ≥800 字、带 ≥3 条自家引用的文章
- [ ] 每条引用可点击跳回 B 站那一秒
- [ ] 文章里出现"我的观点"和"反方观点"两段
- [ ] 通过 MCP 写进 Obsidian vault，文件名与位置可配
- [ ] 不实现任何平台的自动登录/自动发布，草稿必须人工确认

## 依赖

- claim 出处 ✅
- 立场字段 `commitment.agree` ✅（本轮已实现）
- 通用/特化分层（#12）——文章里"规律 → 例子"的结构更好看
""",
    },
    {
        "title": "[P1] 老师形态：进化路线 L0–L5、诊断、作业、批改",
        "body": """## 核心判断

老师做四件事：**诊断你现在在哪、定下一步学什么、布置一个能做的任务、批改你交回来的东西。**
这四件事全部可以由现有数据算出来，不需要用户自评。

## 进化路线（每级有可计算判据）

| 层 | 名字 | 判据 | 老师动作 |
|---|---|---|---|
| L0 | 收藏者 | 有来源，30 天内检索 = 0 | 逼你查一次 |
| L1 | 查阅者 | 查过，深层 claim 占比 < 10% | 给主干清单让你复述 |
| L2 | 结构化 | ≥3 个 topic 有主干分组 | 布置跨场景任务 |
| L3 | 迁移者 | ≥1 条内核在 2 个场景用过 | 给热点逼你写 |
| L4 | 输出者 | ≥1 篇自己视角的文章，引用 ≥3 条 | 让你对比博主，指出差异 |
| L5 | 教练 | 裁决过冲突 / 补充过别人的知识 | 退到辅助位 |

## 三张诊断表

1. **主干缺口**：每根主干下 claim 数与掌握度（空白的直接标 ❌）
2. **背答案检测**（依赖 #12）：特化 37 条 vs 通用 3 条 → "你在背答案"
3. **半衰期**：6 个月前 70% 掌握，现在 41% → "你学的构图正在忘"

## 作业规则

1. 一次只给**一个**
2. 来自**用户绑定的真实场景**，不是题库
3. **可判定**：做完能说过了/没过

示例：
> 任务：下次值班前，写下要通知的四件事。
> 判据：四条齐全 = 通过；缺哪条，复习哪条。

## 批改

输入：一段文字 / 照片描述 / 操作记录
打分维度：完整性（该说的说了几条）、准确性（有没有硬伤）、迁移性（有没有用上通用层）
输出**不给分数**，只说差在哪：
> 「四条你写对三条，漏了『没接通怎么办』——正是你上次判『忘了』的那条。」

## 要做

1. `engine.level_of_state(state)` → L0–L5 + 判据明细
2. `GET /api/mentor` → 诊断三表 + 当前层 + 下一步建议
3. `POST /api/assignment` → 生成一个作业；`POST /api/assignment/submit` → 批改
4. UI：一个新的「老师」视图，第一屏就是"你现在 L1 · 下一步该做的事"

## 验收

- [ ] 现有库能算出层数与判据（当前应落在 L1 或 L2）
- [ ] 诊断能指出至少一个具体缺口（如"闪光灯只有 2 条"）
- [ ] 作业必须来自用户绑定过的场景，否则不生成
- [ ] 批改输出不含分数，只含"差在哪一条"
- [ ] 不出现排名、等级体系、社交比较

## 为什么重要

前 17 个 issue 都是"让知识能存、能查、能用"。
这一个决定产品**能不能长期留住人**——用户不知道自己下一步该干什么，就会在两周后离开。
""",
    },
]


def main():
    tk = token()
    st, me = call("GET", "/user", tk)
    print("auth:", st, (me or {}).get("login"))
    st, data = call("GET", f"/repos/{REPO}/issues?state=all&per_page=100", tk)
    existing = {i["title"] for i in (data or [])} if st == 200 else set()
    for spec in ISSUES:
        if spec["title"] in existing:
            print("skip:", spec["title"][:36])
            continue
        st, res = call("POST", f"/repos/{REPO}/issues", tk, spec)
        print(st, res.get("html_url") or res.get("message"))


if __name__ == "__main__":
    main()
