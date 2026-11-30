"""提：对标博主 → 成长路径 → 补基座（防懂哥）。"""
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


TITLE = "[P1] 对标博主 → 成长路径 → 补基座（防「懂哥」）"

BODY = """## 问题

我们现在抽的是 **claim（结论）**，不是能力。结论可以背，能力不能背。

只做「拆 claim + 画树 + 复习」，最终养出的是：

> 能说出「曝光三角」「安全区」「风险回报」，但没拍过一张、没设计过一关的人。

**空中楼阁不是意外，是这套设计的默认终点**——因为输入全是"别人讲的结论"。

## 解法：不从概念开始，从一个真做出来的人开始

### 1. 选对标（挑人，不是挑内容）

- 不要选最火的，选**和目标一致、且能看到成长痕迹**的
- 最好他早期内容还在（能看到从新手到现在的变化）

### 2. 蒸馏 + 时间线

他全部素材 → claim + `pubdate`。时间线是关键，现在 `resources.pubdate` 已经有了。

### 3. 提路径（他真实走过的顺序）

```
2023.03  基础：曝光、构图、机位
2023.09  实战：室内、逆光、抓拍
2024.05  体系：一套自己的出片流程
```

**这不是我们编的学习顺序，是从他内容的时间线推出来的。**

### 4. 提基座（跨视频反复出现的概念）

```
光圈     出现 23 支视频   ← 基座
快门     出现 19 支视频   ← 基座
LUT      出现  3 支视频   ← 技巧，不是基座
「氛围感」 出现 40 次无操作 ← 黑话，过滤掉
```

最后一条很重要：**高频但不可执行的词 = 黑话**，必须和基座区分开，否则系统自己在制造懂哥。

### 5. 比基座

```
基座覆盖率  你 2/6 · 对标 6/6
→ 你在学技巧，他在用基座
```

### 6. 给序列：基座优先

路径里每一步必须是三件套，缺一不可：

| 学什么（基座） | 练什么（任务） | 怎么算过（判据） |
|---|---|---|
| 光圈与景深 | 同场景 f/2.8 与 f/8 各一张 | 能说出背景差异，而不是"感觉不一样" |

**只有第一列 = 懂哥；三列齐全 = 能力。**

## 懂哥指数（可计算）

```
懂哥指数 = 有实践证据的 claim / mastery >= 68 的 claim

> 0.5    在长能力
0.2–0.5  理论多于实践
< 0.2    在收集名词
```

低于 0.2 时，产品应该说：
> 「你最近 30 天存了 42 条，用上了 0 条。这样下去你会变成一个知道很多名词的人。」

## 要做

1. `POST /api/benchmark` { up } → 拉该 UP 全部资源 → 时间线 → 主题迁移 → 基座清单
2. 基座判定：某概念在 ≥30% 的视频里出现，且可执行（有动作/参数），才算法基座；
   高频但无动作的词归为「黑话」单独列
3. `GET /api/mentor/compare?up=xxx` → 基座覆盖率对比 + 缺口排序
4. 生成学习序列：缺口基座 → 对应练习 → 判据（判据必须可验证，不能是"理解"）
5. 懂哥指数进 `/api/mentor`

## 验收

- [ ] 输入一个 UP，能输出他的主题迁移阶段（≥3 段，带年份）
- [ ] 基座清单里能明确区分「基座 / 技巧 / 黑话」三类
- [ ] 能算出「你 vs 对标」的基座覆盖率
- [ ] 生成的路径每一步都带练习和判据，不允许只有"学 X"
- [ ] 懂哥指数能算出来，并在低于 0.2 时给出那句话

## 依赖

- `pubdate` ✅
- 内核层 ✅
- 通用/特化分层（#12）——基座判定会用到
- 人物视图（#8）——对比页可以复用
- **语料**：要跑真结论，需要同一个 UP 的多支视频（现在每个 UP 只有 1–2 支）

## 为什么这条最重要

前 19 条都是让知识"存得下、查得到、用得上"。
这一条决定了产品**会不会把人变成懂哥**——如果会，前面做得再顺也没意义。
"""


def main():
    tk = token()
    st, me = call("GET", "/user", tk)
    print("auth:", st, (me or {}).get("login"))
    st, data = call("GET", f"/repos/{REPO}/issues?state=all&per_page=100", tk)
    if st == 200 and any(i["title"] == TITLE for i in data):
        print("already exists")
        return
    st, res = call("POST", f"/repos/{REPO}/issues", tk, {"title": TITLE, "body": BODY})
    print(st, res.get("html_url") or res.get("message"))


if __name__ == "__main__":
    main()
