"""把 docs/PRODUCT-MAP 的内容排成 Word：竖版正文 + 横版大图，图与标题不分离。"""
from __future__ import annotations

import os

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IMG = os.path.join(ROOT, "docs", "maps", "img")
OUT = os.path.join(ROOT, "docs", "弈识-v0.1-产品形态.docx")

FONT = "微软雅黑"
ACCENT = RGBColor(0x0E, 0x7C, 0x66)
DIM = RGBColor(0x66, 0x66, 0x66)


def set_font(run, size=None, bold=None, color=None):
    run.font.name = FONT
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def para(doc, text, size=10.5, color=None, bold=False, space_after=6, align=None, keep=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.45
    p.paragraph_format.keep_with_next = keep
    if align is not None:
        p.alignment = align
    r = p.add_run(text)
    set_font(r, size, bold, color)
    return p


def heading(doc, text, size=15):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_font(r, size, True, ACCENT)
    return p


def picture(doc, name, width_cm, caption=""):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = bool(caption)
    p.add_run().add_picture(os.path.join(IMG, name + ".png"), width=Cm(width_cm))
    if caption:
        c = doc.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        c.paragraph_format.space_after = Pt(6)
        c.paragraph_format.keep_with_next = True
        r = c.add_run(caption)
        set_font(r, 9, False, DIM)


def table(doc, header, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Light Grid Accent 1"
    for i, h in enumerate(header):
        cell = t.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(h)
        set_font(r, 9.5, True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(v)
            set_font(r, 9.5)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def new_section(doc, landscape: bool):
    sec = doc.add_section(WD_SECTION.NEW_PAGE)
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Cm(29.7), Cm(21)
        sec.top_margin = sec.bottom_margin = Cm(1.4)
        sec.left_margin = sec.right_margin = Cm(1.6)
    else:
        sec.orientation = WD_ORIENT.PORTRAIT
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.top_margin = sec.bottom_margin = Cm(1.8)
        sec.left_margin = sec.right_margin = Cm(1.8)
    return sec


doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
sec.top_margin = sec.bottom_margin = Cm(1.8)
sec.left_margin = sec.right_margin = Cm(1.8)

st = doc.styles["Normal"]
st.font.name = FONT
st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)

# ── 封面
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(90)
set_font(p.add_run("弈识 YISHI"), 30, True, ACCENT)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
set_font(p.add_run("v0.1 产品形态图解"), 20, True)

para(doc, "解构图 · 功能图 · 每项功能实拍", 12, DIM, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=48)
para(doc, "数据基线：2 支真实 B 站视频 → 2 个节点 / 7 条知识 / 1 处真实冲突 / 5 条来源",
     10, DIM, align=WD_ALIGN_PARAGRAPH.CENTER)
para(doc, "代码提交 6220e4f（agent/release）· 截图 2026-12-01 由 Chrome headless 实拍",
     10, DIM, align=WD_ALIGN_PARAGRAPH.CENTER)
para(doc, "文档生成 2026-12-01", 10, DIM, align=WD_ALIGN_PARAGRAPH.CENTER)

# ── 一、产品形态（封面同页，避免空白页）
doc.add_paragraph().paragraph_format.space_after = Pt(18)
heading(doc, "一、产品形态")
para(doc, "一个本地优先的单机应用：贴一条视频链接，它把视频拆成带秒数证据的知识点，挂到你的知识树上；"
          "你说一个场景，它把知识还原成能照着做的步骤；两支视频说法打架时，它把矛盾摆给你看。")
para(doc, "外部只依赖两样：DeepSeek（内容理解）与 SenseVoice-small（本地转写，断网可用）。", 10, DIM)
para(doc, "下面两页是横版大图，方便看清每一层和每个功能的状态。", 10, DIM)

# ── 二、解构图（横版）
new_section(doc, landscape=True)
heading(doc, "二、解构图")
picture(doc, "arch", 20.0, "图 1  解构图：输入 → 摄取管线 → 存储 → 认知引擎 → 表达")
table(doc, ["层", "负责", "关键约束"], [
    ["输入", "B 站视频 / 本机视频", "文章与 PDF 未接入"],
    ["摄取管线", "抓取 → 转写 → 切章 → 看画面 → 拆知识 → 入树", "无引文不入库；定位不到字幕就不给秒数"],
    ["存储", "SQLite 8 张表 + 媒体派生 + 状态树", "SQLite 唯一权威源，Markdown 只做单向导出"],
    ["认知引擎", "树与分层 / 场景召回 / 认可复习 / 认知碰撞 / 自评", "认可 ≠ 掌握；碰撞必须带双方来源与理由"],
    ["表达", "知识树 / 调用 / 资源 / 阅读器 / 收藏夹 / 自评 / 导出", "不展示没有证据的内容"],
], widths=[3.2, 11.6, 11.6])

# ── 三、功能图（横版）
new_section(doc, landscape=True)
heading(doc, "三、功能图")
picture(doc, "func", 24.0, "图 2  功能图：按“用户要干成什么”分组，✅ 已实现 · ◐ 部分 · ✕ 未做")
para(doc, "「已知短板」那一格是故意放在图上的：ASR 噪声会变节点名、--force 重灌会重复、"
          "普通大模型同题对照没有基线、移动端真机未验证。", 10, DIM)

# ── 四、逐功能实拍（竖版）
new_section(doc, landscape=False)
heading(doc, "四、功能逐项实拍")
shots = [
    ("tree", "图 3  知识树（默认首页）",
     "两根枝、2 个知识点、压缩自 5 条收藏；节点位置代表掌握层级（表层 / 中层 / 深层）。"),
    ("recall", "图 4  调用：场景 → 可执行步骤",
     "输入「底砂太难清理，能不能全部扔掉换石板」，识别「养鱼」97%，返回两步，每步带 "
     "↗ BV1sDK1zqEQs · P1 · 0:14 —— 点了能跳回原视频那一秒。"),
    ("resources", "图 5  资源库",
     "两支真实视频的状态、章节数、知识条数、来源 UP 与时长；上方是粘贴链接的入口。"),
    ("reader", "图 6  阅读器",
     "左侧视频、右侧章节与知识点，关键帧、原话、知识状态对齐到同一条时间轴。"),
    ("drawer", "图 7  抽屉：一个知识点的全部来历",
     "掌握 20% / 调用 1 / 来源 4 三个数字分开算；认可、使用场景、时间预期；"
     "可照着做的条目（同一件事会标“2 个来源说同一件事”）；带秒数的原话与原始来源。"),
    ("conflict", "图 8  认知碰撞：两种说法 · 你来定",
     "两支不同视频、不同节点的对立说法被系统自己找出来："
     "“清空底砂与底砂培养硝化细菌矛盾 · 质量 0.86”。这两条是真实数据，不是构造。"),
    ("favorites", "图 9  收藏夹", "按来源聚合的收藏清单：收藏过什么、每条出处、哪些还没被读过。"),
    ("self-eval", "图 10  自评", "六维雷达 + 递归追问。这张同时也是缺陷证据：一次都没评测，"
                                 "雷达仍画出 62/48/55/37/41/52 的默认分（审计 B03，未修）。"),
]
for i, (name, cap, desc) in enumerate(shots):
    picture(doc, name, 14.0, cap)
    para(doc, desc, 10, DIM, space_after=10)

# ── 五、能做什么
heading(doc, "五、现在能做什么")
para(doc, "能：贴链接 → 自动拆出带秒数证据的知识点 → 按场景调出来 → 两支视频打架时指出来 → 导出到 Obsidian。")
para(doc, "还不能：读文章 / PDF、看板书（OCR）、记录“我自己做过什么”的独立经历、跨领域碰撞、"
          "普通大模型同题对照（没有基线，所以不能说“比大模型强”）。")

# ── 六、已知问题
heading(doc, "六、已知问题（截图里能看到的）")
table(doc, ["现象", "位置", "状态"], [
    ["未评测却画出六维分数", "自评页", "未修（审计 B03）"],
    ["ASR 噪声变节点名“大家都你甜蜜的皮”", "树 / 调用 / 导出", "未修（#16）"],
    ["旧数据来源退化成 BV 号", "调用页", "设计如此，重灌后显示真实标题"],
    ["--force 重灌会产生重复知识", "CLI", "未修（F2）"],
], widths=[7.0, 5.0, 5.4])

# ── 七、复现
heading(doc, "七、怎么复现这些截图")
for line in [
    "cd D:\\yishi-h3            # 隔离数据：2 支真实视频",
    "python app\\server.py --port 8922",
    "chrome --headless=new --remote-debugging-port=9224 --window-size=1440,1000 about:blank",
    "# 之后用 Chrome CDP 逐页导航 + 点击 + 截图（本轮为一次性脚本，未入库）",
]:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(1)
    r = p.add_run(line)
    r.font.name = "Consolas"
    r.font.size = Pt(9)
para(doc, "图表是 HTML 画的（docs/maps/arch.html、func.html），改字后重出即可。", 9.5, DIM)

doc.save(OUT)
print("saved", OUT, os.path.getsize(OUT), "bytes")
