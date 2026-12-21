# -*- coding: utf-8 -*-
"""生成《网络暴力监测预警平台 系统使用说明》docx（内容取自仓库实况，数据截至 2026-12-21）。"""

import os
import re
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = "网络暴力监测预警平台_系统使用说明.docx"
BODY_FONT = "宋体"
HEAD_FONT = "微软雅黑"
MONO = "Consolas"
C_MAIN = RGBColor(0x1F, 0x38, 0x64)
C_SUB = RGBColor(0x2E, 0x54, 0x96)
C_TEXT = RGBColor(0x22, 0x22, 0x22)
C_MUT = RGBColor(0x66, 0x6F, 0x7A)
C_ACC = RGBColor(0x1F, 0x6F, 0xB2)


# ---------------------------------------------------------------- helpers
def set_run(run, font=BODY_FONT, size=10.5, bold=False, color=C_TEXT, italic=False):
    run.font.name = font
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), font if font != MONO else "宋体")
    rFonts.set(qn("w:ascii"), font if font != MONO else MONO)
    rFonts.set(qn("w:hAnsi"), font if font != MONO else MONO)
    return run


def shade_cell(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def cell_margins(cell, top=60, bottom=60, left=100, right=100):
    tcPr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for k, v in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        e = OxmlElement("w:" + k)
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tcPr.append(mar)


def table_borders(table, color="C9D2E0", sz=4):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement("w:" + edge)
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:space"), "0")
        e.set(qn("w:color"), color)
        borders.append(e)
    tblPr.append(borders)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    e = OxmlElement("w:tblHeader")
    e.set(qn("w:val"), "true")
    trPr.append(e)


def para_bottom_border(par, color="1F3864", sz=12, space=4):
    pPr = par._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    b.set(qn("w:val"), "single")
    b.set(qn("w:sz"), str(sz))
    b.set(qn("w:space"), str(space))
    b.set(qn("w:color"), color)
    pBdr.append(b)
    pPr.append(pBdr)


def add_field(par, instr, font=BODY_FONT, size=8.5, color=C_MUT):
    def fld(kind):
        r = par.add_run()
        fc = OxmlElement("w:fldChar")
        fc.set(qn("w:fldCharType"), kind)
        r._r.append(fc)
        set_run(r, font=BODY_FONT, size=size, color=color)
    fld("begin")
    r = par.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instr
    r._r.append(it)
    set_run(r, font=BODY_FONT, size=size, color=color)
    fld("separate")
    r = par.add_run("1")
    set_run(r, font=BODY_FONT, size=size, color=color)
    fld("end")


RICH_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def add_rich(par, text, size=10.5, color=C_TEXT, bold=False):
    for seg in RICH_RE.split(text):
        if not seg:
            continue
        if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
            r = par.add_run(seg[2:-2])
            set_run(r, BODY_FONT, size, True, color)
        elif seg.startswith("`") and seg.endswith("`") and len(seg) > 2:
            r = par.add_run(seg[1:-1])
            set_run(r, MONO, size - 1.2, False, RGBColor(0x1F, 0x4E, 0x79))
        else:
            r = par.add_run(seg)
            set_run(r, BODY_FONT, size, bold, color)


class Doc:
    def __init__(self):
        self.d = Document()
        sec = self.d.sections[0]
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.top_margin, sec.bottom_margin = Cm(2.3), Cm(2.2)
        sec.left_margin, sec.right_margin = Cm(2.4), Cm(2.4)
        sec.header_distance, sec.footer_distance = Cm(1.2), Cm(1.2)

        st = self.d.styles["Normal"]
        st.font.name = BODY_FONT
        st.font.size = Pt(10.5)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
        pf = st.paragraph_format
        pf.line_spacing = 1.42
        pf.space_before = Pt(0)
        pf.space_after = Pt(3)

        for name, size, color, before, after in (
            ("Heading 1", 16, C_MAIN, 16, 8),
            ("Heading 2", 12.5, C_SUB, 11, 5),
            ("Heading 3", 11, RGBColor(0x33, 0x33, 0x33), 8, 4),
        ):
            h = self.d.styles[name]
            h.font.name = HEAD_FONT
            h.font.size = Pt(size)
            h.font.bold = True
            h.font.color.rgb = color
            h.element.rPr.rFonts.set(qn("w:eastAsia"), HEAD_FONT)
            h.paragraph_format.space_before = Pt(before)
            h.paragraph_format.space_after = Pt(after)
            h.paragraph_format.keep_with_next = True

        # header / footer
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = hp.add_run("跨平台匿名网暴监测与预警系统 · 系统使用说明")
        set_run(r, BODY_FONT, 8.5, False, C_MUT)
        para_bottom_border(hp, "D5DCE8", 4, 2)

        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = fp.add_run("第 ")
        set_run(r, BODY_FONT, 8.5, False, C_MUT)
        add_field(fp, "PAGE")
        r = fp.add_run(" 页 / 共 ")
        set_run(r, BODY_FONT, 8.5, False, C_MUT)
        add_field(fp, "NUMPAGES")
        r = fp.add_run(" 页")
        set_run(r, BODY_FONT, 8.5, False, C_MUT)

    def h1(self, text):
        return self.d.add_heading(text, level=1)

    def h2(self, text):
        return self.d.add_heading(text, level=2)

    def h3(self, text):
        return self.d.add_heading(text, level=3)

    def p(self, text, size=10.5, color=C_TEXT, bold=False, indent=0, space_after=3, align=None):
        par = self.d.add_paragraph()
        par.paragraph_format.space_after = Pt(space_after)
        if indent:
            par.paragraph_format.left_indent = Cm(indent)
        if align:
            par.alignment = align
        add_rich(par, text, size=size, color=color, bold=bold)
        return par

    def bullet(self, text, level=0, size=10.5):
        par = self.d.add_paragraph()
        left = 0.55 + level * 0.55
        par.paragraph_format.left_indent = Cm(left)
        par.paragraph_format.first_line_indent = Cm(-0.35)
        par.paragraph_format.space_after = Pt(2)
        mark = "• " if level == 0 else "◦ "
        r = par.add_run(mark)
        set_run(r, BODY_FONT, size, False, C_ACC if level == 0 else C_MUT)
        add_rich(par, text, size=size)
        return par

    def code(self, text, lang="bash"):
        tbl = self.d.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        table_borders(tbl, "DDE3EC", 4)
        cell = tbl.rows[0].cells[0]
        shade_cell(cell, "F5F7FA")
        cell_margins(cell, 80, 80, 140, 120)
        par = cell.paragraphs[0]
        par.paragraph_format.line_spacing = 1.25
        par.paragraph_format.space_after = Pt(0)
        lines = text.strip("\n").split("\n")
        for i, line in enumerate(lines):
            r = par.add_run(line)
            set_run(r, MONO, 8.8, False, RGBColor(0x1B, 0x2A, 0x41))
            if i < len(lines) - 1:
                r.add_break()
        self.spacer(3)

    def spacer(self, pt=3):
        par = self.d.add_paragraph()
        par.paragraph_format.space_after = Pt(0)
        par.paragraph_format.space_before = Pt(0)
        par.paragraph_format.line_spacing = 1
        r = par.add_run("")
        set_run(r, BODY_FONT, 1)

    def table(self, headers, rows, widths=None, size=9, header_bg="1F3864", zebra=True):
        tbl = self.d.add_table(rows=1, cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        table_borders(tbl, "C9D2E0", 4)
        hdr = tbl.rows[0]
        repeat_header(hdr)
        for i, h in enumerate(headers):
            c = hdr.cells[i]
            shade_cell(c, header_bg)
            cell_margins(c)
            par = c.paragraphs[0]
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.line_spacing = 1.2
            add_rich(par, h, size=size, color=RGBColor(0xFF, 0xFF, 0xFF), bold=True)
        # 行内不跨页断开
        for row in tbl.rows:
            trPr = row._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit")
            cs.set(qn("w:val"), "true")
            trPr.append(cs)
        for ri, row in enumerate(rows):
            cells = tbl.add_row().cells
            trPr = tbl.rows[-1]._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit")
            cs.set(qn("w:val"), "true")
            trPr.append(cs)
            for ci, val in enumerate(row):
                c = cells[ci]
                cell_margins(c)
                if zebra and ri % 2 == 1:
                    shade_cell(c, "F3F6FA")
                par = c.paragraphs[0]
                par.paragraph_format.space_after = Pt(0)
                par.paragraph_format.line_spacing = 1.25
                add_rich(par, str(val), size=size)
        if widths:
            tbl.autofit = False
            tblPr = tbl._tbl.tblPr
            layout = OxmlElement("w:tblLayout")
            layout.set(qn("w:type"), "fixed")
            tblPr.append(layout)
            for i, w in enumerate(widths):
                tbl.columns[i].width = Cm(w)
            for row in tbl.rows:
                for i, w in enumerate(widths):
                    row.cells[i].width = Cm(w)
        self.spacer(5)
        return tbl

    def note(self, title, text, fill="EAF2FB", bar="2E75B6"):
        tbl = self.d.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        table_borders(tbl, "C9D9EE", 4)
        cell = tbl.rows[0].cells[0]
        shade_cell(cell, fill)
        cell_margins(cell, 90, 90, 160, 140)
        # left accent bar
        tcPr = cell._tc.get_or_add_tcPr()
        borders = OxmlElement("w:tcBorders")
        b = OxmlElement("w:left")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "24")
        b.set(qn("w:color"), bar)
        borders.append(b)
        tcPr.append(borders)
        par = cell.paragraphs[0]
        par.paragraph_format.space_after = Pt(0)
        par.paragraph_format.line_spacing = 1.35
        r = par.add_run(title + "  ")
        set_run(r, HEAD_FONT, 9.5, True, C_MAIN)
        add_rich(par, text, size=9.5)
        self.spacer(4)

    def toc(self, items):
        tbl = self.d.add_table(rows=0, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        table_borders(tbl, "D5DCE8", 4)
        for no, title in items:
            cells = tbl.add_row().cells
            cells[0].width = Cm(1.4)
            cells[1].width = Cm(14.6)
            for c in cells:
                cell_margins(c, 70, 70, 130, 100)
            add_rich(cells[0].paragraphs[0], no, size=10, color=C_SUB)
            add_rich(cells[1].paragraphs[0], title, size=10)
            cells[0].paragraphs[0].paragraph_format.space_after = Pt(0)
            cells[1].paragraphs[0].paragraph_format.space_after = Pt(0)
        self.spacer(4)

    def page_break(self):
        self.d.add_page_break()

    def save(self, path):
        self.d.save(path)


# ---------------------------------------------------------------- build
def cover(doc):
    for _ in range(5):
        doc.spacer(10)
    p = doc.d.add_paragraph()
    r = p.add_run("SYSTEM MANUAL  /  V2.0")
    set_run(r, MONO, 9.5, False, C_ACC)
    p.paragraph_format.space_after = Pt(14)

    p = doc.d.add_paragraph()
    r = p.add_run("网络暴力监测预警平台")
    set_run(r, HEAD_FONT, 30, True, C_MAIN)
    p.paragraph_format.space_after = Pt(6)

    p = doc.d.add_paragraph()
    r = p.add_run("跨平台匿名网暴监测与预警系统 · 系统使用说明")
    set_run(r, HEAD_FONT, 14, False, RGBColor(0x44, 0x50, 0x5E))
    p.paragraph_format.space_after = Pt(10)
    para_bottom_border(p, "1F3864", 16, 6)

    doc.spacer(10)
    doc.table(
        ["项目", "内容"],
        [
            ["文档版本", "v2.0（2026-12-21）"],
            ["适用代码", "GitHub main 分支 commit 0482a89 及之后"],
            ["面向读者", "项目组成员、答辩演示人员、验收评审老师"],
            ["配套产品", "六页 Web 前端 + FastAPI 后端 + 采集/分析脚本（本地部署）"],
            ["数据截至", "2026-12-21（虎扑 1846 条、微博 298 条、贴吧 58 条）"],
        ],
        widths=[3.0, 12.8], size=9.5,
    )

    for _ in range(12):
        doc.spacer(10)
    p = doc.d.add_paragraph()
    r = p.add_run("大学生创新创业训练计划项目成果  ·  本地部署使用手册")
    set_run(r, BODY_FONT, 9, False, C_MUT)
    doc.page_break()


def toc(doc):
    p = doc.d.add_paragraph()
    r = p.add_run("目  录")
    set_run(r, HEAD_FONT, 18, True, C_MAIN)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(14)
    doc.toc([
        ("01", "系统概述：定位、核心概念与当前数据规模"),
        ("02", "使用前准备：环境、依赖、配置与登录会话"),
        ("03", "启动与访问：一键启动、手动启动与断网演示"),
        ("04", "六个页面逐个说明：看什么、能操作什么、怎么演示"),
        ("05", "数据采集与更新：微博 / 贴吧 / 图片 / 重算流水"),
        ("06", "答辩演示脚本：5–8 分钟路线与常见提问口径"),
        ("07", "配置与参数速查表"),
        ("08", "常见问题排查（FAQ）"),
        ("09", "数据文件与目录说明"),
        ("10", "已知局限、合规口径与诚实清单"),
        ("11", "附录：接口速查与修订记录"),
    ])
    doc.note("怎么用这本手册", "第一次上手：先看 02–03 准备环境并启动；只想准备答辩：直接看 06 演示脚本与提问口径；出问题查 08；数据文件与变量在 07、09；局限与诚实口径在 10，建议答辩前通读一遍。")
    doc.page_break()


def sec1(doc):
    doc.h1("01  系统概述")
    doc.h2("1.1  系统定位")
    doc.p("本系统全称为**跨平台匿名网暴监测与预警系统**（网页侧品牌名「网暴监测预警平台」），面向社交媒体公开内容的网络暴力治理：以 R1–R5 五类网暴行为为判定核心，围绕「采集 → 召回 → 判定 → 风险量化 → 预警 → 账号网络 → 报告」一条主线组织功能，并附带一个**单列**的涉政舆情观察频道（不计入 CRI、不混入违规标签）。")
    doc.bullet("**数据采集**：虎扑（板块帖子 + 回复，含 uid/时间/省级 IP 属地）、微博（热搜/关键词 → 微博 → 热评）、贴吧（热榜/指定吧 → 帖子正文 + 回复楼层），全部公开页面。")
    doc.bullet("**三层判定**：本地 Qwen3Guard-Gen-0.6B 做召回（只筛候选、标涉政）→ 智谱 glm-4.7-flash 两阶段判定（先判作者角色 A–E，施害者再判 R1–R5 + 强度 + 证据）→ 人工复核高风险样本。")
    doc.bullet("**风险与预警**：单条 CRI 0–100；话题热度 HI 五分量；话题风险 = 0.5×max + 0.3×P90 + 0.2×HI；红/橙/黄三级预警（动态阈值用历史 HI 的 P95）。")
    doc.bullet("**账号网络**：同帖共现图、社区发现（Louvain）、k-core/中介中心性层级（核心/中转/外围）、账号画像、位置证据（IP 属地为主 + 时区/方言辅证 + 冲突并列）。")
    doc.bullet("**展示与交付**：六页统一前端（总览 / 研判台 / 涉政频道 / 账号网络 / 研判报告 / 法条检索）+ 一键生成 docx 报告；**断网也能渲染**（本地 bundle.js）。")

    doc.h2("1.2  核心概念速查")
    doc.table(
        ["术语", "含义（速查）"],
        [
            ["R1 人身攻击与隐私侵害", "骂具体的人，或公布/索要身份住址联系方式（开盒、人肉）"],
            ["R2 威胁与组织化煽动", "以暴力报复相威胁，或号召聚集、约架、集体举报"],
            ["R3 造谣与不实信息", "编造或传播未经证实、可能引发恐慌的信息"],
            ["R4 群体对立与歧视", "用地域/性别/民族等标签贬损整个群体"],
            ["R5 涉警涉法攻击性表达", "对执法司法事件的侮辱、编造、煽动（合法批评不算）"],
            ["角色 A–E", "施害 / 转述 / 谴责 / 讨论 / 无关；仅施害者进入 R 标签判定"],
            ["CRI", "单条风险度 0–100，由危害 SI 与传播 KD 合成（PR 传播影响加权）"],
            ["HI 热度指数", "话题热度 0–100，规模 .25 + 参与 .25 + 增速 .25 + 扩散 .15 + 互动 .10"],
            ["话题风险", "0.5×话题内最高风险 + 0.3×P90 + 0.2×HI，截断 100"],
            ["涉政频道", "Qwen3Guard 标为政治敏感的单独统计，不进 CRI、不算违规；人工复核出 R2/R3/R5 才进「涉政-违法」"],
            ["三层判定", "召回层（本地 0.6B）→ 判定层（GLM 文本）→ 视觉层（GLM 视觉，仅图片）"],
        ],
        widths=[4.3, 11.5], size=9,
    )

    doc.h2("1.3  当前数据规模（截至 2026-12-21）")
    doc.table(
        ["数据", "规模", "位置 / 说明"],
        [
            ["虎扑回复语料", "1,846 条", ".workbuddy/m01/hupu_raw.json（uid 97%、时间 100%）"],
            ["微博语料", "298 条", ".workbuddy/m01/weibo_raw.json（原 243 + 12-21 热搜新增 55）"],
            ["贴吧语料", "58 条（4 主贴 + 54 回复）", ".workbuddy/m01/tieba_raw.json（热榜 2 话题 + 电影吧）"],
            ["话题", "72 个", ".workbuddy/m05/topics.json（含跨平台别名合并）"],
            ["风险榜单", "18 行", "大创网页/data/risk.json"],
            ["账号网络", "60 节点（可选 300 节点）", "data/graph.json、data/graph_300.json"],
            ["研判报告", "6 份 docx", "报告/ 目录（20261213 – 20261221）"],
            ["风格指纹向量", "虎扑 333 + 微博 38 位作者", ".workbuddy/m06/style_vectors.json（166 维）"],
        ],
        widths=[3.0, 4.0, 8.8], size=9,
    )

    doc.h2("1.4  六个页面一览")
    doc.table(
        ["页面", "文件", "核心内容"],
        [
            ["总览", "home.html", "今日态势 KPI、热门事件榜（实时/日/上升/平台）、预警、舆情趋势、专业指数、走向预测、账号网络、话题别名、跨平台事件"],
            ["研判台", "analysis.html", "风险榜单（全部/高危/中危）、筛选漏斗、预警与待核、现场采集、图片研判与批量导入、账号共现网络、口径与限制"],
            ["涉政频道", "political.html", "分来源统计、涉政-违法、分流规则与指标、涉政-观察、抽样复核按钮"],
            ["账号网络（图谱）", "graph.html", "共现网络（60/300 节点）、时间轴回放、账号画像、团伙层级图、簇解释、关键人位置、跨平台账号候选、语言变体"],
            ["研判报告", "report.html", "研判结论与重点账号（可跳画像/原帖/研判台）、报告文件与重新生成、预警话题、热门事件、报告结构"],
            ["法条检索", "legal.html", "按行为描述检索相关法条、法条索引"],
        ],
        widths=[2.4, 2.6, 10.8], size=9,
    )


def sec2(doc):
    doc.h1("02  使用前准备")
    doc.h2("2.1  运行环境")
    doc.table(
        ["项目", "要求 / 说明"],
        [
            ["操作系统", "Windows 10 / 11 64 位（当前部署环境）；Linux / macOS 亦可，命令同理"],
            ["Python", "当前部署使用 D:/python39/python.exe（Python 3.9）；README 推荐 3.10–3.12"],
            ["依赖库", "requirements.txt：fastapi、uvicorn、requests、numpy、pandas、scikit-learn、jieba、networkx、scipy、torch、transformers、scrapling、python-docx 等"],
            ["浏览器运行时", "Playwright Chromium（贴吧采集与登录会话需要）：python -m playwright install chromium"],
            ["GPU", "可选。仅重跑 Qwen3Guard 召回时需要；日常演示与页面浏览不需要"],
            ["网络", "GLM API（智谱开放平台）与平台采集需要外网；演示数据已预抓，断网也能渲染页面"],
        ],
        widths=[2.6, 12.2], size=9,
    )

    doc.h2("2.2  安装依赖")
    doc.code("""cd "D:/Cross-platform Tracking of Anonymous Cyberbullies"
pip install -r requirements.txt
python -m playwright install chromium

# torch 按本机 CUDA 版本安装（示例，CPU 版可省略 --index-url）
# pip install torch --index-url https://download.pytorch.org/whl/cu126""")
    doc.p("若使用托管环境，可把 `python` 换成 `D:/python39/python.exe`；本手册其余命令均用 `python` 代指同一解释器。")

    doc.h2("2.3  配置文件（两个文件，各管一摊）")
    doc.p("所有密钥与 Cookie 统一由 `config.py` 读取，优先级：`.env` → `supabase_config.json` → 系统环境变量。**两个文件都不进 Git 仓库**，只提交 `.env.example` 与 `supabase_config.example.json` 占位模板。")
    doc.h3(".env（复制 .env.example 后填写）")
    doc.table(
        ["键", "是否必填", "用途与填法"],
        [
            ["GLM_API_KEY", "现场判定 / 图片研判 / 报告必填", "智谱开放平台 Key；文本与视觉共用同一把"],
            ["GLM_BASE_URL", "默认即可", "https://open.bigmodel.cn/api/paas/v4"],
            ["GLM_MODEL_TEXT", "默认即可", "glm-4.7-flash（免费白名单，代码强制只允许免费模型）"],
            ["GLM_MODEL_VISION", "默认即可", "glm-4.6v-flash（图片理解）"],
            ["WEIBO_COOKIE", "可选（备用）", "微博 Cookie；采集脚本优先读 browser_state.json 的微博会话"],
            ["TIEBA_COOKIE", "贴吧采集必填", "贴吧 Cookie（含 BDUSS、STOKEN 等）；tieba_collect 会注入 Playwright 上下文"],
            ["REDDIT_PROXY", "可选", "仅 Reddit 采集中转用，本项目当前演示不依赖"],
        ],
        widths=[3.3, 4.2, 8.0], size=9,
    )
    doc.p("填法：等号后直接粘贴，不加引号、前后不留空格。填完执行 `python check_config.py` 自检（只显示前缀，不泄露完整值）。")
    doc.h3("supabase_config.json")
    doc.table(
        ["键", "说明"],
        [
            ["SUPABASE_URL", "Supabase 项目地址 https://<ref>.supabase.co"],
            ["SUPABASE_SECRET_KEY", "服务端密钥（等价旧版 service_role，绕过 RLS，只放后端）"],
            ["SUPABASE_PUBLISHABLE_KEY", "可公开密钥（受 RLS 限制，前端直连才用）"],
        ],
        widths=[4.6, 11.2], size=9,
    )
    doc.note("提示", "不配置 Supabase 也能看页面和跑本地文件版数据；只有媒体资产同步（/api/image/sync）、标签写回等 Supabase 相关功能需要它。当前 media_assets 表已建，标签表为 content_labels / recall_labels / model_outputs。")

    doc.h2("2.4  登录会话与 Cookie（采集前必做一次）")
    doc.bullet("**微博**：运行 `python browser_session_auto.py`（或 `python browser_session.py`）弹出可见浏览器，登录微博后把会话保存到 `.workbuddy/browser_state.json`。`weibo_collect.py` 用其中的微博域 Cookie 调 m.weibo.cn 接口（**不要用 .env 里旧的 WEIBO_COOKIE**，实测会返回 HTML 登录墙）。")
    doc.bullet("**贴吧**：`.env` 的 `TIEBA_COOKIE` 必须填；`tieba_collect.py` 启动时把它同时注入 `tieba.baidu.com` 与 `.baidu.com` 域，绕过「登录探索更多内容」限制。")
    doc.bullet("**验证**：运行 `python probe_platforms.py`，两行都是 PASS 才说明登录态有效：")
    doc.code("""python probe_platforms.py
# 期望输出：
# PASS  微博: 登录 uid=xxxxxxxx
# PASS  贴吧: 列表 N 帖；帖子页正文/回复可读（首屏回复 X 条，登录=是）""")
    doc.bullet("Cookie 过期（一般数天到数周）后重新跑 `browser_session_auto.py`／更新 `.env` 的 `TIEBA_COOKIE` 即可。被要求滑块验证时，在弹出浏览器里手动过一下。")

    doc.h2("2.5  召回模型与 API 说明")
    doc.p("本地召回层使用 Qwen3Guard-Gen-0.6B（约 1.5GB），只在**重跑召回**时需要；当前各结果文件（recall_labels 等）已落盘，不重跑召回则无需下载。下载方式（二选一）：")
    doc.code("""# HuggingFace 镜像
HF_ENDPOINT=https://hf-mirror.com python -c "from huggingface_hub import snapshot_download as s; s('Qwen/Qwen3Guard-Gen-0.6B', cache_dir='models/hf')"
# 或从 ModelScope 下载 Qwen/Qwen3Guard-Gen-0.6B 放到 models/hf/
# 下载后可用 python recall.py 验证本地召回层是否可加载""")
    doc.p("判定/视觉层使用智谱免费模型 `glm-4.7-flash` 与 `glm-4.6v-flash`（代码内置免费白名单校验）；免费接口偶发 1305/429/超时，脚本会等待重试，页面会给出中文提示。")

    doc.h2("2.6  启动前自检清单")
    doc.table(
        ["□", "检查项", "命令 / 判定标准"],
        [
            ["□", "配置是否存在且自检通过", "python check_config.py"],
            ["□", "采集登录态有效", "python probe_platforms.py → 微博、贴吧均 PASS"],
            ["□", "前端离线数据齐全", "python offline_check.py → 两个 PASS"],
            ["□", "全流程验收", "python acceptance_check.py → 总耗时 < 300s 且 PASS"],
            ["□", "服务健康", "浏览器打开 http://127.0.0.1:8011/api/health（或 8000）返回 JSON"],
            ["□", "断网可用", "直接双击 大创网页/home.html，能渲染表格与图表"],
        ],
        widths=[0.9, 5.0, 9.9], size=9,
    )


def sec3(doc):
    doc.h1("03  启动与访问")
    doc.h2("3.1  一键启动（最常用）")
    doc.code("""# 方式一：双击 start.bat
# 方式二：
python start.py              # 默认 8000 端口，启动后自动打开 http://127.0.0.1:8000/home.html
python start.py --port 8011  # 指定端口（当前常用 8011）""")
    doc.p("`start.py` 会检查 `.env` 与 `supabase_config.json` 是否存在，然后在当前终端拉起 uvicorn 后端并自动打开总览页；终端关闭即停止服务。")

    doc.h2("3.2  手动启动（演示时更稳）")
    doc.code("""D:/python39/python.exe -m uvicorn backend_api:app --host 127.0.0.1 --port 8011""")
    doc.p("首次启动因为导入 torch/transformers 约需 15–40 秒；以 `http://127.0.0.1:8011/api/health` 返回 JSON 为就绪标志。")
    doc.code("""# 就绪检查（返回 hupu_items / weibo_items / tieba_items / snapshot / data_files 等字段）
curl -s http://127.0.0.1:8011/api/health""")

    doc.h2("3.3  页面地址")
    doc.table(
        ["页面", "地址（端口按实际，示例 8011）"],
        [
            ["总览（首页）", "http://127.0.0.1:8011/home.html"],
            ["研判台", "http://127.0.0.1:8011/analysis.html"],
            ["涉政频道", "http://127.0.0.1:8011/political.html"],
            ["账号网络（图谱）", "http://127.0.0.1:8011/graph.html（300 节点：graph.html?nodes=300）"],
            ["研判报告", "http://127.0.0.1:8011/report.html"],
            ["法条检索", "http://127.0.0.1:8011/legal.html"],
            ["健康检查", "http://127.0.0.1:8011/api/health"],
        ],
        widths=[3.4, 12.4], size=9,
    )
    doc.p("访问 `http://127.0.0.1:端口/` 或 `/index.html` 会自动跳到首页。所有 HTML 响应带 no-cache 头，改了页面不会读到旧缓存；仍异常时按 Ctrl+F5 强刷。")

    doc.h2("3.4  数据加载与断网模式")
    doc.bullet("在线：页面启动时优先请求 `GET /api/webdata`（聚合 18 类实时数据），失败或 `file://` 打开时自动回退到 `大创网页/data/bundle.js`。")
    doc.bullet("断网：直接双击 `大创网页/home.html`（或任一页面）即可演示总览/研判台/图谱/涉政/报告；图表库 `data/echarts.min.js` 也本地化。")
    doc.bullet("现场采集、图片研判、涉政复核、重新生成报告需要后端在线，并在有网络/Key 时可用。")

    doc.h2("3.5  停止服务与端口清理")
    doc.code("""# 前台运行时：Ctrl+C
# 或按端口结束：
netstat -ano | findstr :8011
taskkill /PID <对应PID> /F""")
    doc.note("注意", "如果用后台方式启动，演示结束记得确认服务已停：`netstat -ano | findstr :8011` 无 LISTENING 即可。内置小时快照调度默认关闭（SNAPSHOT_SCHEDULE 不为 1 时不启动线程）。")


def sec4(doc):
    doc.h1("04  六个页面使用与演示要点")
    doc.p("所有页面共享统一侧栏（品牌「网暴监测预警平台」+ OBSERVER），从上到下依次为：总览、研判台、涉政频道、图谱、报告、法条检索。页面右下角可查看对应数据口径小字。")

    doc.h2("4.1  总览（home.html）")
    doc.p("**用途**：一屏看今日态势（全局风险与热点）。")
    doc.bullet("**今日态势 KPI**：核心规模、风险池、传播、预警等汇总数字（来源 /api/webdata 或 bundle）。")
    doc.bullet("**热门事件榜**：四个页签——实时榜 / 日榜 / 上升榜 / 平台榜；每个话题显示 HI 热度与五分量构成条（规模、参与、增速、扩散、互动）。操作：点页签切换。")
    doc.bullet("**预警**：红/橙/黄三级告警卡片（risk≥75/60/45 + 增速），可直接看到触发话题与风险分。")
    doc.bullet("**舆情趋势**：按小时对齐的话题热度变化曲线/表（依赖连续快照；无快照时展示说明）。")
    doc.bullet("**专业指数**：HI / 风险等指标构成的可视化拆解，用于解释「这个分数怎么来的」。")
    doc.bullet("**走向预测**：Logistic 饱和拟合表，列当前累计、观测点、+6h 区间、+24h 区间、拟合 RMSE；右上角标注回测结果 `回测 MAPE 29.2% · 区间覆盖 47.9%`，脚注说明是单批数据扩窗留出回测、非多日滚动。观测小时点 <4 的话题自动跳过并显示「暂无可拟合话题」。")
    doc.bullet("**账号网络**：节点/边/社区数/画像覆盖/最大簇摘要，引导去图谱页。")
    doc.bullet("**话题别名（跨平台归并）**：展示当前别名组（如「韦德儿子」合并虎扑/微博话题）。操作：填「规范事件名」+「关键词（逗号分隔）」→ 点「保存并重算」，后端调 `/api/topic/aliases` 并自动重跑 topic_engine + forecast，完成后页面刷新状态。演示时若不想等，可只展示已有别名组。")
    doc.bullet("**跨平台事件**：同一事件在虎扑/微博的命中/候选对照行。")
    doc.bullet("**重点账号（落地到人）**：把命中内容归并到账号，列出风险等级、人工研判结论、最高 CRI、命中标签、属地与命中节选；提供「画像 / 原帖 / 去研判」入口（画像会带 ?uid= 打开图谱页并展示该账号档案与命中记录）。")
    doc.bullet("**实时与链接**：热门事件榜的标题与「最近时间」都可点击直接打开原界面（虎扑原帖 / 微博搜索 / 贴吧原帖 / 跨平台话题原帖）；顶栏数据条数、「自动巡检 第 N 轮」、更新时间与侧栏三平台条数均随自动巡检实时变化；后台巡检完成后页面顶部出现「立即刷新」提示。")

    doc.h2("4.2  研判台（analysis.html）")
    doc.p("**用途**：单条内容研判与现场采集、图片研判的操作台。")
    doc.bullet("**风险榜单**：全部 / 高危 / 中危筛选按钮；表格列话题、平台、命中标签、风险分、等级等。")
    doc.bullet("**筛选漏斗**：采集总数 → 召回候选 → 判定命中 → 高危的逐级数量（KPI 卡片）。")
    doc.bullet("**预警与待核**：当前告警与等待人工核验的高风险项。")
    doc.bullet("**虎扑现场采集**：选板块（步行街主干道 / 影视区 / 篮球场 / 足球场）+ 帖子数（1–3）→ 点「开始采集」。真实抓取虎扑该板块热帖并跑本地召回 → 回复真实合并入库 hupu_raw.json → 自动重算话题/热度/预测/涉政/重点账号/报告/前端数据 → 4 秒后页面自动刷新；状态栏显示「新增入库 X 条、累计 Y 条、候选 Z 条、重算完成」。")
    doc.bullet("**一键话题采集（全平台）**：在采集面板顶部填话题关键词、勾选虎扑 / 微博 / 贴吧、填每平台帖数与回复数 →「一键采集全平台并更新」；后台依次搜索三平台、抓正文与回复并入库，随后自动重算全链路，按钮下方逐平台回显「成功/失败 · 新增 N 条 · 详情」与合计新增。")
    doc.bullet("**预警与待核（人工研判）**：每个账号条目前有「确认有问题 / 排除误报」按钮，处理后显示状态标签并可「撤销」；点击后写入 manual_reviews.json、刷新「重点账号」并给出「查看 xxx 画像 →」链接（跳图谱页 ?uid=）。研判结论同步体现在首页重点账号表、图谱画像与最新研判报告中。")
    doc.bullet("**微博 / 贴吧采集与自动更新**（网页主操作入口）：两块表单——微博填「热搜 / 页数 / 热评 / 关键词」，贴吧填「热榜 / 每源帖 / 回复 / 吧名」，点「采集微博并更新」或「采集贴吧并更新」即可；面板逐步显示任务日志（采集脚本 → topic_engine → forecast_backtest → forecast → political_channel → build_problem_accounts → make_report → export_web_data），全部完成后页面自动刷新。另有「重算全部数据」「重新登录（弹浏览器扫码）」「立即巡检（三平台热榜）」按钮。")
    doc.bullet("**图片研判**：拖入或选择一张图片 → 调用视觉模型（glm-4.6v-flash）输出描述 / 图中文字 / 有害线索 / 融合后的 R1–R5 提示；可勾选保存到媒体资产。支持批量导入目录生成队列（断点续跑，失败可重试）与「同步」按钮（写入 Supabase media_assets 表）。")
    doc.bullet("**账号共现网络**：权重前 60 节点缩略图，点击节点显示画像卡（与图谱页一致）。")
    doc.bullet("**口径与限制**：页面底部说明数据来源与指标口径（答辩被问时可直接指给评委看）。")

    doc.h2("4.3  涉政频道（political.html）")
    doc.bullet("**分来源统计**：虎扑 / 微博 / 遗留库 的总量、涉政数、涉政率、候选数、复核数；涉政与违规分开报。")
    doc.bullet("**涉政-违法**：人工复核中确认 R2/R3/R5 的条目（涉政 + 违法双标记）。")
    doc.bullet("**分流规则与指标**：说明涉政单列口径；`political_recall` 与 `political_false_positive` 在未人工标金标前显示为 —（null）并附说明，体现「不硬报数」。")
    doc.bullet("**最近复核结果（人工可改判）**：按复核时间倒序展示每次复核结论（模型复核 / 人工改判、角色、证据、时间），每条带「改判为违法（选 R2/R3/R5）」与「改判为不违法」按钮，点完立即重算分来源统计、涉政-违法与观察列表。")
    doc.bullet("**涉政-观察**：涉政频道里抽到的样本列表（未复核 + 复核后不构成违法），复核后的条目会带结论标签置顶显示、可直接改判，不再固定不变。")
    doc.bullet("**抽样复核**：点「复核下 3 条涉政」调用 `/api/political/review` → 对未复核涉政内容跑两阶段判定（限流/超时会中文提示稍后再试）。演示可先讲规则，再点一次按钮（网络允许时）。")

    doc.h2("4.4  账号网络 / 图谱（graph.html）")
    doc.p("**用途**：看「谁和谁在一起、谁是核心/中转、位置线索是什么、跨平台候选长什么样」。")
    doc.bullet("**共现网络**：按社区着色，默认 60 节点；页内可切换 300 节点视图（或直接打开 `graph.html?nodes=300`，加载 graph_300.json，约 2 秒）。")
    doc.bullet("**时间轴回放**：点「▶ 回放」按时间步长生长网络（graph_300.json 含 16 步时间轴）。")
    doc.bullet("**账号画像**：点击节点显示发帖数、语言特征（句长、拉丁比例）、位置证据（省份 + 置信 + 一致条数 + 作息 UTC + 置信/低样本标注 + 方言/自述/外链 + 冲突标记）、画像摘要。")
    doc.bullet("**团伙层级图 / 层级树**：核心层 / 中转层 / 外围层的层级视图与关键中转账号列表；簇解释卡片说明「为什么这群人在一起」。")
    doc.bullet("**关键人位置（IP 属地证据）**：按话题展示关键发声者属地 Top5、属地分布、关键发声者表；明确提示「属地只代表发帖出口，可能代理；时区作息 n<5 不输出、n<10 置信上限 0.4；冲突并列」。")
    doc.bullet("**跨平台账号候选**：当前 7 组候选，按「166 维风格指纹余弦 + 昵称 Jaccard」排序并给依据，卡片标明仅候选待核；口径脚注写明平台信号残余、不等于同一人。")
    doc.bullet("**语言变体**：方言/网络口语/偏繁体/常用表情/中英混写等标签统计。")

    doc.h2("4.5  研判报告（report.html）")
    doc.bullet("**研判结论 · 重点账号（落地到人）**：页面最上方列出全部命中归并账号的风险总览（账号/UID、风险等级、人工研判状态、最高 CRI、风险标签、属地、活跃时段/发帖、高频词、命中摘录），每行提供「画像 / 原帖 / 去研判」入口；顶部 chips 显示命中归并账号、高危、已确认/已排除/待研判数量，并与研判台人工研判实时联动。")
    doc.bullet("**报告文件**：列出 `报告/` 下全部 docx（显示大小与时间，可下载）；点「重新生成最新报告」调用 `POST /api/report/generate` → 运行 `scripts/make_report.py` 生成当天报告。")
    doc.bullet("**报告内容结构**：一、研判结论（优先处置账号 / 风险类型分布 / 人工研判记录）；二、重点账号与用户画像（账号风险总览 + 逐账号画像卡片：平台/发帖/板块/活跃高峰/平均长度/互动邻居/位置证据/高频词/命中证据/研判结论/原帖入口 + 跨平台线索）；三、预警、热点与走向预测（含涉政单列）；四、协同群体与账号网络；五、典型样本；六、方法与口径；七、局限与下一步。")
    doc.bullet("**话题预警 / 热门事件**：页面下方同步展示预警话题（等级/HI/话题风险/阶段/触发依据）与实时热度前 8 话题，点击标题跳原帖。")
    doc.bullet("说明：报告每处数字均由脚本从结果文件读取；研判台点击「确认有问题 / 排除误报」后，重新生成或自动巡检生成的报告会在 §1.3 与 §2 画像卡片中体现人工研判结论。")

    doc.h2("4.6  法条检索（legal.html）")
    doc.bullet("**行为描述检索**：在输入框输入行为描述（如「在社交平台公开发布某人家庭住址并煽动他人骚扰…」），点「检索」或回车，匹配相关法条；「清空」重置输入与结果。")
    doc.bullet("**法条索引**：列出内置法条目录（6 类），点击可展开/查看。")
    doc.bullet("该页为纯静态数据，断网可用。")


def sec5(doc):
    doc.h1("05  数据采集与更新操作")
    doc.p("日常使用**不需要敲命令**：配置好并启动服务后，打开研判台即可在网页上完成采集、保存与更新。本章第 5.1 节是网页操作（推荐）；命令行脚本仅作排障、批量或后台重算的备用手段。")

    doc.h2("5.1  网页操作（推荐，打开研判台即可用）")
    doc.p("入口：侧栏「研判台」→ 找到 **「微博 / 贴吧采集与自动更新」** 面板（位于「预警与待核」下方）。")
    doc.h3("操作步骤")
    doc.bullet("**微博采集**：填「热搜」（抓热搜前 N 条当关键词，0–20）、「页数」1–3、「热评」（每条微博抓前 K 条评论，0–20）；也可在「关键词」框填逗号分隔的关键词（两者至少填一项）→ 点 **「采集微博并更新」**。")
    doc.bullet("**贴吧采集**：填「热榜」（话题榜前 N 个，0–5）、「每源帖」（每个话题/吧取几个帖子，1–4）、「回复」（每帖最多回复楼层数，5–50）；也可在「吧名」框填逗号分隔的吧（如 电影,抗压背锅）→ 点 **「采集贴吧并更新」**。")
    doc.bullet("**自动过程**：点击后按钮进入任务状态，面板下方逐步出现日志：采集脚本 → `topic_engine`（话题/热度/榜单/预警）→ `forecast_backtest` → `forecast`（走向预测）→ `political_channel`（涉政统计）→ `export_web_data`（risk/graph/funnel + bundle.js）。每步显示耗时与结果。")
    doc.bullet("**自动保存与刷新**：采集结果自动按 `native_id` 合并写入 `.workbuddy/m01/weibo_raw.json`（或 `tieba_raw.json`），无需手动保存；全部步骤完成后顶部提示「已完成，2 秒后自动刷新页面」，刷新后总览/研判台/图谱/报告页读到的都是最新数据。")
    doc.bullet("**失败会明说**：任何一步失败，日志会标红显示失败步骤与原因，不会假装成功。例如微博登录态失效时会提示「请先运行 browser_session_auto.py 重新扫码登录微博」；已有任务在跑时再次点击会提示等待。")
    doc.bullet("**一键话题采集（全平台）**：填关键词、勾选平台、填每平台帖数与回复 →「一键采集全平台并更新」；完成后逐平台回显成功/失败与新增条数，并自动跑完整流水。")
    doc.bullet("**重算全部数据**：不重新采集，只重跑流水（话题/预测/涉政/重点账号/报告/前端数据），约 6 秒；适合改完别名、调整参数或只想刷新展示时使用。")
    doc.bullet("**立即巡检（三平台热榜）**：不等后台 15 分钟周期，马上执行一轮「虎扑热帖 + 贴吧热榜 + 微博热搜 → 全链路重算」，实时显示每平台状态，完成后自动刷新。")
    doc.bullet("**重新登录（弹浏览器扫码）**：微博 / 贴吧登录态过期时点此按钮——本机桌面会弹出 Chromium（browser_session_auto.py），在弹出的窗口里扫码登录微博并过贴吧验证即可，脚本每 5 秒自检、成功后自动保存会话并关闭（最多等 15 分钟）；任务结束后刷新页面就能继续采集。")
    doc.h3("网页按钮 ↔ 后端接口 ↔ 落盘文件")
    doc.table(
        ["页面按钮", "后端接口", "实际动作", "自动保存 / 更新"],
        [
            ["采集微博并更新", "POST /api/collect/weibo", "weibo_collect.py → 5 步流水", "weibo_raw.json、weibo_hot.json、topics/forecast/快照数据、bundle.js"],
            ["采集贴吧并更新", "POST /api/collect/tieba", "tieba_collect.py → 5 步流水", "tieba_raw.json、topics/forecast 等、bundle.js"],
            ["一键采集全平台并更新", "POST /api/collect/topic", "topic_collect.py（三平台搜索/抓取/入库）→ 全流水", "hupu_raw / weibo_raw / tieba_raw + topics/forecast/political/problem_accounts/报告/bundle"],
            ["重算全部数据", "POST /api/pipeline/refresh", "仅重算流水（含 build_problem_accounts、make_report）", "topics.json、forecast*.json、political.json、problem_accounts.json、报告、risk/graph/funnel、bundle.js"],
            ["立即巡检（三平台热榜）", "POST /api/auto/run + GET /api/auto/status", "虎扑热帖 + 贴吧热榜 + 微博热搜 → 全流水", "各 raw 文件、topics/forecast/...、auto_status.json"],
            ["重新登录（弹浏览器扫码）", "POST /api/session/relogin", "browser_session_auto.py：弹 Chromium 等待扫码/过验证（≤15 分钟）", "browser_state.json（微博/贴吧会话）"],
            ["任务进度（自动轮询）", "GET /api/job/{job_id}", "返回每一步 ok/耗时/日志", "—"],
        ],
        widths=[2.7, 4.0, 3.8, 5.3], size=8.8,
    )
    doc.note("注意（唯一前置）", "网页操作不需要懂脚本，但采集平台需要**有效登录态**：登录过期时点面板上的「重新登录（弹浏览器扫码）」按钮，在弹出的浏览器里扫码/过验证后自动保存；贴吧还需要 `.env` 里填好 `TIEBA_COOKIE`。登录态有效期内，之后全部操作都在网页点按钮完成。")

    doc.h2("5.2  命令行方式（备用：排障 / 批量 / 定时）")
    doc.p("网页按钮背后调用的就是下面这些脚本，参数含义与表单一致；适合后台定时或批量跑。")
    doc.code("""# 微博：热搜前 10 条当关键词，翻 1 页，每条微博抓前 10 条热评
python weibo_collect.py --hot 10 --pages 1 --comments 10
python weibo_collect.py --queries 库里复出,韦德儿子 --pages 2

# 贴吧：热榜前 2 个话题，每话题 2 帖，每帖最多 20 条回复
python tieba_collect.py --hot-topics 2 --threads-per 2 --max-replies 20
python tieba_collect.py --bars 电影,抗压背锅 --threads-per 3 --max-replies 20""")
    doc.table(
        ["脚本 / 参数", "默认", "说明"],
        [
            ["weibo_collect.py --hot N", "0", "拉实时热搜前 N 条加入搜索关键词，热搜存 weibo_hot.json"],
            ["--queries 词1,词2", "空", "指定搜索关键词（与 --hot 至少给一个；都不给用默认 4 个）"],
            ["--pages", "2", "每个关键词翻几页搜索结果（网页默认 1）"],
            ["--comments K", "0", "每条微博抓前 K 条热评（hotflow 接口），存 hot_comments"],
            ["--max-comment-posts", "20", "本次最多给多少条微博抓热评（网页固定 10）"],
            ["tieba_collect.py --hot-topics N", "0", "热榜话题前 N 个：话题页 → 帖子链接 → 正文/回复"],
            ["--bars 吧名,吧名", "空", "按吧名采集：吧列表 → 帖子 → 正文/回复"],
            ["--threads-per", "3", "每个话题/吧最多取几个帖子（网页默认 1）"],
            ["--max-replies", "20", "每帖最多回复楼层数（网页默认 15）"],
            ["--sleep", "1.2", "翻页/切帖间隔秒数（网页采集固定 0.8）"],
        ],
        widths=[4.8, 1.3, 9.7], size=8.8,
    )
    doc.p("贴吧实现要点：Playwright 无头 Chromium（带 `browser_state.json` + 注入 `.env` 的 `TIEBA_COOKIE`）→ 访问热榜话题页或吧列表取帖链 → 帖子页解析 `.pb-title / .pb-content-wrap / .pb-comment-item`，对虚拟列表逐屏滚动累积、按 `data-id`/楼层去重；日期兼容 `YYYY-MM-DD`、`MM-DD`、今天/昨天、相对时间；作者 uid 取 `home/main?id=tb.1.xxx`。不要用 requests/Scrapling 直连贴吧（本机 TLS 会被重置/超时）。")

    doc.h2("5.3  虎扑现场采集与一键演示（演示用）")
    doc.bullet("研判台「现场采集」：选板块（步行街 / 影视区 / 篮球场 / 足球场）+ 帖子数（1–3）→「开始采集」，实时抓虎扑并跑本地召回，返回候选列表；**它是实时召回演示，不写主库**（不会污染已人工核验的榜单）。")
    doc.code("""python demo.py --fast              # 采集 + 召回，约 10 秒
python demo.py --board yingshi     # 带判定，约 1–3 分钟（受免费接口限流影响）
python scripts/hupu_collect.py     # 虎扑采集脚本（板块热帖 + 回复）""")

    doc.h2("5.4  图片研判与媒体资产（网页 + 批量备用）")
    doc.bullet("网页：研判台「图片研判」拖入单张图片 → 立即显示描述/OCR/线索/R1–R5 融合结果（自动保存到媒体资产库）；「批量导入（多选）」可一次选多张，逐张识别入队。")
    doc.code("""python image_queue.py --dir 图片目录 --limit 10   # 目录批量：逐张分析、每张落盘（断点续跑）
python image_queue.py --dir 图片目录 --retry-failed
python image_queue.py --list                     # 队列状态
python image_queue.py --sync                     # 同步到 Supabase media_assets 表""")

    doc.h2("5.5  采集后的重算流水")
    doc.bullet("**网页方式**：采集后已自动执行，无需任何手动步骤；只想刷新数据时点「重算全部数据」。")
    doc.bullet("**命令行方式**（等价，用于后台/排障）：")
    doc.code("""python topic_engine.py        # 话题 + HI 五分量 + 四榜单 + 话题风险 + 预警
python forecast_backtest.py   # 扩窗留出回测（更新回测数字）
python forecast.py            # Logistic 走向预测 + 写 forecast_log.jsonl
python trend_live.py          # 同范围连续快照趋势（有快照时）
python political_channel.py   # 涉政频道统计
python scripts/make_report.py # 生成当天研判报告 docx
python scripts/export_web_data.py  # 导出 risk/graph/funnel + bundle.js""")
    doc.p("若改动涉及账号网络 / 画像 / 风格指纹，再按需重跑：`graph_hupu.py`、`groups.py`、`cluster_explain.py`、`language_style.py`、`account_profile.py`、`style_fingerprint.py`、`account_match.py`，最后 `scripts/export_web_data.py`。")

    doc.h2("5.7  后台自动巡检（启动即运行）")
    doc.p("系统为实时监测而设计：**服务启动后后台线程自动运行**，默认启动约 6 秒后执行第一轮，此后每 15 分钟一轮（环境变量 AUTO_REFRESH_MIN 调间隔、AUTO_MONITOR=0 关闭、AUTO_FIRST_DELAY 调首轮延迟）。每轮依次：")
    doc.bullet("虎扑热帖增量（scripts/hupu_hot_refresh.py：bxj / yingshi / all-nba 当前热帖 → 合并 hupu_raw.json）；贴吧热榜（tieba_collect.py --hot-topics 1）；微博热搜（weibo_collect.py --hot 5，登录失效时该源失败并记录原因，不影响其它源）。")
    doc.bullet("随后自动执行完整流水：topic_engine → forecast_backtest → forecast → political_channel → build_problem_accounts → make_report → export_web_data，因此话题榜、HI/专业指数、预警、走向预测、涉政统计、重点账号、研判报告与页面数据都随巡检更新。")
    doc.bullet("巡检状态写入 .workbuddy/m01/auto_status.json；首页顶栏显示「自动巡检 每 15 分钟 · 第 N 轮（运行中）」与「数据更新 时间」，巡检完成后出现横幅「后台巡检已更新数据 · 立即刷新」。也可在研判台/接口手动触发。验收自检设置 AUTO_MONITOR=0 避免并发改写。")

    doc.h2("5.8  定时快照与动态阈值")
    doc.bullet("命令行手动采一次：`python snapshot_job.py --once`（固定话题集，保证相邻快照可比；输出 `.workbuddy/m05/snapshots.jsonl`）。")
    doc.bullet("后端内置小时快照调度默认关闭；需要时设置环境变量再启动：`SNAPSHOT_SCHEDULE=1`、`SNAPSHOT_UNTIL=\"2026-12-22 08:00\"`（到点自动停）。`GET /api/snapshot/status` 看运行状态。")
    doc.bullet("动态阈值：话题 HI 历史 P95（样本不足 20 回退截面 P95）。")


def sec6(doc):
    doc.h1("06  答辩演示脚本（5–8 分钟）")
    doc.h2("6.1  演示前 5 分钟自检")
    doc.code("""python probe_platforms.py     # 两行 PASS
python offline_check.py       # 两个 PASS
python acceptance_check.py    # 总耗时 < 300s 且 PASS
# 启动服务并确认就绪
D:/python39/python.exe -m uvicorn backend_api:app --host 127.0.0.1 --port 8011
curl -s http://127.0.0.1:8011/api/health""")
    doc.h2("6.2  推荐演示路线")
    doc.table(
        ["步骤", "操作", "讲解要点（一句话）", "预期画面"],
        [
            ["1", "打开 home.html", "平台定位：以网暴为核心（R1–R5），涉政单列不混违规；数据 1846+298+58", "总览 KPI 与侧栏六页"],
            ["2", "总览：四榜单页签、预警、专业指数", "HI 五分量可解释；话题风险 = 0.5max+0.3P90+0.2HI；三级预警", "榜单构成条、红橙黄告警"],
            ["3", "总览：走向预测", "Logistic + 区间；如实说明回测 MAPE 29.2%、覆盖 47.9%（t 区间 68.8%）、不如持平基线", "预测表与顶部回测标签"],
            ["4", "总览：话题别名", "跨平台同名事件可合并重算（演示可点保存，或只展示已有别名）", "别名标签、重算完成提示"],
            ["5", "研判台：现场采集 / 风险榜单", "选「影视区」1 帖开始采集；或直接展示风险榜与漏斗（不冒险等接口）", "进度条与候选列表"],
            ["6", "研判台：图片研判", "拖入截图 → 描述/OCR/线索/R1–R5 融合；可讲批量队列与 Supabase 同步", "图片结果卡与线索引用"],
            ["7", "涉政频道：规则 + 抽样复核", "涉政单列规则；召回率/误报率未标金标前为 —，不硬报数", "分来源统计、复核按钮"],
            ["8", "图谱：节点画像 → 300 节点 → 回放 → 层级图", "同帖共现、Louvain 社区、核心/中转/外围；位置证据与冲突并列；跨平台 7 组候选仅线索", "图谱、画像卡、层级树、时间轴"],
            ["9", "报告 → 重新生成 / 下载；法条检索", "报告数字全部实跑；法条按行为描述检索", "报告列表新增最新 docx"],
            ["10", "断网演示：双击 大创网页/home.html", "页面全部本地 bundle.js 渲染，不依赖后端与外网", "断网下总览/图谱仍可看"],
        ],
        widths=[1.2, 4.2, 6.6, 3.8], size=8.8,
    )

    doc.h2("6.3  常见提问口径（建议直接照此回答）")
    doc.table(
        ["可能的提问", "建议回答口径"],
        [
            ["数据量为什么只有几千条？", "受平台反爬与登录门槛限制，本批为虎扑 1846 + 微博 298 + 贴吧 58 条真实公开数据；扩采受配额约束，已如实写进局限；系统重方法与闭环，不靠堆量。"],
            ["为什么不用 BERT 了？", "自训 BERT 在真实语料误报率约 60%（训练标签空间偏群体歧视），已降为对照基线（metrics_v1 保留数据）；改为本地召回 Qwen3Guard 先筛候选 + GLM 两段判定。"],
            ["涉政为什么不算违规？", "涉政 ≠ 违规：涉政内容单列观察、不计入 CRI，只有人工复核出 R2/R3/R5 才进「涉政-违法」，避免把正常讨论当网暴。"],
            ["预测准不准？", "诚实说：单批数据扩窗回测 15 话题 48 窗口，MAPE 29.2%，但 WMAPE 16.9% 不如持平基线 12.4%，区间覆盖 47.9%（标准 t 预测区间 68.8%）未达 70%；+24h 与多日滚动回测需积累历史快照。我们不把未达标包装成通过。"],
            ["能定位到具体的人吗？", "不能也不做：位置只到省级 IP 属地，标注「发帖出口、可能代理」，弱证据不输出省份；跨平台候选只给弱线索（7 组），明确「不等于同一人」，需人工核验。"],
            ["为什么不存数据库？", "预测/展示依赖的是带时间的数据与历史累积，本地 JSON + JSONL 快照即可支撑（Supabase 仅存标签与媒体资产）。数据库解决多日增量与多人共享，不影响当前演示闭环。"],
            ["图片怎么判？", "图片只作辅助证据：视觉模型输出描述/OCR/线索，线索须能引用图中文字，再确定性映射到 R1–R5；不替代文本判定。"],
            ["数据合规吗？", "只用公开页面；不抓取私密内容；位置脱敏到省级；采集有节流；仅用于教学科研。"],
        ],
        widths=[4.2, 11.6], size=8.8,
    )


def sec7(doc):
    doc.h1("07  配置与参数速查表")
    doc.h2("7.1  环境变量与运行参数")
    doc.table(
        ["项", "取值 / 默认", "作用"],
        [
            ["start.py --port", "8000", "一键启动端口"],
            ["uvicorn --port", "8011（示例）", "手动启动端口"],
            ["SNAPSHOT_SCHEDULE", "0 / 1", "为 1 时后端启动内置小时快照线程"],
            ["SNAPSHOT_UNTIL", "如 2026-12-22 08:00", "快照线程的到期时间，过点自停"],
            ["GLM_MODEL_TEXT / VISION", "glm-4.7-flash / glm-4.6v-flash", "免费白名单模型；填其他模型代码会拒绝调用"],
            ["NO_PROXY", "supabase.co / bigmodel.cn / 微博 / 贴吧 / 虎扑 / 水木", "config.py 自动加入直连名单；Reddit 才走 REDDIT_PROXY"],
        ],
        widths=[3.8, 4.8, 7.2], size=9,
    )
    doc.h2("7.2  常用脚本速查")
    doc.table(
        ["命令", "作用"],
        [
            ["python check_config.py", "检查 .env / supabase_config 是否就绪（只显示前缀）"],
            ["python probe_platforms.py", "微博、贴吧登录态探测"],
            ["python browser_session_auto.py", "弹出浏览器登录微博/贴吧并保存会话"],
            ["python weibo_collect.py --hot 10 --comments 10", "微博热搜 + 微博 + 热评采集"],
            ["python tieba_collect.py --hot-topics 2 --threads-per 2", "贴吧热榜话题 → 帖子正文 + 回复"],
            ["python demo.py --fast", "一键演示（采集 + 召回）"],
            ["python image_queue.py --dir <目录>", "图片批量队列分析"],
            ["python topic_engine.py", "话题 / 热度 / 榜单 / 风险 / 预警重算"],
            ["python forecast.py / forecast_backtest.py", "预测与回测"],
            ["python location_evidence.py", "位置证据与冲突"],
            ["python political_channel.py / political_review.py --limit 3", "涉政统计 / 抽样复核"],
            ["python style_fingerprint.py / account_match.py", "166 维风格指纹 / 跨平台候选"],
            ["python scripts/make_report.py", "生成研判报告 docx"],
            ["python scripts/export_web_data.py", "导出前端静态数据与 bundle.js"],
            ["python offline_check.py / acceptance_check.py", "离线自检 / 全流程验收"],
        ],
        widths=[6.6, 9.2], size=8.8,
    )


def sec8(doc):
    doc.h1("08  常见问题排查（FAQ）")
    doc.table(
        ["现象", "可能原因", "处理办法"],
        [
            ["启动时提示缺少配置", ".env 或 supabase_config.json 不存在", "复制 .env.example 为 .env 并填好；或直接设置环境变量 SUPABASE_URL。仅看页面也可手动 uvicorn 跳过 start.py 检查。"],
            ["页面空白 / 数据为空", "数据文件未生成，或访问的是 file:// 且没有 bundle.js", "先跑 scripts/export_web_data.py；在线页面先看 /api/webdata 是否 200；缺哪个文件按脚本报错补跑对应脚本。"],
            ["页面还是旧版 / 法条页没更新", "浏览器缓存", "HTML 已带 no-cache；仍异常按 Ctrl+F5 强刷。"],
            ["现场采集/图片研判点不动或 Failed to fetch", "后端没启动或端口不一致（如页面 8011、后端 8000）", "确认 uvicorn 在运行且页面地址端口与后端一致；必要时独立终端手动启动。"],
            ["图片研判报 GLM 错误", "免费接口 1305/429/超时", "脚本会自动重试；页面提示稍后再试；不要并发多张，错开时间。"],
            ["微博采集拿到 HTML 而不是数据", "用了 .env 里过期的 WEIBO_COOKIE 或会话失效", "跑 browser_session_auto.py 重新保存 browser_state.json；确认 probe_platforms.py 微博 PASS。"],
            ["贴吧采集失败 / 无正文", "TIEBA_COOKIE 未填或过期；页面改版；代理干扰", "填/更新 .env 的 TIEBA_COOKIE；先跑 probe_platforms.py；不要用 requests/Scrapling 直连（会被 TLS 重置），用 tieba_collect.py。"],
            ["贴吧出现「登录探索更多内容」", "浏览器上下文没带上 BDUSS（未注入成功）", "确认 .env 里 TIEBA_COOKIE 完整（含 BDUSS=、STOKEN=）；重跑 probe_platforms.py 看「登录=是」。"],
            ["预测表为空 / 趋势为空", "话题不足 4 个观测小时点；或没有连续快照", "属正常降级；扩大采集或积累快照后再看。走向预测页会写明原因。"],
            ["报告生成失败 / 无新文件", "make_report.py 报错（缺数据文件或依赖）；或端口/权限", "看终端报错；确认报告目录可写、python-docx 已装；单独跑 python scripts/make_report.py 定位。"],
            ["新装机器 playwright 报缺浏览器", "未安装 Chromium", "python -m playwright install chromium"],
            ["离线打开图表空白", "bundle.js 或 echarts.min.js 缺失", "在项目目录运行 scripts/export_web_data.py；确认大创网页/data 下文件存在。"],
        ],
        widths=[3.9, 4.6, 7.3], size=8.8,
    )


def sec9(doc):
    doc.h1("09  数据文件与目录说明")
    doc.table(
        ["路径", "内容 / 生成脚本"],
        [
            [".workbuddy/m01/hupu_raw.json", "虎扑回复语料（1846 条），hupu 采集脚本 / 现场采集写入"],
            [".workbuddy/m01/weibo_raw.json", "微博语料（298 条，含 hot_comments 热评字段）"],
            [".workbuddy/m01/weibo_hot.json", "最近一次微博热搜榜（weibo_collect.py --hot 生成）"],
            [".workbuddy/m01/tieba_raw.json", "贴吧主贴 + 回复（58 条），tieba_collect.py 合并写入"],
            [".workbuddy/m01/recall.json / hupu_recall.json", "Qwen3Guard 召回结果（不写主标签）"],
            [".workbuddy/m05/topics.json", "话题、HI 五分量、话题风险（topic_engine.py）"],
            [".workbuddy/m05/forecast.json / forecast_log.jsonl", "走向预测结果 + 每次预测日志"],
            [".workbuddy/m05/forecast_backtest.json", "扩窗留出回测明细与局限（forecast_backtest.py）"],
            [".workbuddy/m05/hi_history.jsonl / snapshots.jsonl", "HI 历史阈值样本 / 固定话题集快照"],
            [".workbuddy/m06/style.json / style_vectors.json", "166 维风格指纹检验结果 / 作者向量"],
            [".workbuddy/m07/account_candidates.json", "跨平台候选对（account_match.py）"],
            [".workbuddy/m08/political.json / metrics_v1.json", "涉政频道统计 / 指标冻结 v1"],
            [".workbuddy/m09/loc_evidence.json / province_prob.json / language.json", "位置证据 / 无 IP 省份概率与伪真值 / 语言变体"],
            [".workbuddy/m04/media_assets.json", "图片资产队列本地存储（可同步 Supabase media_assets 表）"],
            ["大创网页/data/risk.json、graph.json、graph_300.json、funnel.json", "前端静态数据（export_web_data.py 导出）"],
            ["大创网页/data/bundle.js、echarts.min.js", "离线数据包与本地图表库"],
            ["报告/*.docx", "研判报告（scripts/make_report.py 生成）"],
            ["backend_api.py", "FastAPI 后端与全部 API；前端文件由它挂载 /data /assets /reports"],
        ],
        widths=[5.8, 10.0], size=8.8,
    )


def sec10(doc):
    doc.h1("10  已知局限、合规口径与诚实清单")
    doc.p("本系统强调「不夸大、不编造」，答辩时建议主动说明以下边界与未完成项，被问到时可与系统内的说明一致：")
    doc.h2("10.1  已做但实测未达标 / 负结果（已如实写入数据文件）")
    doc.bullet("**M6 风格指纹**：按规划 §8.3 明细实现 166 维（规划标题写 180，明细相加为 166，未硬凑）。平台分类 AUC = 0.9027（158 维纯文本）/ 0.9271（含互动），**高于 ≤0.65 的目标**；同作者奇偶两半余弦 0.635>随机 P95 0.258（通过），前后分批 0.230 未过；跨平台候选压缩率 52/12654=0.411%≤1%（通过）。说明同作者风格稳定，但平台信号未完全去除。")
    doc.bullet("**M9 无 IP 省份概率**：藏起 IP 后 Top1 16%、Top3 26%，与人口先验基线（恒猜广东 16%、广东/山东/河南 26%）完全相同；100 个测试账号里只有 20 个有非先验证据。结论：弱证据不足以出省份结论，页面保持「不输出单一省份」。")
    doc.bullet("**预测回测**：单批数据扩窗留出（视界 6h，15 话题/48 窗口）MAPE 29.2%（≤30% 勉强），但 WMAPE 16.9% 不如持平基线 12.4%；覆盖率 47.9%，标准 t 预测区间 68.8%，仍低于 70% 目标。+24h 与多日滚动回测需积累快照，当前 non 多日。")
    doc.bullet("**M7 跨平台候选**：仅为弱线索（7 组，最高指纹余弦 0.41，综合 0.31），不可作同一人结论；缺少可靠真值对，P@10 等指标未做。")
    doc.h2("10.2  未做 / 待数据 / 待人工项")
    doc.bullet("扩采至 1.2 万条 / 1500 作者（当前 虎扑 1846 + 微博 298 + 贴吧 58），受平台配额与登录约束；漏检率 n=200、kappa（M3/M8 人工核验）、话题切分抽 20 人工核对、风险榜抽 20 人工看、图片 100 张测试集 OCR CER、涉政召回率/误报率、位置伪真值（词表不足）等均未做，系统对应字段留空或标注 —。")
    doc.bullet("答辩演示稿 / 讲解稿按用户要求暂缓。")
    doc.h2("10.3  数据与合规口径")
    doc.bullet("仅采集公开页面内容；不涉及私密信息；位置信息仅使用平台公示的省级 IP 属地，并标注可被代理掩盖；弱证据不输出省份；跨平台匹配只给候选、不下同一人结论；采集设节流；仅用于教学与科研。")
    doc.bullet("系统不提供对个人的定向追踪或身份还原能力；位置证据、团伙层级、画像均以「证据 + 局限」并列展示。")


def sec11(doc):
    doc.h1("11  附录：接口速查与修订记录")
    doc.h2("11.1  主要接口（GET 除注明外）")
    doc.table(
        ["接口", "方法", "用途"],
        [
            ["/api/webdata", "GET", "前端实时聚合数据（18 类；页面在线优先读取）"],
            ["/api/health", "GET", "数据量、快照状态、数据文件存在性"],
            ["/api/risk /api/topics /api/graph /api/funnel", "GET", "风险榜 / 话题 / 图谱 / 筛选漏斗"],
            ["/api/forecast /api/trend", "GET", "走向预测 / 同范围趋势"],
            ["/api/location /api/province_prob", "GET", "位置证据 / 无 IP 省份概率"],
            ["/api/political", "GET", "涉政频道统计"],
            ["/api/political/review", "POST", "涉政内容抽样复核（跑两阶段判定）"],
            ["/api/topic/aliases", "GET / POST", "查看 / 保存话题别名并重算话题与预测"],
            ["/api/image", "POST", "图片理解（base64；save=true 存媒体资产并同步）"],
            ["/api/image/assets /api/image/sync", "GET / POST", "媒体资产列表 / 同步 Supabase media_assets"],
            ["/api/reports /api/report/generate", "GET / POST", "报告列表 / 生成最新研判报告"],
            ["/api/style /api/account-candidates", "GET", "风格指纹 / 跨平台候选"],
            ["/api/snapshot/status /api/snapshot/run", "GET / POST", "快照状态 / 立即采一次快照"],
            ["/api/collect", "POST", "现场采集（研判台「开始采集」）"],
        ],
        widths=[5.6, 1.8, 8.4], size=8.8,
    )
    doc.h2("11.2  修订记录")
    doc.table(
        ["版本", "日期", "说明"],
        [
            ["v2.0", "2026-12-21", "按仓库 commit 0482a89 及之后实况编写：六页功能、采集（微博热搜/热评、贴吧 Playwright + Cookie）、M7 切风格指纹、三项未达标/负结果如实记录、FAQ 与演示脚本"],
        ],
        widths=[1.8, 2.4, 13.4], size=9,
    )
    doc.p("—— 文档完 ——", color=C_MUT, align=WD_ALIGN_PARAGRAPH.CENTER)


def main():
    d = Doc()
    cover(d)
    toc(d)
    sec1(d)
    sec2(d)
    sec3(d)
    sec4(d)
    sec5(d)
    sec6(d)
    sec7(d)
    sec8(d)
    sec9(d)
    sec10(d)
    sec11(d)
    d.save(OUT)
    print("saved:", os.path.abspath(OUT), os.path.getsize(OUT) // 1024, "KB")


if __name__ == "__main__":
    main()
