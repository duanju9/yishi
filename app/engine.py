"""知枝 · engine

A personal knowledge tree for everything you saved but never re-opened.

Core ideas implemented here:
  1. compression   -- many videos collapse into one knowledge node
  2. recall        -- a real-life scenario retrieves an ordered action path
  3. sinking       -- knowledge you have used sinks into a trunk layer
  4. self-report   -- an adaptive assessment seeds the tree and stays honest
  5. health        -- diagnostics over the saved backlog (what to delete)

No third-party dependencies. Pure stdlib so it runs anywhere Python runs.
"""

from __future__ import annotations

import glob
import hashlib
import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

from constants import (MASTERY_DEEP, MASTERY_MID, MASTERY_REVIEWED,
                       MASTERY_SUNK, STALE_DAYS, STALE_MIN_MASTERY)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
STATE_PATH = os.path.join(DATA, "state.json")
CACHE_DIR = os.path.join(DATA, "cache")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36"

# ---------------------------------------------------------------- text utils

STOP = {
    "怎么", "如何", "什么", "可以", "这个", "那个", "一个", "我们", "你们", "他们",
    "就是", "但是", "因为", "所以", "如果", "然后", "现在", "时候", "自己", "没有",
    "不是", "还是", "已经", "需要", "想要", "我想", "能不", "不能", "一下", "这样",
    "那种", "这种", "感觉", "东西", "问题", "真的", "非常", "比较", "还有", "或者",
}

PUNCT = re.compile(r"[\s\u3000·•\.\,\!\?\;\:\'\"“”‘’（）\(\)\[\]【】《》〈〉—\-_/\\|@#￥\$%\^&\*\+=\{\}~`<>]+")

# Small hand-written ontology. It does the one thing n-grams cannot:
# tell "晚上拍人" apart from "窗边拍人" before ranking.
CONCEPTS = [
    (re.compile(r"(晚上|夜里|夜景|夜间|霓虹|路灯|天黑|夜拍)"),
     {"夜景", "蓝调时刻", "手机夜景", "城市灯光", "慢门"}, {"窗边", "自然光"}),
    (re.compile(r"(咖啡店|探店|室内|窗边|屋里|餐厅|民宿)"),
     {"咖啡店", "探店", "窗边", "室内人像", "氛围感", "探店穿搭"}, set()),
    (re.compile(r"(逆光|背光|太阳|日落|夕阳|黄昏)"),
     {"逆光", "补光", "黄金时刻", "轮廓光"}, set()),
    (re.compile(r"手机"), {"手机摄影", "手机修图"}, set()),
    (re.compile(r"(构图|取景|画面感|背景|干净)"),
     {"构图", "三分法", "引导线", "前景", "留白", "视觉重心", "背景虚化"}, set()),
    (re.compile(r"(显瘦|显高|腿长|个子|胖)"), {"显瘦", "显高", "姿势", "机位"}, set()),
    (re.compile(r"(旅行|旅游|出游|旅拍|海边|自驾)"),
     {"旅行", "旅拍", "黄金时刻", "路线", "旅行穿搭"}, set()),
    (re.compile(r"(vlog|剪辑|剪一个|剪片|视频|片子|配乐|卡点|字幕|封面)"),
     {"剪辑流程", "卡点", "配乐", "字幕", "封面", "粗剪", "自动踩点"}, set()),
    (re.compile(r"(糊|导出|清晰|画质|压缩|码率|上传)"),
     {"导出", "码率", "分辨率", "压缩"}, set()),
    (re.compile(r"(调色|修图|颜色|色调|滤镜|白平衡)"),
     {"调色", "白平衡", "HSL", "肤色", "示波器", "LUT"}, set()),
    (re.compile(r"(效率|专注|时间|拖延|番茄|笔记|大纲|素材管理)"),
     {"效率", "专注", "时间管理", "深度工作", "原子笔记", "大纲", "素材管理"}, set()),
    (re.compile(r"(腰疼|久坐|睡|失眠|跑步|眼睛|眼疲劳|累|疲劳|状态|精力)"),
     {"久坐", "腰疼", "睡眠", "失眠", "跑步", "护眼", "眼疲劳", "精力", "下午犯困"}, set()),
    (re.compile(r"(养鱼|开缸|鱼缸|水族|硝化|滤材|水草|底沙|古法)"),
     {"养鱼", "开缸", "古法养鱼", "鱼缸", "水质", "硝化系统", "底沙", "水草", "滤材"}, set()),
]


def concept_adjust(query: str, node: dict) -> float:
    q = norm(query)
    kws = {k.lower() for k in (node.get("keywords") or [])}
    bonus = 0.0
    for pat, boost, penalty in CONCEPTS:
        if not pat.search(q):
            continue
        if kws & boost:
            bonus += 0.16
        if penalty and kws & penalty:
            bonus -= 0.15
    return max(-0.32, min(0.44, bonus))


def zh_only(text: str) -> str:
    """Keep CJK + latin words, drop punctuation and stopword bigrams later."""
    return PUNCT.sub(" ", text or "")


def bigrams(text: str):
    s = zh_only(text).replace(" ", "")
    grams = []
    for i in range(len(s) - 1):
        g = s[i:i + 2]
        if g.strip() and not g.isdigit():
            grams.append(g)
    return grams


def norm(text: str) -> str:
    return re.sub(r"\s+", "", (text or "").lower())


