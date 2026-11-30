"""提：事件分析（用知识体系推演影响链）。"""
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


BODY = """## 场景

用户炒期货。今天他看到「巴西主产区遭遇 40 年最严重干旱」，想知道：
这会影响哪些品种、机制是什么、我库里的知识能支撑到哪一步、哪里我不确定。

现在产品只会**检索**（返回相关 claim），不会**推演**（串成一条可检验的因果链）。

## 三轮结构

```
事件 → 命中（内核匹配，不是字面）→ 推演（因果链，每环标依据）→ 结论（品���/方向/置信度/缺口）
```

### 节点必须分四类

| 类型 | 含义 | 回溯到 |
|---|---|---|
| 事实 | 新闻明说的 | 原文 |
| 规律 | 库里已有的 claim | 视频秒数 |
| 推断 | 规律 + 事实推出 | 引用上两条 + 置信度 |
| 缺口 | 推不动的地方 | 显式写"没有 X 数据" |

**硬规则：不允许出现「无出处但像结论」的句子。** 这是这个功能能不能被信任的唯一差别。

### 一条链的形状

```
事实  巴西中南部干旱（甘蔗主产区）
  ↓
规律  「甘蔗需水量大，干旱降低含糖量」← claim，带来源与秒数
  ↓
推断  产区减产 → 全球供给收缩 → 糖价上行压力   置信度 0.55（缺减产幅度）
  ↓
反例  印度出口放松 / 港口库存高企 → 压制涨幅   ← 另一条 claim
  ↓
缺口  ✗ 产区种植面积与单产    ✗ 全球库存消费比
结论  白糖偏多但强度不可量化；玉米联动方向不确定
```

## 要做

1. `POST /api/analyze` { event, focus } → 返回 chains / gaps / confidence
2. 命中用**内核层**（已有 `node.core`），不是关键字
3. 每一环返回 `claimId + 出处 + 秒数`，前端可点开
4. 置信度 = **链路里最弱的一环**，不能取平均
5. 结论区强制显示：不给买卖建议、缺口清单、时效提示

## 验收

- [ ] 输入一条真实农产品新闻，输出至少 1 条完整因果链，每环可回溯
- [ ] 库里没有对应规律时，明确输出「知识库缺 X」，而不是编一条
- [ ] 置信度按最弱环计算（构造一个中间环无依据的案例验证）
- [ ] UI 上不出现任何买卖/点位建议

## 依赖与前置

- 内核层 ✅（14 个节点已有 `core`）
- 通用/特化分层 ❌（#12）
- 用户关注领域画像 ❌（新）
- **语料**：库里目前没有期货/农业内容，这个功能做出来也跑不出真结论。
  需要先灌一批：农产品供需、天气与作物、品种间替代关系。

## 为什么值得做

这是从「知识管理」跨到「决策辅助」的那一步。做成了，产品的价值从"省时间"变成"少犯错"。
但**必须先有语料**，否则就是一个会对空库跑得很好的演示。
"""


def main():
    tk = token()
    st, me = call("GET", "/user", tk)
    print("auth:", st, (me or {}).get("login"))
    title = "[P1] 事件分析：用知识体系推演影响链（期货/极端天气场景）"
    st, data = call("GET", f"/repos/{REPO}/issues?state=all&per_page=100", tk)
    if st == 200 and any(i["title"] == title for i in data):
        print("already exists")
        return
    st, res = call("POST", f"/repos/{REPO}/issues", tk, {"title": title, "body": BODY})
    print(st, res.get("html_url") or res.get("message"))


if __name__ == "__main__":
    main()
