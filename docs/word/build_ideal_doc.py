"""生成《弈识 · 理想产品效果》Word 文档。

放在 docs/word/ 下而不是 tools/，因为它依赖 python-docx（文档工具链），
不属于 app/ 的运行时依赖，也不该进依赖白名单的常规扫描范围。

用法：python docs/word/build_ideal_doc.py
"""

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

INK = RGBColor(0x1A, 0x1D, 0x24)
DIM = RGBColor(0x5A, 0x63, 0x72)
FAINT = RGBColor(0x8B, 0x93, 0xA1)
JADE = RGBColor(0x0E, 0x9F, 0x8A)
AMBER = RGBColor(0xC9, 0x83, 0x19)
ROSE = RGBColor(0xCF, 0x43, 0x56)

FONT_CN = "微软雅黑"
FONT_CODE = "Consolas"


# ---------------------------------------------------------------- 基础排版工具

def set_font(run, name=FONT_CN, size=None, bold=None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def shade(el, hex_color):
    tc_pr = el.get_or_add_tcPr() if hasattr(el, "get_or_add_tcPr") else el
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def para(doc, text="", size=10.5, color=INK, bold=False, space_after=6,
         align=None, indent=0, name=FONT_CN):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.45
    if indent:
        p.paragraph_format.left_indent = Cm(indent)
    if align is not None:
        p.alignment = align
    if text:
        r = p.add_run(text)
        set_font(r, name=name, size=size, bold=bold, color=color)
    return p


def rich(doc, parts, size=10.5, space_after=6, indent=0):
    """parts: [(text, {bold,color,size,name})]"""
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.45
    if indent:
        p.paragraph_format.left_indent = Cm(indent)
    for text, opts in parts:
        r = p.add_run(text)
        set_font(r, name=opts.get("name", FONT_CN), size=opts.get("size", size),
                 bold=opts.get("bold", False), color=opts.get("color", INK))
    return p


def h1(doc, num, title):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(f"{num}  ")
    set_font(r, name=FONT_CODE, size=10, bold=True, color=JADE)
    r2 = p.add_run(title)
    set_font(r2, size=15, bold=True, color=INK)
    # 底部细线
    pPr = p._p.get_or_add_pPr()
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), "1A1D24")
    pbdr.append(bottom)
    pPr.append(pbdr)
    p.paragraph_format.keep_with_next = True
    return p


def h2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(11)
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text)
    set_font(r, size=11.5, bold=True, color=INK)
    p.paragraph_format.keep_with_next = True
    return p


