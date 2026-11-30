"""补提：通用底层 vs 特化场景，以及本轮几个功能的后续需求。"""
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
        "title": "[P1] 区分通用底层知识与特化场景知识",
        "body": """## 洞察

知识有两层，混在一起会毁掉压缩和检索：

| 层 | 例子 | 特点 |
|---|---|---|
| **通用底层** | 摄影的光圈/快门/感光度关系；化妆的脸型与骨相；做菜的青菜含水多要大火快炒 | 数量少、跨场景复用、值得深学 |
| **特化场景** | 湖边逆光；圆脸日系妆；炒西蓝花 | 数量多、绑定具体条件、查了就用 |

**特化 = 通用 × 场景约束。**一个「湖边逆光」不是新知识，是「逆光的曝光补偿」+「水面反射」+「蓝调时刻」三个通用层的组合。

## 现在的问题

1. **压缩压不动**：30 条「湖边/山顶/海边逆光」各自成节点，其实共享同一条通用层
2. **检索给不出教学**：问「湖边逆光怎么拍」，现在只会返回场景技巧，不会先讲曝光三角——**等于给答案不给方法**
3. **缺口判断失真**：收藏了 30 条场景技巧、通用层只有 2 条，系统看不出「你在背答案」

## 数据模型

```json
{
  "level": "foundation | scenario",
  "uses": ["c_xxx", "c_yyy"],   // 特化必须挂在通用层上
  "sceneTags": ["湖边", "逆光", "黄昏"]   // 仅 scenario 有
}
```

抽取时由 DeepSeek 判定 level；若判为 scenario，必须列出它依赖的 foundation claim。

## 检索策略

场景问句 → 取命中场景的 claim → **补齐它依赖、且用户掌握度低的 foundation** → 按「底层规律 → 场景参数」顺序出答案。

## 验收

- [ ] 摄影/化妆/做菜三个域各抽 5 条，foundation / scenario 判定人工准确率 ≥ 80%
- [ ] 问「湖边逆光怎么拍」时，答案先给曝光三角再给湖边参数
- [ ] 某个 foundation 下有 ≥3 个 scenario 时，UI 显示「这条是 N 个场景的共同底层」
- [ ] foundation 掌握度 < 40 且用户频繁查 scenario 时，提示「你在背答案」

## 为什么价值最大

这一层分出来，压缩率、检索质量、缺口判断会同时变好。是我们目前最缺的一块结构。
""",
    },
    {
        "title": "[P1] 主动推送与「今天该复习」入口",
        "body": """## 现状

艾宾浩斯复习已经能算（`engine.due_reminders`），但只在**打开知识树时**显示一条横幅。
用户不回来就看不到，等于没有推送。

## 要做

1. **首页第一屏**：今天的复习卡（区分「马上用得上」/「想知道」），点记得/忘了直接处理
2. **每日一次提醒**：可选。本地运行时用系统通知（Windows Toast / macOS 通知），不做云端推送
3. **周报**：本周新增、复习了哪些、有哪些在降温

## 验收

- [ ] 打开应用第一眼就能看到到期条目，不用点任何东西
- [ ] 处理完（记得/忘了）横幅立即消失、进度正确推进
- [ ] 全部处理完显示一句「今天没有要复习的」
- [ ] 可选开关：不想被提醒的人可以关掉

## 依赖

`/api/reminders`、`/api/review` 已经可用，缺的是 UI 位置和系统通知。
""",
    },
    {
        "title": "[P1] 摄入时顺手复习：贴新链接时提示旧知识",
        "body": """## 洞察

用户回来**存东西**的时刻，是他最愿意看一眼旧知识的时刻——因为新内容往往和旧的有关。

比"每天定时推送"更自然。

## 要做

1. 摄入完成后，在结果卡下面加一条：**「顺便，这 3 条该复习了」**
2. 优先选**与本次视频同枝/同主干**的到期条目（相关性最高）
3. 每条给「记得 / 忘了」两个按钮，处理完不影响主流程
4. 没有到期条目就静默，不硬凑

## 验收

- [ ] 摄入完成页出现到期复习（若同枝有到期条目）
- [ ] 点击记得/忘了后，进度推进且不打断阅读
- [ ] 同枝没有到期条目时，退回全库到期条目（最多 2 条）
- [ ] 全库都没有到期条目时，不显示这一块
""",
    },
    {
        "title": "[P2] 体系 / 主干落库并进入检索",
        "body": """## 现状

「体系 → 主干 → claim」已经能生成，但**只存在于离线脚本**：
`tools/system_map.py` 生成一张 HTML（`docs/system-demo.html`），数据没落库。

实测《游戏关卡设计》9 条 claim → 4 根主干（无文字引导 / 难度与节奏 / 生成与可达性 / 关卡数据架构），
效果是好的，但没有进产品。

## 要做

1. `node.system` / `node.trunks[]` 落库；再抽一次时覆盖
2. 检索：问场景 → 先命中主干 → 展开该主干下的整组 claim（解决"检索是碎的"）
3. 缺口：某根主干 claim 数少或掌握度低 → 提示"这块你只摸到皮毛"
4. 阅读器：章节列表按主干分组，而不是按时间

## 验收

- [ ] 任意一个 topic 能看到它的主干分组
- [ ] 提问能返回「整根主干」而不是零散几条
- [ ] 主干级缺口提示可用
- [ ] 主干名称人工可读（不能出现「那么接下来」这种）

## 备注

主干数量控制在 2–4 根；超过 4 根说明主题太大，应该先拆 topic。
""",
    },
    {
        "title": "[P2] 枝名生成收紧：别再出现「AI」「三点」这种名字",
        "body": """## 现象

自动建枝时用的是「tname 或最高频关键词」，实际生成了两个糟糕的枝名：

- 一条职场视频 → 枝名「三点」
- 一条游戏关卡设计视频 → 枝名「AI」

都改成手工重命名了，但下次还会发生。

## 要做

1. 候选名按优先级：B 站 tname → 视频标题里的名词短语 → 本章 claim 的高频名词
2. 黑名单：纯数字、单位词、通用词（AI / 方法 / 技巧 / 教程 / 分享）
3. 候选名长度 2–8 字，且不能是「那么/这个/我们」开头
4. 建枝后在同一批事件里记一条，方便人工发现并改名

## 验收

- [ ] 连续摄入 5 条不同类型的视频，没有出现需要手工改名的枝
- [ ] 重名时自动合并到已有枝，而不是新建
- [ ] 事件流里能看出「新建了枝 X，因为标题里出现了 Y」
""",
    },
]


def main():
    tk = token()
    st, me = call("GET", "/user", tk)
    print("auth:", st, (me or {}).get("login"))
    st, data = call("GET", f"/repos/{REPO}/issues?state=all&per_page=100", tk)
    existing = {i["title"] for i in (data or [])} if st == 200 else set()
    new = 0
    for spec in ISSUES:
        if spec["title"] in existing:
            print("skip:", spec["title"][:36])
            continue
        st, res = call("POST", f"/repos/{REPO}/issues", tk, spec)
        if st == 201:
            new += 1
            print("created #%s %s" % (res["number"], spec["title"][:44]))
        else:
            print("FAIL", st, (res or {}).get("message"))
    print("new:", new)


if __name__ == "__main__":
    main()
