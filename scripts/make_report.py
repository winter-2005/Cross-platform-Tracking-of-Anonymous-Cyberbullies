"""生成研判报告 docx（M8）：以研判结论与重点账号画像为主体，数据全部来自本地实跑结果。"""

import collections
import csv
import json
import os
from datetime import date, datetime

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

OUT_DIR = "报告"
RISK = "大创网页/data/risk.json"
LABELS = ".workbuddy/m01/hupu_labels_all.csv"
GRAPH = ".workbuddy/m01/graph_hupu.json"
PROBLEM = ".workbuddy/m01/problem_accounts.json"
PROFILES = ".workbuddy/m01/profiles.json"
LOC = ".workbuddy/m09/loc_evidence.json"
TOPICS = ".workbuddy/m05/topics.json"
FORECAST = ".workbuddy/m05/forecast.json"
POLITICAL = ".workbuddy/m08/political.json"
CLUSTERS = ".workbuddy/m01/cluster_explain.json"
CANDIDATES = ".workbuddy/m07/account_candidates.json"
METRICS = ".workbuddy/m08/metrics_v1.json"
REVIEWS = ".workbuddy/m01/manual_reviews.json"

LABEL_NAMES = {
    "R1": "人身攻击与隐私侵害",
    "R2": "威胁与组织化煽动",
    "R3": "造谣与不实信息",
    "R4": "群体对立与歧视",
    "R5": "涉警涉法攻击性表达",
}
DEC_CN = {"confirmed": "已确认", "rejected": "已排除", "pending": "待研判"}


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def set_font(run, name="宋体", size=11, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if color:
        run.font.color.rgb = RGBColor(*color)


def h(doc, text, level=1):
    p = doc.add_paragraph()
    run = p.add_run(text)
    set_font(run, "黑体", 15 if level == 1 else (12.5 if level == 2 else 11), True,
             (0x1F, 0x29, 0x37))
    p.paragraph_format.space_before = Pt(14 if level in (1, 2) else 9)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.keep_with_next = True
    return p


def para(doc, text, size=11, indent=True, color=None, bold=False):
    p = doc.add_paragraph()
    run = p.add_run(text)
    set_font(run, "宋体", size, bold, color)
    if indent:
        p.paragraph_format.first_line_indent = Pt(22)
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.space_after = Pt(4)
    return p


def note(doc, text):
    p = doc.add_paragraph()
    run = p.add_run(text)
    set_font(run, "宋体", 9, False, (0x6B, 0x72, 0x80))
    p.paragraph_format.space_after = Pt(4)
    return p


def bullet(doc, text, size=10):
    p = doc.add_paragraph(style="List Bullet")
    run = p.add_run(text)
    set_font(run, "宋体", size)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.3
    return p


def shade(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def table(doc, headers, rows, widths=None, size=9.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, x in enumerate(headers):
        hdr[i].text = ""
        run = hdr[i].paragraphs[0].add_run(str(x))
        set_font(run, "黑体", 9.5, True)
        hdr[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        shade(hdr[i], "E8EEF5")
    for row in rows:
        cells = t.add_row().cells
        for i, x in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(x))
            set_font(run, "宋体", size)
        trPr = t.rows[-1]._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit")
        cs.set(qn("w:val"), "true")
        trPr.append(cs)
    tPr = t._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tPr.append(layout)
    mar = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), "57")
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tPr.append(mar)
    if widths:
        for i, w in enumerate(widths):
            t.columns[i].width = Pt(w)
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Pt(w)
    return t


def label_text(labels):
    return "/".join(labels) if labels else "—"


def label_full(labels):
    return " / ".join(f"{x} {LABEL_NAMES.get(x, '')}".strip() for x in labels) if labels else "—"


def boards_text(boards, limit=3):
    if not boards:
        return "—"
    return "、".join(f"{k}×{v}" for k, v in sorted(boards.items(), key=lambda kv: -kv[1])[:limit])


def main():
    risk = load(RISK, [])
    weibo = load(".workbuddy/m01/weibo_raw.json", [])
    hupu = load(".workbuddy/m01/hupu_raw.json", [])
    tieba = load(".workbuddy/m01/tieba_raw.json", [])
    proba = load(PROBLEM, {"summary": {}, "accounts": [], "resolved": []})
    accs = proba.get("accounts") or []
    resolved = proba.get("resolved") or []
    all_accs = accs + resolved
    sm = proba.get("summary") or {}
    profiles = {p["uid"]: p for p in load(PROFILES, []) if p.get("uid")}
    loc_map = {a["uid"]: a for a in (load(LOC, {}).get("accounts") or []) if a.get("uid")}
    topics_d = load(TOPICS, {"topics": [], "alerts": [], "leaderboards": {}})
    topics = topics_d.get("topics") or []
    alerts = topics_d.get("alerts") or []
    fc = load(FORECAST, {})
    pol = load(POLITICAL, {})
    clusters = (load(CLUSTERS, {}) or {}).get("clusters") or []
    cand = (load(CANDIDATES, {}) or {}).get("pairs") or []
    metrics = load(METRICS, {})
    reviews = load(REVIEWS, {})
    graph = load(GRAPH, {})

    verified = [r for r in risk if r.get("verified")]
    high = [r for r in risk if r.get("cri", 0) >= 75]
    cats = collections.Counter(l for r in risk for l in (r.get("labels") or []))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Pt(64)
    sec.top_margin = sec.bottom_margin = Pt(56)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("跨平台匿名网暴监测与预警系统\n研判报告")
    set_font(run, "黑体", 20, True, (0x1F, 0x29, 0x37))

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{date.today().isoformat()} · 数据范围：虎扑 {len(hupu)} / 微博 {len(weibo)} / 贴吧 {len(tieba)} 条公开内容 · 生成时间 {now}")
    set_font(run, "宋体", 9, False, (0x6B, 0x72, 0x80))

    # ======================= 一、研判结论 =======================
    h(doc, "一、研判结论")
    warn = collections.Counter(a.get("level") for a in alerts)
    pol_src = pol.get("sources") or {}
    pol_n = sum((pol_src.get(k, {}).get("political") or 0) for k in ("hupu", "weibo"))
    para(doc,
         f"本期在虎扑 {len(hupu)} 条、微博 {len(weibo)} 条、贴吧 {len(tieba)} 条公开内容中，模型判定命中 {len(risk)} 条"
         f"（其中 CRI ≥ 75 的高危内容 {len(high)} 条），归并到 {sm.get('total_accounts', len(all_accs))} 个账号；"
         f"其中高危 {sm.get('high_all', sm.get('high', 0))} 个。人工研判进展：已确认 {sm.get('confirmed', 0)} 个、"
         f"已排除 {sm.get('rejected', 0)} 个、待研判 {sm.get('pending', 0)} 个。"
         f"当前触发话题预警 {len(alerts)} 条（红 {warn.get('红', 0)} / 橙 {warn.get('橙', 0)} / 黄 {warn.get('黄', 0)}）。"
         f"涉政内容单列观察 {pol_n} 条，经复核构成违法 {len(pol.get('violation') or [])} 条，不计入 R1–R5 与 CRI。")
    para(doc,
         "说明：命中为模型判定结果（精确率约 50%），不是最终定性；账号级结论以「人工研判」栏为准。"
         "账号名为平台公开昵称（仅用于账号标识，不还原真实身份）。")

    h(doc, "1.1 优先处置账号（按最高 CRI 排序）", 2)
    prio = sorted(accs, key=lambda a: (-float(a.get("max_cri") or 0), -int(a.get("hit_count") or 0)))
    rows = []
    for i, a in enumerate(prio[:8], 1):
        labs = list((a.get("labels") or {}).keys())
        rows.append([
            i, f"{a.get('name', '')}（{a.get('uid', '')}）", a.get("risk_level", ""),
            f"{float(a.get('max_cri') or 0):.1f}", label_full(labs),
            f"{a.get('hit_count', 0)} 条", a.get("ip") or "—",
            DEC_CN.get(a.get("decision"), "待研判"),
        ])
    if rows:
        table(doc, ["#", "账号 / UID", "风险", "最高 CRI", "命中问题", "命中", "属地", "人工研判"], rows,
              widths=[16, 126, 30, 44, 108, 30, 36, 62], size=8.4)
        note(doc, "「命中」为命中条目数；「人工研判」为研判台确认/排除后的结论，未确认的账号一律标待研判。")
    else:
        para(doc, "暂无命中账号。")

    h(doc, "1.2 风险类型分布", 2)
    total_hits = sum(cats.values()) or 1
    rows = []
    for code in ("R1", "R2", "R3", "R4", "R5"):
        n = cats.get(code, 0)
        hit_uids = {str(r.get("author")) for r in risk if code in (r.get("labels") or []) and r.get("author")}
        rows.append([code, LABEL_NAMES[code], n, f"{n / total_hits * 100:.1f}%", len(hit_uids)])
    table(doc, ["类别", "含义", "命中条数", "占命中比", "涉及账号数"], rows,
          widths=[42, 170, 66, 66, 72], size=9)

    h(doc, "1.3 人工研判记录", 2)
    if reviews:
        rows = []
        acc_map = {a.get("uid"): a for a in all_accs}
        for uid, rv in list(reviews.items())[:12]:
            a = acc_map.get(uid) or {}
            rows.append([a.get("name") or uid, uid, DEC_CN.get(rv.get("decision"), rv.get("decision") or "—"),
                         rv.get("at") or "—", rv.get("note") or "—"])
        table(doc, ["账号", "UID", "研判结论", "时间", "备注"], rows,
              widths=[70, 104, 56, 96, 126], size=8.4)
    else:
        para(doc, f"当前暂无人工研判记录，{sm.get('pending', len(accs))} 个重点账号待研判；"
                  "可在系统研判台「预警与待核」逐条点击「确认有问题 / 排除误报」，结论会自动写入本报告。")

    # ======================= 二、重点账号与用户画像 =======================
    h(doc, "二、重点账号与用户画像")
    para(doc,
         f"按命中内容归并，累计涉及 {len(all_accs)} 个账号（高危 {sm.get('high_all', sm.get('high', 0))} 个）；"
         f"当前待研判 {len(accs)} 个（高危 {sm.get('high', 0)} 个），已研判 {len(resolved)} 个。"
         "2.1–2.2 为待研判重点账号的总览与画像卡片，已完成人工研判的账号移至 2.3 记录；系统内确认或排除后，账号会自动从待研判栏移出。")

    h(doc, "2.1 账号风险总览（待研判）", 2)
    rows = []
    for i, a in enumerate(accs, 1):
        labs = "/".join(f"{k}×{v}" for k, v in (a.get("labels") or {}).items()) or "—"
        rows.append([
            i, a.get("name", ""), a.get("uid", ""), a.get("risk_level", ""),
            DEC_CN.get(a.get("decision"), "待研判"), f"{float(a.get('max_cri') or 0):.1f}",
            labs, boards_text(a.get("boards")), a.get("ip") or "—",
            ("—" if a.get("peak_hour") is None else f"{a.get('peak_hour')} 时"),
            a.get("posts", 0),
        ])
    if rows:
        table(doc, ["#", "账号", "UID", "风险", "人工研判", "最高 CRI", "风险标签", "主要板块", "属地", "高峰", "发帖"], rows,
              widths=[20, 52, 74, 30, 46, 40, 42, 55, 30, 34, 28], size=7.8)
        note(doc, "账号名为平台公开昵称（非真实身份）；板块为虎扑社区板块代码（bxj=步行街主干道，yingshi=影视区，all-nba/all-soccer 等为篮球/足球分区）；"
                  "活跃高峰取发帖时间众数小时。")
    else:
        para(doc, "当前没有待研判的重点账号；已完成研判的账号见 1.3 与 2.3。")

    h(doc, "2.2 重点账号画像卡片（待研判）", 2)
    if not accs:
        para(doc, "当前无待研判账号，无需展示画像卡片；已研判账号画像记录见 2.4。")
    for idx, a in enumerate(accs, 1):
        uid = str(a.get("uid") or "")
        loc = loc_map.get(uid) or (a.get("loc") or {})
        dec = a.get("decision", "pending")
        h(doc, f"2.2.{idx} {a.get('name', '')}（UID {uid}）· {a.get('risk_level', '')} · 最高 CRI {float(a.get('max_cri') or 0):.1f}", 3)
        peak = a.get("peak_hour")
        avg_len = a.get("avg_len")
        neighbors = a.get("neighbors")
        prov = loc.get("province") or ""
        conf = loc.get("confidence")
        if prov and conf is not None:
            loc_txt = f"IP 属地 {prov}（证据一致度 {int(loc.get('evidence_n') or 0)}/{int(loc.get('total_tags') or 0)}，置信 {float(conf):.2f}）"
        elif a.get("ip"):
            loc_txt = f"IP 属地 {a.get('ip')}（命中记录公示）"
        else:
            loc_txt = "无公开 IP 属地"
        feature = (
            f"平台：{a.get('platform', '虎扑')} ｜ 发帖：{a.get('posts', 0)} 条 ｜ "
            f"常用板块：{boards_text(a.get('boards'))} ｜ 活跃高峰：{('—' if peak is None else str(peak) + ' 时')} ｜ "
            f"平均长度：{('—' if avg_len is None else str(avg_len) + ' 字')} ｜ 互动邻居：{neighbors if neighbors is not None else '—'} ｜ "
            f"位置证据：{loc_txt}"
        )
        p = doc.add_paragraph()
        run = p.add_run(feature)
        set_font(run, "宋体", 9.5)
        p.paragraph_format.line_spacing = 1.35
        p.paragraph_format.space_after = Pt(2)
        words = "、".join(a.get("top_words") or []) or "—"
        p = doc.add_paragraph()
        run = p.add_run(f"高频用词：{words}")
        set_font(run, "宋体", 9.5, False, (0x4B, 0x55, 0x63))
        p.paragraph_format.space_after = Pt(3)

        p = doc.add_paragraph()
        run = p.add_run(f"命中内容（{a.get('hit_count', len(a.get('risk_rows') or []))} 条）：")
        set_font(run, "宋体", 9.5, True)
        p.paragraph_format.space_after = Pt(1)
        for r in (a.get("risk_rows") or [])[:5]:
            vtxt = "人工核验成立" if r.get("verified") else "模型判定·未核验"
            txt = (r.get("evidence") or r.get("text") or "").strip()
            floor_txt = (f"第 {r.get('floor')} 楼 ｜ " if r.get("floor") is not None else "")
            bullet(doc, f"[{label_full(r.get('labels') or [])}] CRI {float(r.get('cri') or 0):.1f} ｜ {floor_txt}{r.get('time') or '—'} ｜ "
                        f"板块 {(r.get('board') or '—')} ｜ {vtxt} ｜ 原文摘录：{txt[:120]}{'…' if len(txt) > 120 else ''}", 9)

        if dec == "confirmed":
            dec_line = f"研判结论：人工已确认存在问题（{a.get('decision_at') or '—'}）。"
        elif dec == "rejected":
            dec_line = f"研判结论：人工已排除误报（{a.get('decision_at') or '—'}）。"
        else:
            dec_line = "研判结论：待人工研判（尚未形成人工结论；模型判定仅作线索）。"
        p = doc.add_paragraph()
        run = p.add_run(dec_line)
        set_font(run, "宋体", 9.5, True,
                 (0xB4, 0x23, 0x18) if dec == "confirmed" else ((0x1B, 0x7F, 0x4B) if dec == "rejected" else (0x8A, 0x5A, 0x00)))
        p.paragraph_format.space_after = Pt(2)

        links = [f"系统入口：图谱页 /graph.html?uid={uid}&focus=1（账号画像与网络位置）"]
        if a.get("focus_url"):
            links.append(f"站内原帖定位：{a['focus_url']}")
        if a.get("thread_url"):
            links.append(f"虎扑原帖：{a['thread_url']}{'（第 ' + str(a.get('floor')) + ' 楼）' if a.get('floor') is not None else ''}")
        p = doc.add_paragraph()
        run = p.add_run(" ｜ ".join(links))
        set_font(run, "宋体", 8.5, False, (0x6B, 0x72, 0x80))
        p.paragraph_format.space_after = Pt(8)

    h(doc, "2.3 已研判账号（已移出待研判栏）", 2)
    if resolved:
        for idx, a in enumerate(resolved, 1):
            labs = "/".join(f"{k}×{v}" for k, v in (a.get("labels") or {}).items()) or "—"
            dec_txt = "已确认存在问题" if a.get("decision") == "confirmed" else "已排除误报"
            para(doc,
                 f"2.3.{idx} {a.get('name', '')}（UID {a.get('uid', '')}）· {a.get('risk_level', '')} · 最高 CRI {float(a.get('max_cri') or 0):.1f} · "
                 f"人工研判：{dec_txt}（{a.get('decision_at') or '—'}）· 标签 {labs} · 属地 {a.get('ip') or '—'} · "
                 f"板块 {boards_text(a.get('boards'))} · 命中 {a.get('hit_count', 0)} 条"
                 + (f" ｜ 站内原帖定位 {a.get('focus_url')}" if a.get("focus_url") else ""), 9.5, indent=False)
    else:
        para(doc, "当前尚无人工研判完成的账号；在研判台确认或排除后，会从 2.1/2.2 移至此记录，并同步更新本报告。")

    h(doc, "2.4 跨平台线索（弱候选，仅供人工核验）", 2)
    if cand:
        rows = []
        for c in cand[:7]:
            hp, wb = c.get("hupu") or {}, c.get("weibo") or {}
            hp_txt = f"{hp.get('name', '')}\nUID {hp.get('uid', '')} · {hp.get('posts', '—')} 帖" if isinstance(hp, dict) else str(hp)
            wb_txt = f"{wb.get('name', '')}\nUID {wb.get('uid', '')} · {wb.get('posts', '—')} 帖" if isinstance(wb, dict) else str(wb)
            rows.append([hp_txt, wb_txt, f"{float(c.get('style_sim') or 0):.3f}",
                         f"{float(c.get('name_sim') or 0):.3f}", f"{float(c.get('score') or 0):.3f}"])
        table(doc, ["虎扑账号", "微博账号", "风格指纹余弦", "昵称相似", "综合分"], rows,
              widths=[156, 156, 56, 44, 44], size=8.2)
        note(doc, "候选由 166 维风格指纹余弦 + 昵称 2-gram 相似合成；风格指纹跨平台仍有残余平台信号，"
                  "分数低或为 0 表示无可靠锚点，不作为同一人结论。")
    else:
        note(doc, "暂无跨平台候选。")

    # ======================= 三、预警、热点与走向预测 =======================
    h(doc, "三、预警、热点与走向预测")
    h(doc, "3.1 话题预警", 2)
    if alerts:
        rows = []
        for a in alerts[:10]:
            rows.append([a.get("level", "—"), (a.get("title") or "—")[:24], f"{float(a.get('HI') or 0):.1f}",
                         f"{float(a.get('risk_topic') or 0):.1f}", a.get("stage", "—"), (a.get("reason") or "")[:34]])
        table(doc, ["等级", "话题", "HI 热度", "话题风险", "阶段", "触发依据"], rows,
              widths=[28, 150, 46, 48, 36, 166], size=8.4)
        note(doc, "预警阈值：话题风险 ≥75 红 / ≥60 橙 / ≥45 黄，并结合增速与 HI 判定；红色不代表已定性，需结合账号与人工研判。")
    else:
        para(doc, "当前无触发预警的话题。")

    h(doc, "3.2 热门事件榜（实时热度前 8）", 2)
    hot = sorted(topics, key=lambda t: -float(t.get("HI") or 0))[:8]
    rows = []
    for i, t in enumerate(hot, 1):
        rows.append([i, (t.get("title") or "")[:32], t.get("replies", 0), "/".join(t.get("platforms") or []),
                     f"{float(t.get('HI') or 0):.1f}", f"{float(t.get('risk_topic') or 0):.1f}", t.get("stage", "—")])
    table(doc, ["#", "话题", "回复", "平台", "HI", "话题风险", "阶段"], rows,
          widths=[18, 196, 32, 60, 32, 44, 38], size=8.6)

    h(doc, "3.3 走向预测", 2)
    ft = fc.get("topics") or []
    if ft:
        rows = []
        for t in ft[:8]:
            p6, p24 = t.get("p6h") or {}, t.get("p24h") or {}
            rows.append([(t.get("title") or "")[:28], f"{int(t.get('observed_last') or 0)}",
                         f"{p6.get('lo', '—')} ~ {p6.get('hi', '—')}",
                         f"{p24.get('lo', '—')} ~ {p24.get('hi', '—')}"])
        table(doc, ["话题", "当前累计回复", "+6h 预测区间", "+24h 预测区间"], rows,
              widths=[210, 74, 100, 100], size=8.6)
        bt = fc.get("backtest") or {}
        if bt:
            note(doc, f"回测（同批数据扩窗留出，视界 {bt.get('horizon_h')} 小时，非多日滚动）：MAPE {bt.get('mape')}%，"
                      f"加权 MAPE {bt.get('wmape', '—')}%，区间覆盖 {bt.get('coverage_pct')}% / {bt.get('coverage_pi_pct', '—')}%，"
                      f"「保持不变」基线 MAPE {bt.get('naive_mape')}%。预测只作趋势参考，未跑赢基线前不用于实际决策。")
    else:
        para(doc, "暂无可拟合的话题时间序列。")

    h(doc, "3.4 涉政频道（单列观察，不计入 CRI）", 2)
    hs, ws = pol_src.get("hupu") or {}, pol_src.get("weibo") or {}
    para(doc,
         f"涉政样本：虎扑 {hs.get('political', 0)} 条（占 {float(hs.get('political_rate') or 0) * 100:.1f}%）、"
         f"微博 {ws.get('political', 0)} 条（{float(ws.get('political_rate') or 0) * 100:.1f}%）；"
         f"已复核 {pol.get('metrics', {}).get('sample_reviewed', 0)} 条，其中构成违法 {len(pol.get('violation') or [])} 条；"
         f"人工改判 {pol.get('manual_count', 0)} 条。涉政内容不进入网暴五类标签与账号 CRI，只在涉政频道单独展示与复核。")
    rr = pol.get("recent_reviews") or []
    if rr:
        rows = []
        for v in rr[:5]:
            rows.append([("微博" if v.get("platform") == "weibo" else "虎扑"), (v.get("text") or "")[:34],
                         ("违法 " + "/".join(v.get("labels") or [])) if v.get("violation") else "非违法",
                         "人工改判" if v.get("manual") else "模型复核", v.get("reviewed_at") or "—"])
        table(doc, ["平台", "内容摘录", "结论", "复核方式", "时间"], rows,
              widths=[30, 180, 60, 48, 82], size=8.4)

    # ======================= 四、协同群体与结构 =======================
    h(doc, "四、协同群体与账号网络")
    if clusters:
        rows = []
        for c in clusters[:5]:
            rows.append([c.get("cluster"), c.get("size"), c.get("posts"), c.get("hits"),
                         "、".join(str(x) for x in (c.get("top_words") or [])[:4]) or "—",
                         (c.get("top_threads") or [{}])[0].get("title", "—")[:26]])
        table(doc, ["簇", "人数", "涉及帖", "簇内命中", "主要用词", "代表帖子"], rows,
              widths=[28, 28, 36, 42, 92, 160], size=8.4)
        note(doc, "分组由同帖共现关系计算，只说明账号在结构上聚集，不代表现实中存在组织或团伙；簇内命中仍需人工复核。")
    if graph:
        gtop = graph.get("top") or []
        para(doc,
             f"账号共现网络 {graph.get('nodes', 0)} 个节点、{graph.get('edges', 0)} 条边，"
             f"识别社区 {graph.get('community_count', 0)} 个。按加权度排序的核心账号（已脱敏）："
             + "、".join(f"{t.get('name', '')}（{t.get('degree', 0)} 度）" for t in gtop[:5]) + "。")

    # ======================= 五、典型研判样本 =======================
    h(doc, "五、典型样本（命中条目原文证据）")
    for r in sorted(risk, key=lambda x: -float(x.get("cri") or 0))[:10]:
        p = doc.add_paragraph(style="List Bullet")
        run = p.add_run(f"[{label_text(r.get('labels'))} · CRI {float(r.get('cri') or 0):.1f} · {r.get('board', '—')}"
                        f" · {'人工核验成立' if r.get('verified') else '模型判定'}] ")
        set_font(run, "宋体", 9.5, True)
        run2 = p.add_run(f"{(r.get('evidence') or r.get('text') or '')[:100]}")
        set_font(run2, "宋体", 9.5)
        p.paragraph_format.space_after = Pt(2)
    note(doc, "典型样本用于复核判定口径；原文中的账号与链接仅在系统内网/研究环境使用，报告仅保留最小片段。")

    # ======================= 六、方法与口径 =======================
    h(doc, "六、方法与口径")
    para(doc,
         "判定分三层：本地 Qwen3Guard-Gen-0.6B 召回层先筛出值得细看的内容（不判类别）；"
         "大模型（GLM-4.7-Flash）两步判定，先判作者角色（施害/转述/谴责/讨论/无关），只对施害者分入 R1–R5 并给出证据；"
         "纯政治敏感内容单列涉政频道，不计违规。风险分 CRI = 100 × SI × (0.6 + 0.4 × KD)，"
         "SI 由类别权重与强度决定，KD 为同帖回复热度对数归一；没有标签不计风险分。"
         "话题热度 HI 由规模、参与度、增速、扩散、互动五分量构成，话题风险 = 0.5×最高 + 0.3×P90 + 0.2×HI，"
         "预警分黄/橙/红三级。")
    label_n = 0
    if os.path.exists(LABELS):
        label_n = len(list(csv.DictReader(open(LABELS, encoding="utf-8-sig"))))
    para(doc,
         f"数据范围：虎扑 {len(hupu)} 条（{len({r.get('board') for r in hupu if r.get('board')})} 个板块、"
         f"{len({r.get('tid') for r in hupu if r.get('tid')})} 个帖子）、微博 {len(weibo)} 条、贴吧 {len(tieba)} 条；"
         f"已标注候选 {label_n} 条，命中 {len(risk)} 条，其中人工核验成立 {len(verified)} 条。")

    # ======================= 七、局限与下一步 =======================
    h(doc, "七、局限与下一步")
    bt = fc.get("backtest") or {}
    m_b, m_q = (metrics.get("bert") or {}), (metrics.get("qwen3guard_recall") or {})
    for text in [
        f"样本有限：虎扑 {len(hupu)} + 微博 {len(weibo)} + 贴吧 {len(tieba)} 条中命中 {len(risk)} 条，高危 {len(high)} 条，"
        "R3、R5 样本极少；命中率不能外推到全平台。",
        f"模型误判：金标 60 条（正例 2 条）下 BERT 误报率 {float(m_b.get('fpr') or 0) * 100:.1f}%，"
        f"Qwen3Guard 召回层误报率 {float(m_q.get('fpr') or 0) * 100:.1f}%；模型对引用、转述、玩梗与受害者自述仍会误判，"
        "必须保留人工研判；当前人工研判已确认/排除数量见 1.3 与 2.3。",
        f"预测尚弱：同批扩窗留出回测 MAPE {bt.get('mape', '—')}%，区间覆盖 {bt.get('coverage_pct', '—')}%"
        f"（t 区间 {bt.get('coverage_pi_pct', '—')}%），未跑赢「保持不变」基线（{bt.get('naive_mape', '—')}%）；"
        "多日滚动与 +24h 视界需继续累积快照。",
        "账号画像字段（发帖数、板块、活跃时段、高频词、互动邻居、位置证据）来自公开回复内容统计，"
        "发帖少或公开信息缺失的账号字段为空；位置证据仅 IP 属地，可能被代理掩盖，不用于定位个人。",
        "跨平台关联仅有 7 组低分弱候选（风格指纹余弦最高 0.411），风格指纹仍有平台残余信号，不能当作同一人结论；"
        "账号网络仅基于虎扑 UID，不推断跨平台身份。",
    ]:
        p = doc.add_paragraph(style="List Number")
        run = p.add_run(text)
        set_font(run, "宋体", 10)
        p.paragraph_format.space_after = Pt(3)

    para(doc,
         f"下一步：三平台采集与自动巡检已接入（虎扑 {len(hupu)} / 微博 {len(weibo)} / 贴吧 {len(tieba)} 条）；"
         "继续用人工研判结论校准模型阈值，积累多日快照重跑回测，并把人工研判结果回写为模型评估真值，"
         "形成「发现—研判—处置—复核」闭环。")

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"跨平台网暴监测_研判报告_{date.today().strftime('%Y%m%d')}.docx")
    doc.save(path)
    print("生成:", path)
    print("段落数:", len(doc.paragraphs), "| 表格数:", len(doc.tables), "| 重点账号:", len(accs))


if __name__ == "__main__":
    main()