def clip(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    return text if len(text) <= n else text[: n - 1] + "…"


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def today() -> str:
    return time.strftime("%Y-%m-%d")


def days_since(day: str | None) -> int:
    if not day:
        return 999
    try:
        t = time.mktime(time.strptime(day[:10], "%Y-%m-%d"))
    except ValueError:
        return 999
    return max(0, int((time.time() - t) / 86400))


# ---------------------------------------------------------------- state i/o

DEMO_SEED_ENV = "YISHI_LOAD_DEMO_SEED"


def _read_seed_files() -> dict:
    """只读地合并所有 seed_*.json；不决定是否使用它们。"""
    merged = {"branches": [], "nodes": [], "links": []}
    for path in sorted(glob.glob(os.path.join(DATA, "seed_*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                blob = json.load(fh)
        except Exception:
            continue
        for key in ("branches", "nodes", "links"):
            merged[key].extend(blob.get(key) or [])
    return merged


def _seed_node_ids() -> set[str]:
    """种子节点 id 集合，用来把历史库里混进来的种子节点标成 demo。"""
    try:
        return {str(n["id"]) for n in _read_seed_files()["nodes"] if n.get("id")}
    except Exception:
        return set()


def _load_seed_files() -> dict:
    """示例数据默认不加载。

    2026-12-01 审计 P0-2：原来无条件加载 seed_*.json，41 个节点带着
    mastery/usedCount/lastUsed 直接进树，用户第一次打开就"拥有"别人的经历。
    现在必须显式 YISHI_LOAD_DEMO_SEED=1 才加载，且加载时抹掉个人行为记录。
    """
    if os.environ.get(DEMO_SEED_ENV) != "1":
        return {"branches": [], "nodes": [], "links": []}
    seed = _read_seed_files()
    for n in seed["nodes"]:
        n["usedCount"] = 0
        n["lastUsed"] = None
        n["demo"] = True
    return seed


def _mark_demo(state: dict) -> dict:
    """给已存在的树里属于种子的节点打 demo 标记。

    不删除、不改掌握度：先让它们在数据上可区分，呈现层（T05）再决定怎么显示。
    """
    ids = _seed_node_ids()
    if not ids:
        return state
    for n in state.get("nodes") or []:
        if str(n.get("id")) in ids:
            n["demo"] = True
    return state



def default_profile() -> dict:
    return {
        "name": "你",
        "evalRounds": 0,
        "evalAnswers": [],
        "dimensions": [
            {"key": "visual", "name": "视觉审美", "score": 0.62},
            {"key": "craft", "name": "动手操作", "score": 0.48},
            {"key": "system", "name": "工具系统", "score": 0.55},
            {"key": "express", "name": "表达输出", "score": 0.37},
            {"key": "body", "name": "身体状态", "score": 0.41},
            {"key": "taste", "name": "风格判断", "score": 0.52},
        ],
        "habits": {"collects": 0, "opened": 0, "used": 0, "sunk": 0},
    }


BRANCH_ORDER = ["b_photo", "b_portrait", "b_frame", "b_grade", "b_edit", "b_style", "b_work", "b_body", "b_inbox"]


def build_initial() -> dict:
    seed = _load_seed_files()
    if not any(b.get("id") == "b_inbox" for b in seed["branches"]):
        seed["branches"].append({
            "id": "b_inbox", "name": "待分类", "icon": "◌", "color": "#6b7280", "mastery": 20,
            "desc": "还没找到它在树上的位置。放着也不会丢，等你用的时候再归位。",
        })
    nodes = []
    for n in seed["nodes"]:
        n.setdefault("moves", [])
        n.setdefault("keywords", [])
        n.setdefault("triggers", [])
        n.setdefault("prereq", [])
        n.setdefault("sources", [])
        n.setdefault("usedCount", 0)
        n.setdefault("lastUsed", None)
        n["mastery"] = int(n.get("mastery") or 0)
        nodes.append(n)
    # branches inherit a mastery + a vocabulary from the nodes they hold
    for b in seed["branches"]:
        kids = [n for n in nodes if n.get("branch") == b["id"]]
        if "mastery" not in b:
            b["mastery"] = int(round(sum(k["mastery"] for k in kids) / len(kids))) if kids else 30
        vocab = []
        for k in kids:
            vocab.extend(k.get("keywords") or [])
        b["tags"] = list(dict.fromkeys(vocab))[:14]
    seed["branches"].sort(key=lambda b: (
        BRANCH_ORDER.index(b["id"]) if b["id"] in BRANCH_ORDER else 99, b.get("name") or ""))
    state = {
        "version": 3,
        "created": now_iso(),
        "profile": default_profile(),
        "branches": seed["branches"],
        "nodes": nodes,
        "links": seed["links"],
        "events": [],
    }
    recount(state)
    for n in state["nodes"]:
        n["layer"] = layer_of(n["mastery"])
        if n["mastery"] < 50:
            # never actually used -- this is the whole point of the product
            n["usedCount"] = 0
            n["lastUsed"] = None
    return state


def load_state() -> dict:
    try:
        import store
        st = store.get_kv("state")
        if st and st.get("nodes"):
            return _mark_demo(st)
    except Exception:
        pass
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, encoding="utf-8") as fh:
                state = json.load(fh)
            if state.get("nodes"):
                return _mark_demo(state)
        except Exception:
            pass
    state = build_initial()
    save_state(state)
    return state


def save_state(state: dict) -> None:
    try:
        import store
        store.set_kv("state", state)
        return
    except Exception:
        pass
    os.makedirs(DATA, exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_PATH)


def recount(state: dict) -> None:
    sources = sum(len(n.get("sources") or []) for n in state["nodes"])
    used = sum(1 for n in state["nodes"] if n.get("usedCount"))
    sunk = sum(1 for n in state["nodes"] if n.get("mastery", 0) >= MASTERY_SUNK)
    habits = state["profile"]["habits"]
    habits["collects"] = sources
    habits["opened"] = int(sources * 0.31) + 4
    habits["used"] = used
    habits["sunk"] = sunk


def layer_of(mastery: int) -> str:
    if mastery >= MASTERY_DEEP:
        return "deep"
    if mastery >= MASTERY_MID:
        return "mid"
    return "surface"


# ---------------------------------------------------------------- retrieval

class Index:
    """Char-bigram TF-IDF over knowledge nodes. Rebuilt lazily."""

    def __init__(self, state: dict):
        self.state = state
        self.nodes = [n for n in state["nodes"] if n.get("branch") != "b_inbox"]
        self.docs = {}
        df = Counter()
        for n in self.nodes:
            text = " ".join([
                n.get("title", "") * 2,
                " ".join(n.get("keywords") or []) * 2,
                " ".join(n.get("triggers") or []) * 2,
                n.get("essence", ""),
                " ".join(m.get("t", "") for m in n.get("moves") or []),
                # 内核与可迁移场景也进索引：这让「跨领域提问」能命中
                n.get("core", "") * 3,
                " ".join(n.get("transfers") or []) * 2,
                branch_name(state, n.get("branch")),
            ])
            grams = [g for g in bigrams(text) if g not in STOP]
            tf = Counter(grams)
            self.docs[n["id"]] = tf
            for g in tf:
                df[g] += 1
        total = max(1, len(self.nodes))
        self.idf = {g: math.log(1 + total / (1 + c)) for g, c in df.items()}

    def vector(self, tf: Counter) -> dict:
        vec = {g: (1 + math.log(c)) * self.idf.get(g, 0.0) for g, c in tf.items()}
        return {g: v for g, v in vec.items() if v > 0}

    def score(self, query: str) -> list[tuple[dict, float]]:
        q = [g for g in bigrams(query) if g not in STOP]
        if not q:
            return []
        qt = Counter(q)
        qv = self.vector(qt)
        qnorm = math.sqrt(sum(v * v for v in qv.values())) or 1.0
        ql = norm(query)
        out = []
        for n in self.nodes:
            dv = self.vector(self.docs[n["id"]])
            if not dv:
                continue
            dnorm = math.sqrt(sum(v * v for v in dv.values())) or 1.0
            dot = 0.0
            for g, v in qv.items():
                dv_g = dv.get(g)
                if dv_g:
                    dot += v * dv_g
            sim = dot / (qnorm * dnorm)
            # explicit keyword / trigger hits are worth more than n-gram luck
            hit = 0.0
            for kw in n.get("keywords") or []:
                if kw and kw in ql:
                    hit += 0.055
            for tr in n.get("triggers") or []:
                if tr and len(tr) >= 4 and (tr in ql or ql in tr):
                    hit += 0.12
            if n.get("title") and len(n["title"]) >= 4 and n["title"][:6] in ql:
                hit += 0.06
            total = sim * 2.6 + min(hit, 0.45) + concept_adjust(query, n)
            if total > 0.02:
                out.append((n, round(total, 4)))
        out.sort(key=lambda x: -x[1])
        return out


def branch_name(state: dict, bid: str) -> str:
    for b in state["branches"]:
        if b["id"] == bid:
            return b["name"]
    return "待分类"


def branch_by_id(state: dict, bid: str) -> dict:
    for b in state["branches"]:
        if b["id"] == bid:
            return b
    return {"id": bid, "name": "未分类", "color": "#8b93a7", "icon": "·"}


def pick_sources(node: dict, limit: int = 2) -> list[dict]:
    srcs = sorted(node.get("sources") or [], key=lambda s: -(s.get("duration") or 0))
    return srcs[:limit]


def best_timestamp(node: dict, query: str) -> dict | None:
    """Pick the timestamp that most likely covers what the user asked."""
    cands = []
    for s in node.get("sources") or []:
        for t in s.get("ts") or []:
            cands.append((s, t))
    if not cands:
        return None
    q = norm(query)
    scored = []
    for s, t in cands:
        label = norm(t.get("label", ""))
        score = sum(1 for g in bigrams(label) if g in q)
        scored.append((score + (0.4 if label and label in q else 0), s, t))
    scored.sort(key=lambda x: -x[0])
    best = scored[0]
    s, t = best[1], best[2]
    return {"title": s.get("title"), "up": s.get("up"), "url": s.get("url"),
            "t": t.get("t", 0), "label": t.get("label", "")}


def timestamp_url(url: str, t: int) -> str:
    """把秒数写进 URL；已有 t= 参数时替换而不是追加。

    2026-12-01 H3 验证发现：来源 url 本身带 t=0，再追加会得到 &t=0&t=53，
    B 站只认第一个 t，点开永远停在 0 秒。
    """
    if not url:
        return url
    url = re.sub(r"([?&])t=\d+", r"\1", url).rstrip("?&")
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}t={int(t)}"


# ---------------------------------------------------------------- recall

def _source_label(src: dict | None, node_src: dict | None) -> str:
    """一条来源该显示什么标题。

    2026-12-01 QA r2 #6：`title` 取的是节点时间戳的标题（视频 1），而 `up/url`
    取 claim 级来源（视频 2），同一条召回里混了两个视频。标题必须和 url 同源；
    拿不到标题就退成 BV 号，宁可少信息也不张冠李戴。
    """
    src = src or {}
    node_src = node_src or {}
    if src.get("title"):
        return src["title"]
    url = src.get("url") or ""
    if url and url == (node_src.get("url") or ""):
        return node_src.get("title") or ""
    m = re.search(r"(BV[0-9A-Za-z]+)", url)
    if m:
        page = re.search(r"[?&]p=(\d+)", url)
        return m.group(1) + (f" · P{page.group(1)}" if page else "")
    return node_src.get("title") or ""


def recall(state: dict, query: str) -> dict:
    query = (query or "").strip()
    idx = Index(state)
    ranked = idx.score(query)
    if not ranked:
        return {"query": query, "empty": True, "intent": None, "steps": [],
                "gaps": [], "links": [], "stats": {}}

    top = ranked[0][1]

    # --- intent = branch with the most textual evidence, and stay inside it
    votes = defaultdict(float)
    for n, s in ranked[:8]:
        votes[n.get("branch")] += s
    top_vote = max(votes.values()) if votes else 0
    keep_branches = {b for b, v in votes.items() if v >= 0.42 * top_vote}
    bid = max(votes, key=votes.get)
    bmeta = branch_by_id(state, bid)
    conf = min(0.97, votes[bid] / (sum(votes.values()) or 1) + 0.3)

    keep = []
    per_branch = defaultdict(int)
    for n, s in ranked:
        if s < max(0.10, top * 0.36):
            break
        if n.get("branch") not in keep_branches:
            continue
        if per_branch[n.get("branch")] >= 2:
            continue
        per_branch[n.get("branch")] += 1
        keep.append((n, s))
        if len(keep) >= 5:
            break

    # --- prereq expansion: a path is not useful if its foundation is missing
    byid = {n["id"]: n for n in state["nodes"]}
    path_ids, extras = [], 0

    def add(nid, depth=0):
        nonlocal extras
        if nid in path_ids or nid not in byid:
            return
        node = byid[nid]
        if depth == 0 or (node.get("mastery", 0) < 55 and extras < 2):
            for p in node.get("prereq") or []:
                pn = byid.get(p)
                if p not in path_ids and pn and pn.get("mastery", 0) < 55 and extras < 2:
                    extras += 1
                    add(p, depth + 1)
        path_ids.append(nid)

    for n, _ in keep:
        add(n["id"])

    chosen = [byid[i] for i in path_ids if i in byid]

    # --- steps
    steps = []
    budgets = [2, 2, 2, 1, 1, 1, 1, 1]
    seen_moves = []
    for i, n in enumerate(chosen):
        if len(steps) >= 8:
            break
        moves = n.get("moves") or []
        q = norm(query)
        scored = []
        for m in moves:
            sc = sum(1 for g in bigrams(m.get("t", "")) if g in q)
            scored.append((sc - hash(m.get("t", "")) % 7 / 100.0, m))
        scored.sort(key=lambda x: -x[0])
        is_foundation = any(
            n["id"] in (byid[x].get("prereq") or [])
            for x in path_ids if x in byid and x != n["id"]
        )
        budget = budgets[i] if i < len(budgets) else 1
        if n.get("mastery", 0) >= MASTERY_REVIEWED or is_foundation:
            budget = min(budget, 1)
        picks = []
        weak_foundation = is_foundation and (not scored or scored[0][0] <= 0.01)
        if weak_foundation:
            picks = [{"t": clip(n.get("essence") or n.get("title") or "", 52),
                      "why": "地基：这一条不成立，后面的步骤会白做"}]
        else:
            for _, m in scored:
                grams = set(bigrams(m.get("t", "")))
                if grams and any(len(grams & prev) / len(grams) > 0.5 for prev in seen_moves):
                    continue
                picks.append(m)
                seen_moves.append(grams)
                if len(picks) >= budget:
                    break
        ts = best_timestamp(n, query)
        badge = "地基" if is_foundation else ("复习" if n.get("mastery", 0) >= MASTERY_REVIEWED else "调用")
        for j, m in enumerate(picks):
            # claim 级来源：优先用这条 claim 自己最高质量的来源与秒数
            claim_srcs = [s for s in (m.get("sources") or []) if s.get("url")]
            top_src = max(claim_srcs, key=lambda s: s.get("q") or 0) if claim_srcs else None
            node_src = (n.get("sources") or [{}])[0]
            src_url = (top_src or {}).get("url") or node_src.get("url")
            src_up = (top_src or {}).get("up") or node_src.get("up")
            src_t = (top_src or {}).get("t", (ts or {}).get("t", 0) if ts else 0)
            steps.append({
                "nodeId": n["id"],
                "nodeTitle": n.get("title"),
                "branch": n.get("branch"),
                "branchName": branch_name(state, n.get("branch")),
                "color": branch_by_id(state, n.get("branch")).get("color"),
                "move": m.get("t"),
                "why": m.get("why"),
                "badge": badge if j == 0 else "要点",
                "mastery": n.get("mastery", 0),
                "layer": n.get("layer") or layer_of(n.get("mastery", 0)),
                "support": m.get("support") or len(claim_srcs) or 0,
                "conflict": m.get("status") == "conflict",
                "source": {"title": _source_label(top_src, node_src),
                           "up": src_up,
                           "url": src_url,
                           "at": timestamp_url(src_url or "", src_t or 0),
                           "t": src_t or 0,
                           "label": (ts or {}).get("label", "")},
            })
    steps = [s for s in steps if s.get("move")]

    # --- gaps: matched areas where the user's foundation is thin
    gaps = []
    for n in chosen:
        for p in n.get("prereq") or []:
            pn = byid.get(p)
            if pn and pn.get("mastery", 0) < 45:
                gaps.append({"title": pn.get("title"), "hint": "这条路上的地基只有 %d%%，先补它更省力" % pn.get("mastery", 0)})
    thin = [n for n in state["nodes"]
            if n.get("branch") == bid and n["id"] not in path_ids and n.get("mastery", 0) < 40]
    thin.sort(key=lambda n: -len(n.get("sources") or []))
    for n in thin[:1]:
        gaps.append({"title": n.get("title"), "hint": "收藏里还有这块没过一遍，可能正是你缺的那一步"})
    seen, uniq = set(), []
    for g in gaps:
        if g["title"] not in seen:
            seen.add(g["title"])
            uniq.append(g)
    gaps = uniq[:2]

    # --- latent links: cross-branch links that fire only once you actually use it
    links = []
    for l in state.get("links") or []:
        a, b = byid.get(l.get("a")), byid.get(l.get("b"))
        if not a or not b:
            continue
        if l.get("a") in path_ids and l.get("b") not in path_ids and l.get("w", 0) >= 0.6:
            links.append({"why": l.get("why"), "a": a.get("title"), "b": b.get("title"), "to": b["id"], "w": l.get("w")})
    links.sort(key=lambda x: -(x.get("w") or 0))
    links = links[:2]

    srcs = {}
    minutes = 0
    for n in chosen:
        for s in n.get("sources") or []:
            if s.get("url") and s["url"] not in srcs:
                srcs[s["url"]] = 1
                minutes += (s.get("duration") or 0) / 60

    return {
        "query": query,
        "empty": False,
        "intent": {"branch": bid, "name": bmeta.get("name") if bmeta else "",
                   "color": bmeta.get("color") if bmeta else "#8b93a7",
                   "confidence": round(conf, 2)},
        "steps": steps,
        "gaps": gaps,
        "links": links,
        "stats": {"sources": len(srcs), "minutes": int(round(minutes)), "nodes": len(chosen),
                  "seconds": max(20, len(steps) * 11)},
        "path": path_ids,
    }


# ---------------------------------------------------------------- ingest

BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
AV_RE = re.compile(r"(?:av|AV)(\d+)")


def http_json(url: str, referer: str = "https://www.bilibili.com", timeout: int = 12):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": referer,
        "Accept": "application/json, text/plain, */*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def resolve_short(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.geturl()
    except Exception:
        return url


def fetch_bilibili(url: str) -> dict | None:
    url = (url or "").strip()
    if "b23.tv" in url or "bili2233" in url:
        url = resolve_short(url if url.startswith("http") else "https://" + url)
    m = BV_RE.search(url)
    bvid = m.group(1) if m else None
    aid = AV_RE.search(url).group(1) if AV_RE.search(url) else None
    if not bvid and not aid:
        return None

    os.makedirs(CACHE_DIR, exist_ok=True)
    key = bvid or ("av" + aid)
    cache = os.path.join(CACHE_DIR, f"{key}.json")
    if os.path.exists(cache):
        try:
            with open(cache, encoding="utf-8") as fh:
                blob = json.load(fh)
            if blob.get("ok"):
                return blob
        except Exception:
            pass

    q = f"bvid={bvid}" if bvid else f"aid={aid}"
    try:
        j = http_json(f"https://api.bilibili.com/x/web-interface/view?{q}")
    except Exception as exc:
        return {"ok": False, "error": f"网络不可用：{exc}", "url": url, "bvid": bvid}
    if j.get("code") != 0:
        return {"ok": False, "error": f"B站返回 {j.get('code')}：{j.get('message')}", "url": url, "bvid": bvid}

    d = j["data"]
    tags = []
    try:
        t = http_json(f"https://api.bilibili.com/x/tag/archive/tags?{q}")
        if t.get("code") == 0:
            tags = [x.get("tag_name") for x in (t.get("data") or [])][:10]
    except Exception:
        pass
    if not tags:
        tags = [d.get("tname")] if d.get("tname") else []

    blob = {
        "ok": True,
        "bvid": d.get("bvid"),
        "aid": d.get("aid"),
        "url": f"https://www.bilibili.com/video/{d.get('bvid')}",
        "title": d.get("title"),
        "up": (d.get("owner") or {}).get("name"),
        "cover": d.get("pic"),
        "duration": d.get("duration"),
        "desc": d.get("desc") or "",
        "tags": [t for t in tags if t],
        "pubdate": d.get("pubdate"),
        "view": (d.get("stat") or {}).get("view"),
        "tname": d.get("tname"),
        "fetched": now_iso(),
    }
    with open(cache, "w", encoding="utf-8") as fh:
        json.dump(blob, fh, ensure_ascii=False)
    return blob


DESC_NOISE = re.compile(r"(https?://\S+|#\S+#|@\S+|【.*?】|bilibili|B站|关注|三连|点赞|投币|收藏|转发|公众号|微信|BGM|素材)")


def clean_title(title: str, up: str = "") -> str:
    t = re.sub(r"[【】\[\]（）\(\)「」《》]", " ", title or "")
    t = DESC_NOISE.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip(" -_|·")
    return clip(t, 36) or "未命名收藏"


def split_desc(desc: str) -> list[str]:
    lines = []
    for raw in re.split(r"[\n\r]+", desc or ""):
        line = DESC_NOISE.sub(" ", raw).strip(" -_|·、,，。;；:：")
        line = re.sub(r"^\d{1,2}[\.\)、]\s*", "", line)
        if 6 <= len(line) <= 60:
            lines.append(line)
    if len(lines) < 2:
        for part in re.split(r"[。；;!？?]+", DESC_NOISE.sub(" ", desc or "")):
            part = part.strip(" -_、,，")
            if 8 <= len(part) <= 60:
                lines.append(part)
    return lines[:4]


PLAYBOOK = {
    "b_photo": [{"t": "先定一个主光源，其他光都只做补光"}, {"t": "同一场景拍三档：全景、中景、特写各一张"}],
    "b_portrait": [{"t": "让被摄者侧对光源，脸转 45°，先保住过渡"}, {"t": "背景比脸暗 1 档，人才会从画面里出来"}],
    "b_frame": [{"t": "开网格线，把主体压在三分点上试一次"}, {"t": "用前景挡掉边缘杂物，比后期裁更干净"}],
    "b_style": [{"t": "全身只留一个亮点，其余压到同色系"}, {"t": "鞋和包互相呼应，画面立刻成套"}],
    "b_grade": [{"t": "先对齐曝光和色温，再挂 LUT"}, {"t": "示波器看高光，别让波形顶上裁掉"}],
    "b_edit": [{"t": "先定 BGM 的鼓点，再让镜头切在鼓点上"}, {"t": "导出码率设成源素材的 1.5 倍，再上传"}],
    "b_work": [{"t": "先写一行「这件事的产出是什么」，再开工"}, {"t": "同一个入口收所有输入，减少切换成本"}],
    "b_body": [{"t": "先用 2 分钟测试找到自己的基线，再谈强度"}, {"t": "每 50 分钟起身 2 分钟，比一次练一小时更有效"}],
}


def detect_branch(state: dict, blob: dict) -> tuple[str, float]:
    text = " ".join([blob.get("title") or "", blob.get("desc") or "", " ".join(blob.get("tags") or [])])
    q = norm(text)
    best, best_score = "b_inbox", 0.0
    for b in state["branches"]:
        score = 0.0
        if b["name"] and b["name"] in q:
            score += 0.4
        vocab = list(b.get("tags") or [])
        for n in state["nodes"]:
            if n.get("branch") == b["id"]:
                vocab.extend(n.get("keywords") or [])
        hits = {v for v in vocab if v and v in q}
        score += min(0.7, len(hits) * 0.12)
        if score > best_score:
            best, best_score = b["id"], score
    return best, round(best_score, 2)


def ingest(state: dict, url: str) -> dict:
    """Turn a shared link into a draft graft. Nothing is committed yet."""
    blob = fetch_bilibili(url)
    if not blob:
        return {"ok": False, "error": "没认出这是 B 站链接。支持 bilibili.com/video/BV...、av 号、b23.tv 短链。"}
    if not blob.get("ok"):
        return {"ok": False, "error": blob.get("error") or "抓取失败", "url": url}

    idx = Index(state)
    head = " ".join([blob.get("title") or "", " ".join(blob.get("tags") or []), (blob.get("desc") or "")[:200]])
    branch_id, branch_score = detect_branch(state, blob)

    # does an existing knowledge node already cover this?
    merge_target, merge_score = None, 0.0
    for n, s in idx.score(head)[:5]:
        if branch_id != "b_inbox" and n.get("branch") != branch_id:
            continue
        if s > merge_score:
            merge_target, merge_score = n, s

    lines = split_desc(blob.get("desc") or "")
    moves = [{"t": clip(x, 46)} for x in lines]
    draft_moves = False
    if len(moves) < 2:
        moves = [dict(m) for m in PLAYBOOK.get(branch_id, [{"t": "把这个视频拆成 3 条可执行要点，再入库"}])]
        draft_moves = True

    tags = [t for t in (blob.get("tags") or []) if 2 <= len(t) <= 8][:6]
    kw = tags or [branch_name(state, branch_id) or "待归类"]
    triggers = []
    for t in tags[:3]:
        triggers.append(f"想搞懂{t}" if len(t) <= 4 else t)
    if not triggers:
        triggers = [clip(blob.get("title") or "", 14)]

    node = {
        "id": "n_" + hashlib.md5((blob.get("bvid") or url).encode()).hexdigest()[:8],
        "branch": branch_id,
        "title": clean_title(blob.get("title") or "", blob.get("up") or ""),
        "essence": (clip(lines[0], 58) if lines and len(lines[0]) >= 8 else "")
                   or f"{blob.get('up') or 'UP主'} 在《{clip(blob.get('title') or '', 20)}》里讲的事，核心在 {kw[0]}",
        "keywords": kw,
        "triggers": triggers,
        "moves": moves,
        "prereq": [],
        "mastery": 0,
        "usedCount": 0,
        "lastUsed": None,
        "sources": [{
            "title": blob.get("title"),
            "up": blob.get("up"),
            "url": blob.get("url"),
            "duration": blob.get("duration"),
            "cover": blob.get("cover"),
            "view": blob.get("view"),
            "ts": [],
        }],
        "draft": draft_moves,
    }
    return {
        "ok": True,
        "node": node,
        "source": blob,
        "branch": branch_by_id(state, branch_id),
        "branchScore": branch_score,
        "merge": ({"id": merge_target["id"], "title": merge_target.get("title"),
                   "sources": len(merge_target.get("sources") or []),
                   "score": round(merge_score, 2)} if merge_target and merge_score >= 0.42 else None),
        "note": ("这条视频讲的事，你的树里已经有了。合并进去，只多一条来源。" if merge_target and merge_score >= 0.42
                 else "树上没有对应位置，将开一个新枝。"),
    }


def commit(state: dict, draft: dict, merge_id: str | None = None) -> dict:
    node = draft.get("node") or draft
    src = (node.get("sources") or [{}])[0]
    if merge_id:
        for n in state["nodes"]:
            if n["id"] == merge_id:
                srcs = n.setdefault("sources", [])
                if not any(s.get("url") == src.get("url") for s in srcs):
                    srcs.append(src)
                kws = n.setdefault("keywords", [])
                for k in node.get("keywords") or []:
                    if k not in kws:
                        kws.append(k)
                n.setdefault("triggers", [])
                for t in node.get("triggers") or []:
                    if t not in n["triggers"]:
                        n["triggers"].append(t)
                state.setdefault("events", []).insert(0, {
                    "t": now_iso(), "type": "merge",
                    "text": f"「{clip(src.get('title'), 26)}」归并进《{n.get('title')}》，同一件事只剩一个位置",
                })
                recount(state)
                save_state(state)
                return {"ok": True, "merged": True, "nodeId": n["id"], "nodeTitle": n.get("title"),
                        "sources": len(srcs)}
    node["layer"] = layer_of(0)
    node.pop("draft", None) if not node.get("draft") else None
    state["nodes"].append(node)

    # auto latent link to the closest node outside the branch
    idx = Index(state)
    text = " ".join([node.get("title", ""), " ".join(node.get("keywords") or []), node.get("essence", "")])
    for cand, s in idx.score(text)[:6]:
        if cand["id"] != node["id"] and cand.get("branch") != node.get("branch") and s >= 0.3:
            state.setdefault("links", []).append({
                "a": node["id"], "b": cand["id"], "w": round(min(0.9, s), 2),
                "why": f"和你已存的《{clip(cand.get('title'), 16)}》讲的是同一类动作",
            })
            break
    state.setdefault("events", []).insert(0, {
        "t": now_iso(), "type": "graft",
        "text": f"新枝生成：《{node.get('title')}》挂在「{branch_name(state, node.get('branch'))}」",
    })
    recount(state)
    save_state(state)
    return {"ok": True, "merged": False, "nodeId": node["id"], "nodeTitle": node.get("title")}


# ---------------------------------------------------------------- sinking

def mark_use(state: dict, node_id: str, kind: str = "used") -> dict:
    node = next((n for n in state["nodes"] if n["id"] == node_id), None)
    if not node:
        return {"ok": False, "error": "没有这个知识点"}
    before = node.get("mastery", 0)
    gain = 12 if kind == "used" else 6
    if kind == "forgot":
        gain = -8
    node["mastery"] = max(0, min(100, before + gain))
    if kind != "forgot":
        node["usedCount"] = node.get("usedCount", 0) + 1
        node["lastUsed"] = today()
    node["layer"] = layer_of(node["mastery"])
    crossed = layer_of(before) != node["layer"]
    msg = ""
    if kind == "used":
        msg = f"记下了：{clip(node.get('title'), 18)} → {node['mastery']}%"
    elif kind == "forgot":
        msg = "好，它浮回表层，下次会先提醒你"
    else:
        msg = "标记为已掌握，这条知识开始下沉"
    if crossed and node["layer"] == "deep":
        msg = "它沉到深层了。以后只在你需要时冒出来。"
    state.setdefault("events", []).insert(0, {
        "t": now_iso(), "type": "use",
        "text": f"{msg}（{node.get('usedCount', 0)} 次调用）",
    })
    recount(state)
    save_state(state)
    return {"ok": True, "node": node, "msg": msg, "crossed": crossed}


def decay(state: dict) -> dict:
    """Unused knowledge cools down. Nothing dramatic -- just enough to be true."""
    cooled = []
    for n in state["nodes"]:
        d = days_since(n.get("lastUsed"))
        if d > STALE_DAYS and n.get("mastery", 0) > STALE_MIN_MASTERY:
            drop = min(12, (d - 45) // 15 * 3)
            if drop:
                n["mastery"] = max(5, n["mastery"] - drop)
                n["layer"] = layer_of(n["mastery"])
                n["cooled"] = True
                cooled.append(n["id"])
    if cooled:
        state.setdefault("events", []).insert(0, {
            "t": now_iso(), "type": "decay",
            "text": f"{len(cooled)} 个知识点在降温，因为你已经 45 天没碰它们了",
        })
    return {"cooled": cooled}


# ---------------------------------------------------------------- 认可 / 场景 / 复习
#
# 两类知识的遗忘速度不一样，复习间隔也不该一样：
#   practical（马上用得上）：短间隔、多次，忘了立刻回到起点
#   curiosity（想知道，暂时用不上）：长间隔、少次，别烦人
REVIEW_SCHEDULE = {
    "practical": [1, 3, 7, 15, 30],
    "curiosity": [7, 30, 90],
}
KIND_LABEL = {"practical": "马上用得上", "curiosity": "想知道"}


def _next_due(stage: int, kind: str) -> str | None:
    plan = REVIEW_SCHEDULE.get(kind) or REVIEW_SCHEDULE["practical"]
    if stage >= len(plan):
        return None
    return time.strftime("%Y-%m-%d", time.localtime(time.time() + plan[stage] * 86400))


def set_commitment(state: dict, node_id: str, agree: str = "yes", scenario: str = "",
                   when: str = "", kind: str = "practical", note: str = "") -> dict:
    """表态 + 绑定场景 + 按知识类型排第一次复习。

    agree: yes / partial / no —— 不认可的知识不排复习，但保留（可能只是不适合你）
    kind:  practical = 我很快要用上；curiosity = 想知道，暂时用不上
    """
    node = next((n for n in state["nodes"] if n["id"] == node_id), None)
    if not node:
        return {"ok": False, "error": "没有这个知识点"}
    agree = agree if agree in ("yes", "partial", "no") else "yes"
    kind = kind if kind in REVIEW_SCHEDULE else "practical"

    # 重复表态（比如只想改场景）不能把已有复习进度清零
    old = node.get("commitment") or {}
    keep = (old and old.get("kind") == kind and old.get("agree") != "no"
            and not old.get("done") and old.get("due")
            and node.get("mastery", 0) < MASTERY_DEEP)
    stage = int(old.get("stage") or 0) if keep else 0
    due = old.get("due") if keep else (
        _next_due(0, kind) if (agree != "no" and node.get("mastery", 0) < MASTERY_DEEP) else None)

    node["commitment"] = {
        "agree": agree, "kind": kind, "scenario": (scenario or "")[:60],
        "when": (when or "")[:40], "note": (note or "")[:120],
        "at": now_iso(), "stage": stage, "due": due, "done": due is None,
    }
    # 认知确认 ≠ 掌握（审计 P0-3 / #32）。
    # 认可只记录"我认这件事"，不推进掌握度；掌握度只能由实践证据推进
    # （复习反馈 review、真实使用 usedCount）。否认是负向证据，仍然扣分。
    conf = node.get("confirm") or {}
    node["confirm"] = {
        "agree": agree,
        "count": int(conf.get("count") or 0) + 1,
        "yes": int(conf.get("yes") or 0) + (1 if agree == "yes" else 0),
        "no": int(conf.get("no") or 0) + (1 if agree == "no" else 0),
        "at": now_iso(),
    }
    if agree == "no":
        node["mastery"] = max(0, node.get("mastery", 0) - 5)
        node["layer"] = layer_of(node["mastery"])
    state.setdefault("events", []).insert(0, {
        "t": now_iso(), "type": "commit",
        "text": f"《{clip(node.get('title'), 18)}》"
                f"{ {'yes': '认可', 'partial': '部分认可', 'no': '不认可'}[agree] }"
                f"· {KIND_LABEL[kind]}"
                + (f"· 场景：{clip(scenario, 14)}" if scenario else "")
                + (f"· 下次复习 {due}" if due else ""),
    })
    save_state(state)
    return {"ok": True, "node": node, "due": due,
            "msg": f"记下了" + (f"，{due} 回来复习一次" if due else "")}


def review(state: dict, node_id: str, remembered: bool) -> dict:
    """复习反馈：记得 → 进下一档间隔；忘了 → 回到起点（+1 天）。"""
    node = next((n for n in state["nodes"] if n["id"] == node_id), None)
    if not node:
        return {"ok": False, "error": "没有这个知识点"}
    c = node.get("commitment") or {}
    if not c:
        return {"ok": False, "error": "这条还没排过复习"}
    kind = c.get("kind") or "practical"
    plan = REVIEW_SCHEDULE.get(kind) or REVIEW_SCHEDULE["practical"]
    stage = int(c.get("stage") or 0)

    if remembered:
        stage += 1
        node["mastery"] = min(100, node.get("mastery", 0) + 4)
        msg = f"记得 → {stage}/{len(plan)}"
    else:
        stage = 0
        node["mastery"] = max(0, node.get("mastery", 0) - 3)
        msg = "忘了 → 回到起点，明天再来一次"

    c["stage"] = stage
    c["lastReview"] = now_iso()
    nxt = _next_due(stage, kind)
    internalized = node.get("mastery", 0) >= MASTERY_DEEP
    if internalized:
        c["due"] = None
        c["done"] = True
        c["stopReason"] = "internalized"
        msg += "，掌握度到深层了，不再提醒"
    elif not nxt:
        # 档位走完了但还没到深层：不再排期，但原因不是"内化"
        c["due"] = None
        c["done"] = True
        c["stopReason"] = "schedule-finished"
        msg += f"，{kind} 的复习档位走完了，暂不再提醒（可随时重新表态续期）"
    else:
        c["due"] = nxt
        c["done"] = False
        c.pop("stopReason", None)
        msg += f"，下次 {nxt}"
    node["commitment"] = c
    node["layer"] = layer_of(node.get("mastery", 0))
    state.setdefault("events", []).insert(0, {
        "t": now_iso(), "type": "review", "text": f"《{clip(node.get('title'), 18)}》{msg}",
    })
    save_state(state)
    return {"ok": True, "node": node, "msg": msg}


def due_reminders(state: dict) -> list[dict]:
    """今天该复习的。内化（deep）的直接跳过。"""
    today_s = today()
    out = []
    for n in state["nodes"]:
        c = n.get("commitment") or {}
        if not c or c.get("agree") == "no" or c.get("done"):
            continue
        if n.get("mastery", 0) >= MASTERY_DEEP:
            continue
        due = c.get("due")
        if due and due <= today_s:
            out.append({"nodeId": n["id"], "title": n.get("title"),
                        "kind": c.get("kind") or "practical",
                        "kindLabel": KIND_LABEL.get(c.get("kind") or "practical", ""),
                        "scenario": c.get("scenario") or "", "due": due,
                        "stage": c.get("stage"), "essence": n.get("essence") or ""})
    out.sort(key=lambda x: x["due"])
    return out


def _ics_escape(text: str) -> str:
    """RFC 5545 TEXT 转义：反斜杠、分号、逗号、换行。"""
    t = (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return t.replace("\r\n", "\\n").replace("\n", "\\n")


def _ics_fold(line: str) -> str:
    """按 75 个八位组折行（RFC 5545 3.1），续行以空格开头。"""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, cur, limit = [], b"", 75
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > limit:
            out.append(cur.decode("utf-8"))
            cur, limit = b"", 74
        cur += b
    if cur:
        out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def calendar_ics(state: dict) -> str:
    """把复习计划导出成 .ics，手机日历可以直接订阅。

    全天事件不加 VALARM：相对 00:00 的 -PT2H 会在前一天 22:00 响，与直觉不符；
    主流客户端对全天事件本身就会在当天提醒。
    """
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//YISHI//knowledge review//CN",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:弈识 · 该复习了"]
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    for n in state["nodes"]:
        c = n.get("commitment") or {}
        if not c or c.get("done") or c.get("agree") == "no" or n.get("mastery", 0) >= MASTERY_DEEP:
            continue
        due = c.get("due")
        if not due:
            continue
        d = str(due).replace("-", "")
        if len(d) != 8:
            continue
        kind = c.get("kind") or "practical"
        summary = _ics_escape(f"复习：{clip(n.get('title') or '', 20)}")
        desc = "类型：" + _ics_escape(KIND_LABEL.get(kind, kind))
        if c.get("scenario"):
            desc += "\\n场景：" + _ics_escape(c["scenario"])
        if n.get("essence"):
            desc += "\\n要点：" + _ics_escape(n["essence"])
        lines += [
            "BEGIN:VEVENT", f"UID:{n['id']}@yishi.local", f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{d}", f"SUMMARY:{summary}", f"DESCRIPTION:{desc}",
            "TRANSP:TRANSPARENT", "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_ics_fold(x) for x in lines) + "\r\n"

def health(state: dict) -> dict:
    nodes = state["nodes"]
    sources = [s for n in nodes for s in (n.get("sources") or [])]
    used = [n for n in nodes if n.get("usedCount")]
    unused = [n for n in nodes if not n.get("usedCount")]
    deep = [n for n in nodes if n.get("layer") == "deep"]
    mid = [n for n in nodes if n.get("layer") == "mid"]
    surface = [n for n in nodes if n.get("layer") == "surface"]
    dup = 0.0 if not sources else 1 - len(nodes) / len(sources)
    cold_pool = [n for n in nodes if n.get("lastUsed")]
    cold = sorted(cold_pool, key=lambda n: -days_since(n.get("lastUsed")))[:3]
    redundant = []
    for n in n5(unused):
        b = branch_by_id(state, n.get("branch"))
        bm = int(b.get("mastery") or 0)
        if bm >= 60:
            redundant.append({"id": n["id"], "title": n.get("title"), "branch": b.get("name"),
                              "why": f"这个方向上你已经走得很前，这条一次没用过"})
    return {
        "counts": {
            "sources": len(sources), "nodes": len(nodes), "branches": len(state["branches"]),
            "used": len(used), "unused": len(unused), "deep": len(deep), "mid": len(mid), "surface": len(surface),
            "moves": sum(len(n.get("moves") or []) for n in nodes),
            "minutes": int(sum((s.get("duration") or 0) for s in sources) / 60),
        },
        "compression": round(dup * 100),
        "redundant": redundant[:4],
        "cold": [{"id": n["id"], "title": n.get("title"), "days": days_since(n.get("lastUsed"))} for n in cold],
        "insights": [
            f"{len(sources)} 条收藏，实际只有 {len(nodes)} 件事——压缩掉 {round(dup*100)}% 的重复。",
            f"{len(unused)} 个知识点一次都没调用过，它们不是知识，是心理安慰。",
            f"已经沉到深层的有 {len(deep)} 个；它们不再需要被看见，只在你用的时候冒出来。",
        ],
    }


def n5(xs):
    return xs[:5]


# ---------------------------------------------------------------- assessment

Q_ROUND1 = [
    {"id": "q_last", "q": "上一次你想把一个画面/一段视频弄好，卡在哪？",
     "opts": [("不知道好看的标准在哪", {"visual": .1, "taste": .12}),
              ("知道想要什么，但手不会", {"craft": .14}),
              ("都能做，但太慢", {"system": .12}),
              ("做完了不敢发出去", {"express": .12})]},
    {"id": "q_keep", "q": "你收藏一个视频，最常因为什么？",
     "opts": [("画面/风格戳到我了", {"taste": .1, "visual": .08}),
              ("有具体步骤可以照着做", {"craft": .1}),
              ("工具和效率，先存着", {"system": .1}),
              ("某种生活状态，我想成为那样", {"body": .08, "express": .06})]},
    {"id": "q_window", "q": "收藏夹现在对你意味着什么？",
     "opts": [("一个不敢打开的仓库", {"system": .04}),
              ("灵感来源，常翻", {"taste": .08}),
              ("工具书，用时才找", {"craft": .06}),
              ("过去的我，有点陌生", {"express": .08})]},
]

Q_ROUND2 = {
    "visual": [{"id": "v1", "q": "一张照片你觉得「出片」，多半因为？",
                "opts": [("光很干净", {"visual": .12}), ("人很松弛", {"express": .1}),
                         ("色调统一", {"visual": .1, "taste": .08}), ("构图有留白", {"taste": .1})]}],
    "craft": [{"id": "c1", "q": "拿到一个新技巧，你会？",
               "opts": [("当场找素材试一遍", {"craft": .14}), ("记下来，等有机会", {"system": .06}),
                        ("先看别人怎么用", {"taste": .08}), ("拆成自己的步骤", {"system": .12})]}],
    "system": [{"id": "s1", "q": "你的素材/笔记现在放哪？",
                "opts": [("散在几个 App 里", {"system": -.08}), ("一个文件夹，靠命名", {"system": .08}),
                         ("有一套自己的结构", {"system": .14}), ("基本不存", {"express": .06})]}],
    "express": [{"id": "e1", "q": "做完的东西，你通常？",
                 "opts": [("自己看几遍就删", {"express": -.06}), ("发在小号", {"express": .1}),
                          ("发给朋友听意见", {"express": .14}), ("存起来等一个完美时机", {"express": -.02})]}],
    "body": [{"id": "b1", "q": "身体状态这块，你现在？",
              "opts": [("有固定节奏", {"body": .14}), ("想起来才动", {"body": .02}),
                       ("长期坐着，没管", {"body": -.08}), ("在恢复，慢慢来", {"body": .1})]}],
    "taste": [{"id": "t1", "q": "你怎么判断一个东西好不好？",
               "opts": [("直觉，说不出理由", {"taste": .04}), ("能指出具体哪里好", {"taste": .14}),
                        ("对比几个版本选", {"craft": .08, "taste": .08}), ("看数据/反馈", {"system": .1})]}],
}

DIM_LABEL = {"visual": "视觉审美", "craft": "动手操作", "system": "工具系统",
             "express": "表达输出", "body": "身体状态", "taste": "风格判断"}


def eval_questions(state: dict) -> dict:
    rounds = [Q_ROUND1]
    return {"questions": [[{"id": q["id"], "q": q["q"],
                            "opts": [{"label": o[0], "delta": o[1]} for o in q["opts"]]} for q in Q_ROUND1]],
            "followups": {k: [{"id": q["id"], "q": q["q"],
                              "opts": [{"label": o[0], "delta": o[1]} for o in q["opts"]]} for q in v]
                          for k, v in Q_ROUND2.items()},
            "dims": [{"key": k, "name": v} for k, v in DIM_LABEL.items()]}


def apply_eval(state: dict, answers: list[dict]) -> dict:
    prof = state["profile"]
    dims = {d["key"]: d["score"] for d in prof["dimensions"]}
    for a in answers:
        for k, v in (a.get("delta") or {}).items():
            dims[k] = max(0.05, min(0.98, dims.get(k, 0.4) + float(v)))
    for d in prof["dimensions"]:
        d["score"] = round(dims.get(d["key"], d["score"]), 3)
    prof["evalRounds"] = prof.get("evalRounds", 0) + 1
    prof["evalAnswers"] = (prof.get("evalAnswers") or []) + [{k: a.get(k) for k in ("id", "label")} for a in answers]

    # branch mastery follows the assessment, softly
    for b in state["branches"]:
        s = float(b.get("mastery") or 0)
        if b["id"] in ("b_photo", "b_portrait", "b_frame"):
            target = dims.get("craft", .5) * 55 + dims.get("taste", .5) * 30 + dims.get("visual", .5) * 15
        elif b["id"] in ("b_grade", "b_edit"):
            target = dims.get("craft", .5) * 60 + dims.get("system", .5) * 25 + dims.get("visual", .5) * 15
        elif b["id"] in ("b_work",):
            target = dims.get("system", .5) * 70 + dims.get("express", .5) * 20 + dims.get("craft", .5) * 10
        elif b["id"] in ("b_style",):
            target = dims.get("taste", .5) * 70 + dims.get("visual", .5) * 30
        elif b["id"] in ("b_body",):
            target = dims.get("body", .5) * 90 + 10
        else:
            target = s
        b["mastery"] = int(round(s * 0.55 + target * 0.45))

    weak = min(prof["dimensions"], key=lambda d: d["score"])
    strong = max(prof["dimensions"], key=lambda d: d["score"])

    # the tree re-lays itself out: mastered nodes sink
    bmap = {b["id"]: b.get("mastery", 50) for b in state["branches"]}
    for n in state["nodes"]:
        bm = bmap.get(n.get("branch"), 50)
        n["mastery"] = int(round(max(3, min(100, n.get("mastery", 0) * 0.86 + bm * 0.14))))
        n["layer"] = layer_of(n.get("mastery", 0))

    state.setdefault("events", []).insert(0, {
        "t": now_iso(), "type": "eval",
        "text": f"第 {prof['evalRounds']} 轮自评完成，树按你的强弱重新排了位置",
    })
    save_state(state)
    return {
        "ok": True,
        "profile": prof,
        "reading": [
            f"你的强项是「{strong['name']}」（{int(strong['score']*100)}%），它让 {len(state['nodes'])} 个知识点都带着同一种判断。",
            f"最薄的一层是「{weak['name']}」（{int(weak['score']*100)}%）。你的收藏里堆了不少它的内容，但还没变成手上的动作。",
            "所以树的形状会这样长：强项往深处沉，薄的那层留在表层等着被点亮。",
        ],
        "weak": weak["key"],
    }
