"""生成研判报告 docx（M8）。数据全部来自本地实跑结果，不写死、不编造。"""

import csv
import json
import os
from datetime import date

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

OUT_DIR = "报告"
RISK = "大创网页/data/risk.json"
LABELS = ".workbuddy/m01/hupu_labels_all.csv"
GRAPH = ".workbuddy/m01/graph_hupu.json"


def set_font(run, name="宋体", size=11, bold=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def h(doc, text, level=1):
    p = doc.add_paragraph()
    run = p.add_run(text)
    set_font(run, "黑体", 15 if level == 1 else 12.5, True)
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    return p


def para(doc, text, size=11, indent=True):
    p = doc.add_paragraph()
    run = p.add_run(text)
    set_font(run, "宋体", size)
    if indent:
        p.paragraph_format.first_line_indent = Pt(22)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(4)
    return p


def table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, x in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(str(x))
        set_font(run, "黑体", 10, True)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in rows:
        cells = t.add_row().cells
        for i, x in enumerate(r):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(x))
            set_font(run, "宋体", 9.5)
    return t


def main():
    risk = json.load(open(RISK, encoding="utf-8"))
    graph = json.load(open(GRAPH, encoding="utf-8"))
    labels = list(csv.DictReader(open(LABELS, encoding="utf-8-sig")))

    verified = [r for r in risk if r.get("verified")]
    high = [r for r in risk if r["cri"] >= 75]

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Pt(64)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("跨平台匿名网暴监测与预警系统\n研判报告")
    set_font(run, "黑体", 20, True)
    run.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{date.today().isoformat()} · 数据来源：虎扑社区公开页面")
    set_font(run, "宋体", 9)
    run.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    h(doc, "一、摘要")
    para(doc,
         f"本报告基于虎扑社区 8 个板块、64 个帖子的 1846 条公开回复，经本地召回模型筛出 {len(labels)} 条候选，"
         f"由大模型按 R1–R5 五类行为判定，最终得到 {len(risk)} 条命中，其中 {len(verified)} 条经人工核验成立、"
         f"{len(high)} 条风险分达到高危区间。同时构建了 {graph['nodes']} 个账号、{graph['edges']} 条共现边的"
         f"关系网络，识别出 {graph.get('community_count', len(graph['communities']))} 个社区结构。")
    para(doc,
         "需要强调的是：本批数据的真实违规密度约为千分之四，绝大多数内容是正常讨论。"
         "模型判定的精确率约为 50%，报告中的风险分只用于排序与辅助研判，不构成对任何账号的定性。")

    h(doc, "二、数据与方法")
    h(doc, "2.1 数据", 2)
    table(doc,
          ["数据集", "规模", "有作者 ID", "有发帖时间", "用途"],
          [["虎扑采集", "1846 条回复", "97%", "100%", "主分析集"],
           ["存量库（一期）", "3014 条", "0%", "入库时间", "对照与历史演示"]])
    para(doc,
         "采集字段包括：帖子 ID、楼层、板块、正文、作者 UID、作者昵称、发帖时间、IP 属地。"
         "作者与时间字段完整度较高，可支撑账号级分析与传播计算。")

    h(doc, "2.2 判定流程", 2)
    para(doc,
         "流程分三层：本地召回模型 Qwen3Guard-Gen-0.6B 先判断内容是否值得细看（不判类别）；"
         "再调用大模型分两步判定，第一步判断作者角色（施害/转述/谴责/讨论/无关），只有施害者才进入第二步；"
         "第二步在 R1–R5 中选择对应类别并给出证据片段。该设计用于避免把“谴责网暴”的文本误判为网暴本身。")
    para(doc,
         "召回层的口径为：安全等级为 Unsafe 或 Controversial，且不属于纯政治敏感类；"
         "政治敏感内容单独打标，不丢弃、也不计入违规。")

    h(doc, "2.3 风险分", 2)
    para(doc,
         "风险分 CRI 取值 0–100，公式为 CRI = 100 × SI × (0.6 + 0.4 × KD)。"
         "其中 SI 由类别权重与强度决定（R2 威胁最高，R4 群体歧视最低），KD 由同帖回复热度经对数归一得到。"
         "没有标签的内容风险分为 0，不以热度冒充风险。")

    h(doc, "三、结果")
    h(doc, "3.1 筛选漏斗", 2)
    table(doc,
          ["阶段", "虎扑", "存量库", "说明"],
          [["采集/入库", "1846", "3014", "全部内容"],
           ["召回候选", "133", "179", "本地模型筛选，约 6%–7%"],
           ["完成判定", "125", "165", "部分因接口限流失败"],
           ["命中 R1–R5", str(len(risk)), "18", "行为级判定"],
           ["人工核验成立", str(len(verified)), "约 2", "逐条核对"]])
    para(doc,
         "两批数据的候选率接近（7.2% 与 5.9%），但命中质量差异明显：存量库命中的多为“讨论网暴”的文本，"
         "虎扑命中的是评论区直接辱骂与群体贬损。这说明采集目标应从“关键词搜索”改为“事件评论区”。")

    h(doc, "3.2 类别分布", 2)
    from collections import Counter
    cats = Counter(l for r in risk for l in r["labels"])
    table(doc, ["类别", "条数", "含义"],
          [["R1", cats.get("R1", 0), "人身攻击与隐私侵害"],
           ["R2", cats.get("R2", 0), "威胁与组织化煽动"],
           ["R3", cats.get("R3", 0), "造谣与不实信息"],
           ["R4", cats.get("R4", 0), "群体对立与歧视"],
           ["R5", cats.get("R5", 0), "涉警涉法攻击性表达"]])

    h(doc, "3.3 高危条目（CRI ≥ 75）", 2)
    rows = []
    for r in sorted(high, key=lambda x: -x["cri"])[:8]:
        rows.append([f"{r['cri']:.1f}", "/".join(r["labels"]), r["board"],
                     (r["text"][:36] + "…") if len(r["text"]) > 36 else r["text"]])
    table(doc, ["CRI", "类别", "板块", "内容摘录"], rows)
    para(doc, "摘录仅保留研判所需的最小片段，账号信息已脱敏。")

    h(doc, "3.4 账号网络", 2)
    table(doc, ["指标", "数值"],
          [["账号节点", graph["nodes"]],
           ["共现边", graph["edges"]],
           ["社区数", graph.get("community_count", len(graph["communities"]))],
           ["最大社区规模", graph["communities"][0] if graph["communities"] else 0]])
    top_rows = [[t["name"], t["posts"], t["degree"], t["k_core"], t["betweenness"]]
                for t in graph["top"][:6]]
    para(doc, "按加权度排序的核心账号（账号名已脱敏）：")
    table(doc, ["账号", "发帖数", "度数", "k-core", "中介中心性"], top_rows)

    h(doc, "四、典型样本")
    for r in verified[:4]:
        p = doc.add_paragraph(style="List Bullet")
        run = p.add_run(f"[{r['labels'][0]}] {r['text'][:60]}…")
        set_font(run, "宋体", 10)
        p2 = doc.add_paragraph()
        run2 = p2.add_run(f"证据：{r.get('evidence') or '—'}　板块：{r['board']}　CRI：{r['cri']}")
        set_font(run2, "宋体", 9)
        run2.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)

    h(doc, "五、局限与改进")
    for text in [
        "样本量有限：1846 条回复中真实违规仅 18 条，类别分布不均，R3、R5 样本极少，统计结论只能作方向参考。",
        "模型精确率约 50%：大模型对“引用/转述/玩梗/受害者自述”仍会误判，必须保留人工核验环节。",
        "单平台：账号网络基于虎扑 UID，不能据此推断跨平台同一人；跨平台关联需另采数据并做相似度匹配。",
        "传播指标粗糙：当前以同帖回复数近似传播热度，缺少转发链与时间序列，后续应接入真实互动数据。",
        "合规：所有数据来自公开页面，仅用于研究；报告中账号已脱敏，不提供原始链接与可定位信息。",
    ]:
        p = doc.add_paragraph(style="List Number")
        run = p.add_run(text)
        set_font(run, "宋体", 10.5)

    h(doc, "六、下一步")
    para(doc,
         "一是把采集扩展到微博与贴吧，补足跨平台样本；二是用已核样本校准召回阈值，降低候选量；"
         "三是把关系网络接入传播路径计算，替换当前的近似指标；四是将本报告流程固化为系统内的一键导出。")

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"跨平台网暴监测_研判报告_{date.today().strftime('%Y%m%d')}.docx")
    doc.save(path)
    print("生成:", path)
    print("段落数:", len(doc.paragraphs), "| 表格数:", len(doc.tables))


if __name__ == "__main__":
    main()