def h3(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(text)
    set_font(r, size=10.5, bold=True, color=RGBColor(0x2B, 0x32, 0x40))
    return p


def bullet(doc, text, bold_prefix=None, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.4
    if bold_prefix:
        r = p.add_run(bold_prefix)
        set_font(r, size=size, bold=True, color=INK)
    r2 = p.add_run(text)
    set_font(r2, size=size, color=DIM)
    return p


def callout(doc, text, fill="F4FCFA", bar=JADE, size=10):
    t = doc.add_table(rows=1, cols=1)
    t.autofit = True
    cell = t.cell(0, 0)
    shade(cell._tc, fill)
    cell.width = Cm(16.4)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.left_indent = Cm(0.2)
    r = p.add_run(text)
    set_font(r, size=size, color=INK)
    # 左侧竖线
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    left = OxmlElement("w:left")
    left.set(qn("w:val"), "single")
    left.set(qn("w:sz"), "18")
    left.set(qn("w:color"), "%02X%02X%02X" % (bar[0], bar[1], bar[2]) if isinstance(bar, tuple) else "0E9F8A")
    borders.append(left)
    tcPr.append(borders)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def table(doc, headers, rows, widths=None, header_fill="F5F7FA", size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.autofit = False
    t.allow_autofit = False
    tblPr = t._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        shade(hdr[i]._tc, header_fill)
        p = hdr[i].paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        set_font(r, size=size, bold=True, color=INK)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.3
            r = p.add_run(str(val))
            set_font(r, size=size, color=DIM)
    if widths:
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
            for row in t.rows:
                row.cells[i].width = Cm(w)
    # 一行不跨页，避免出现被劈开的半截表格
    for idx, row in enumerate(t.rows):
        trPr = row._tr.get_or_add_trPr()
        cant = OxmlElement("w:cantSplit")
        trPr.append(cant)
        if idx == 0:
            # 表头在换页后重复
            hdr_flag = OxmlElement("w:tblHeader")
            trPr.append(hdr_flag)
        if idx < len(t.rows) - 1:
            # 除最后一行外都与下一行同页：整表尽量不被拆开
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def spacer(doc, pt=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(pt)


# ---------------------------------------------------------------- 文档

def build() -> str:
    doc = Document()

    # 页面设置：A4
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(2.3)
    sec.right_margin = Cm(2.3)
    sec.top_margin = Cm(2.2)
    sec.bottom_margin = Cm(2.0)

    # 默认样式
    normal = doc.styles["Normal"]
    normal.font.name = FONT_CN
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)

    # ---------- 封面
    spacer(doc, 40)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(10)
    r = p.add_run("YISHI · 产品愿景 · v1")
    set_font(r, name=FONT_CODE, size=9, color=FAINT)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run("理想的产品效果")
    set_font(r, size=30, bold=True, color=INK)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(14)
    r = p.add_run("做成了，是什么样")
    set_font(r, size=18, bold=True, color=JADE)

    para(doc, "这不是功能清单，是四个具体的时刻。如果那四个时刻写错了，后面的工程做得再对也没用，"
              "所以请先看第 0 节和第 2 节。", size=10.5, color=DIM, space_after=18)

    table(doc, ["这份文档回答", "不回答"], [
        ["用户在什么时刻会打开它、打开后发生什么",
         "怎么实现、用什么模型、跑多快"],
        ["三个月后用户会说什么、数据长什么样",
         "竞品分析、市场规模"],
        ["哪些事情它明确不做",
         "版本排期（那是 ROADMAP 的事）"],
    ], widths=[8.0, 8.0])

    spacer(doc, 20)
    para(doc, "2026-12-01 · 弈识 YISHI", size=9, color=FAINT)
    doc.add_page_break()

    # ---------- 0. 我理解的三条主张
    h1(doc, "0", "我理解的三条主张")
    para(doc, "先说结论，让你判断我有没有理解错。", size=10, color=DIM, space_after=8)

    table(doc, ["#", "主张", "意味着什么", "做错会怎样"], [
        ["1", "看了 ≠ 会了，能取回才算会用",
         "产品的终点不是「存进去」，是「在需要那一刻出现」",
         "变成一个更漂亮的收藏夹"],
        ["2", "知识不是越积越多，是要被替换的",
         "新说法要让旧说法失效，而不是并列堆着",
         "三年后库里有五种互相矛盾的说法"],
        ["3", "出处精确到秒，是唯一别人没有的",
         "每条断言都能点回原视频那一句话",
         "和通用笔记工具没有区别"],
    ], widths=[1.0, 5.2, 6.0, 4.0], size=9)

    callout(doc, "如果这三条有偏差，先改这里，再看后面。后面所有内容都是这三条的展开。", bar=JADE)

    # ---------- 1. 一句话
    h1(doc, "1", "一句话")
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run("你收藏的东西，在你需要它的那一刻自己出现；")
    set_font(r, size=14, bold=True, color=INK)
    r2 = p.add_run("你不需要它的时候，它不打扰你。")
    set_font(r2, size=14, bold=True, color=JADE)

    para(doc, "前半句是「取回」，后半句是「闭嘴」。大多数工具只做到前半句的一半——能搜到，但每次都要你主动搜；"
              "或者反过来，天天给你推。", size=10, color=DIM)

    # ---------- 2. 四个时刻
    h1(doc, "2", "四个时刻")
    para(doc, "这四个时刻构成一个完整循环：采集 → 调用 → 记忆 → 输出。"
              "再看一眼第一个时刻，循环重新开始。", size=10, color=DIM, space_after=10)

    # 时刻一
    h2(doc, "时刻一 · 周一 22:40，你贴了一条链接")
    table(doc, ["谁", "发生了什么"], [
        ["你", "在群里看到一条 B 站链接，转发给弈识。全程只做一个动作：粘贴。"],
        ["它", "30–60 秒后：拆成 3 章、7 条断言，每条带秒数；重复的并进已有的一条"
               "（「这条你已经有，多了一个来源」）；矛盾的单独站住（「两种说法 · 你来定」）。"],
        ["你的感觉", "我什么都没做，但收藏夹开始变成知识了。"],
        ["现在缺什么", "① 没配 key 时会静默降级，用户不知道为什么结果变糙；"
                     "② 30 秒里只有进度条，没有「这一步在干嘛」的人话解释。"],
    ], widths=[2.6, 13.6], size=9.2)

    # 时刻二
    h2(doc, "时刻二 · 周四 15:10，你要去咖啡店拍人像")
    table(doc, ["谁", "发生了什么"], [
        ["你", "输入一句话：「明天去咖啡店，想拍几张有氛围的人像。」"],
        ["它", "不返回视频列表，返回一张行动卡：让脸侧对窗 45° / 背景离人 1.5 米 / "
               "白纸反光补下颌。每一步后面标出处：哪位 UP、第几秒。"],
        ["你的感觉", "我不是在复习，我是在用。"],
        ["关键设计", "先回答「怎么做」，再把出处做成脚注。出处是可信度的凭证，不该占正文的位置。"],
    ], widths=[2.6, 13.6], size=9.2)

    # 时刻三
    h2(doc, "时刻三 · 三周后，它先开口")
    table(doc, ["谁", "发生了什么"], [
        ["你", "打开应用（或者不打开，日历响了）。"],
        ["它", "今天该复习 3 条：2 条「马上用得上」，1 条「想知道」。每条带场景"
               "（「公司值班」）和一个可判定的小任务。"],
        ["你", "做完点「记得」，它退场；点「忘了」，明天再来。连续忽略三次，它不再提。"],
        ["理想态", "三个月后，同类知识不再需要复习——它已经沉到深层，只在相关场景被顺带提起。"],
    ], widths=[2.6, 13.6], size=9.2)

    # 时刻四
    h2(doc, "时刻四 · 你看到一个热点，想写点什么")
    table(doc, ["谁", "发生了什么"], [
        ["你", "贴一条新闻：「巴西主产区遭遇四十年最严重干旱。」"],
        ["它", "不给摘要，给一条可检验的因果链：事实 → 我库里能支撑的规律（带出处）→ 推断 → "
               "反例 → 我缺什么数据。然后问一句：「要不要写成文章？」"],
        ["写成文章", "用你认可过的断言当论点，用库里的冲突当反方观点，每条带脚注。"],
        ["你的感觉", "我的观点是有出处的，不是拍脑袋的。"],
    ], widths=[2.6, 13.6], size=9.2)

    callout(doc, "这四个时刻里，只有第一个现在能完整跑通。第二个跑通 80%（检索有，但还没接质量分与主干），"
                 "第三个跑通 60%（复习排期有了，但入口太被动），第四个还没做（事件分析只有设计）。",
            fill="FDFAF3", bar=AMBER)

    doc.add_page_break()

    # ---------- 3. 四个屏幕
    h1(doc, "3", "四个屏幕")
    para(doc, "界面只需要四个屏幕，多一个都是负担。", size=10, color=DIM, space_after=8)

    table(doc, ["屏幕", "第一眼看到", "主要动作", "现在几成"], [
        ["今天", "今天该复习的 N 条 + 一条最值得看的新知识", "处理到期项，或贴一条新链接", "四成（入口还不够前）"],
        ["树", "你这片知识森林的骨架，按枝与主干长", "点开一个节点看它凭什么成立", "八成（缺主干分组）"],
        ["读", "一支视频被拆成的章节、断言、分镜", "跳回原片那一秒核对", "九成"],
        ["我", "掌握度分布、背答案指数、三个月曲线", "决定下一步学什么", "三成（只有分母，没有建议）"],
    ], widths=[1.8, 6.4, 5.2, 4.0], size=9)

    h3(doc, "「今天」这一屏为什么最重要")
    para(doc, "它是唯一一个用户不需要带着目的就能打开的屏幕。其它三个屏都需要「我想查点什么」，"
              "而大多数时候人没有目的——没有目的的时刻，才是产品留住人的时刻。", size=10, color=DIM)

    # ---------- 4. 记忆在用户侧的样子
    h1(doc, "4", "记忆在用户侧的样子")
    para(doc, "这一节故意不用「claim」「向量」「分层」这些词——用户不该知道这些。", size=10, color=DIM, space_after=8)

    h3(doc, "它记得的是什么")
    para(doc, "不是你收藏了什么，而是：你用过什么、忘到什么程度、在哪一刻需要它。"
              "收藏是输入，使用才是记忆。", size=10, color=DIM)

    h3(doc, "它什么时候开口")
    table(doc, ["时机", "它说什么", "为什么是这个时机"], [
        ["你回来存新东西", "「顺便，这 3 条该复习了」（优先同一主题的）", "这时你正在想相关内容，记得住"],
        ["到期那天", "「今天该用一下：半夜传通知四要素」", "间隔到了，再拖就忘"],
        ["你问的场景和某条冲突", "「你库里还有另一种说法」", "这时最容易察觉自己前后不一致"],
    ], widths=[3.6, 8.0, 5.8], size=9)

    h3(doc, "它什么时候闭嘴")
    bullet(doc, "不再提醒（已经不需要了）。", bold_prefix="你已经内化：")
    bullet(doc, "不排复习、不推送（但知识保留，可能只是不适合你）。", bold_prefix="你明确不认可：")
    bullet(doc, "不再纠缠（说明它对你没那么重要）。", bold_prefix="你连续忽略三次：")

    h3(doc, "三个月后的数字")
    table(doc, ["指标", "三个月后的样子", "为什么是这个数"], [
        ["来源", "80–120 条视频", "每周 6–10 条，真实节奏"],
        ["断言", "200–260 条", "每条视频 2–3 条，去重后收敛"],
        ["压缩率", "≥ 40%", "同一件事只留一条，来源叠加"],
        ["复用率", "≥ 25%", "被「用上了」≥1 次的断言占比"],
        ["冲突裁决率", "≥ 50%", "标了冲突的，你至少做过一次选择"],
        ["懂哥指数", "> 0.3", "有实践证据的断言 / 已掌握的断言"],
    ], widths=[3.0, 5.4, 9.0], size=9)

    callout(doc, "「懂哥指数」低于 0.2 时，产品应该说这句话："
                 "你最近 30 天存了 42 条，用上了 0 条。这样下去你会变成一个知道很多名词的人。",
            fill="FDF3F4", bar=ROSE)

    # ---------- 5. 不做什么
    h1(doc, "5", "它明确不做五件事")
    table(doc, ["不做", "为什么"], [
        ["笔记编辑器", "你写笔记去 Obsidian / Notion。我们只负责把没消化的变成能用的。"],
        ["通用聊天", "所有对话必须落在断言上，答完要能指回来源。否则就是一个更容易忘的聊天框。"],
        ["刷不完的信息流", "订阅只在有增量时通知：新的 / 已有的 / 冲突的 / 让旧知识过时的。"],
        ["博主评分", "只给结构（覆盖了什么、盲区在哪），判断留给人。排名会变成新的鄙视链。"],
        ["绕过登录态", "拿不到就说拿不到，不用标题编内容。这是能不能被信任的底线。"],
    ], widths=[3.6, 13.4], size=9.2)

    # ---------- 6. 验收
    h1(doc, "6", "验收：如果做成了，你会说这三句话")
    spacer(doc, 4)
    for i, line in enumerate([
        "「我上次拍的那张，是按它给的步骤拍的。」",
        "「这个我早就存过，它直接告诉我第几秒。」",
        "「它提醒我的时候，我正好要用。」",
    ], 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(7)
        p.paragraph_format.left_indent = Cm(0.4)
        r = p.add_run(f"{i}. ")
        set_font(r, name=FONT_CODE, size=11, bold=True, color=JADE)
        r2 = p.add_run(line)
        set_font(r2, size=12, color=INK)

    para(doc, "如果这三句话里有一句说不出口，说明对应的那一环没做成——"
              "分别对应「能照做」「能取回」「不打扰」。", size=10, color=DIM)

    # ---------- 7. 失败形态
    h1(doc, "7", "三种失败形态（比成功更值得先写清楚）")
    table(doc, ["失败形态", "症状", "怎么提前发现"], [
        ["收藏夹 2.0", "只存不用；三个月后复用率 < 10%", "复用率指标；「从未调用」计数"],
        ["懂哥制造机", "概念越存越多，实践的几乎没有；懂哥指数 < 0.2", "懂哥指数；内核非空率 > 80% 也是信号"],
        ["空中楼阁", "结构越来越漂亮，内容支撑不住；主干多于断言", "「主干下断言数 < 2」的比例"],
    ], widths=[3.2, 8.0, 6.2], size=9)

    callout(doc, "第二种最危险：它看起来最像「学到了」。判断标准只有一条——"
                 "你有没有因为这条知识，做出过一次不一样的动作。", fill="FDF3F4", bar=ROSE)

    # ---------- 8. 达成路径
    h1(doc, "8", "怎么走到这里")
    table(doc, ["版本", "主题", "补上的时刻"], [
        ["v0.5（现在）", "单平台闭环：入库 → 拆断言 → 归并 → 判冲突 → 检索 → 复习", "时刻一"],
        ["v0.6", "导出 Markdown、检索接质量分、复习入口前置", "时刻二、三"],
        ["v0.7", "通用/特化分层、关键帧 OCR、人物对比", "时刻二（更深）、四的雏形"],
        ["v0.8", "事件分析、写作与发布、多平台", "时刻四"],
    ], widths=[3.2, 10.0, 4.2], size=9)

    para(doc, "顺序不是按功能多少排的，是按「哪个时刻现在最空」排的。", size=9.5, color=DIM)

    # ---------- 结尾
    spacer(doc, 16)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("看过的，得能取回。")
    set_font(r, size=15, bold=True, color=JADE)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("弈识 YISHI · 2026-12-01")
    set_font(r, size=8.5, color=FAINT)

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "弈识-理想产品效果.docx")
    doc.save(out)
    return out


if __name__ == "__main__":
    path = build()
    print("已生成:", path)
    print("大小:", round(os.path.getsize(path) / 1024), "KB")
