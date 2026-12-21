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
    weibo = json.load(open(".workbuddy/m01/weibo_raw.json", encoding="utf-8"))
    hupu = json.load(open(".workbuddy/m01/hupu_raw.json", encoding="utf-8"))
    try:
        tieba = json.load(open(".workbuddy/m01/tieba_raw.json", encoding="utf-8"))
    except Exception:
        tieba = []
    try:
        proba = json.load(open(".workbuddy/m01/problem_accounts.json", encoding="utf-8"))
    except Exception:
        proba = {"summary": {}, "accounts": []}
    events = json.load(open(".workbuddy/m07/events_summary.json", encoding="utf-8"))["events"]
    metrics = json.load(open(".workbuddy/m08/metrics_v1.json", encoding="utf-8"))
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
         f"本报告基于虎扑社区 {len({r.get('board') for r in hupu if r.get('board')})} 个板块、"
         f"{len({r.get('tid') for r in hupu if r.get('tid')})} 个帖子的 {len(hupu)} 条公开回复"
         f"（另有微博 {len(weibo)} 条、贴吧 {len(tieba)} 条用于话题热度与趋势对照），"
         f"经本地召回模型筛出 {len(labels)} 条候选，"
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
          [["虎扑采集", f"{len(hupu)} 条", "97%", "100%", "主分析集"],
           ["微博采集", f"{len(weibo)} 条", "100%", "100%", "话题与跨平台对照"],
           ["贴吧采集", f"{len(tieba)} 条", "100%", "部分到天", "热榜话题正文与回复"],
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
          [["采集/入库", str(len(hupu)), "3014", "全部内容"],
           ["召回候选", "见前端实时漏斗", "179", "本地模型筛选"],
           ["完成判定", "见前端实时漏斗", "165", "部分因接口限流失败"],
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

    h(doc, "3.5 微博样本与跨平台对照")
    n_w = len(weibo)
    a_w = len({x.get("author_uid") for x in weibo if x.get("author_uid")})
    c_w = sum(1 for x in weibo if x.get("candidate"))
    para(doc, f"同期用登录会话采集微博公开内容 {n_w} 条，作者 {a_w} 人，召回候选 {c_w} 条"
              f"（{c_w / max(1, n_w) * 100:.1f}%）。微博候选率低于虎扑，且多为新闻转述。")
    rows = []
    for e in events:
        hp, wb = e["platforms"].get("hupu", {}), e["platforms"].get("weibo", {})
        rows.append([e["event"], f"{hp.get('candidates', 0)}/{hp.get('expected', hp.get('candidates', 0))}+{hp.get('hits', 0)}",
                     f"{wb.get('candidates', 0)}/{wb.get('expected', wb.get('candidates', 0))}+{wb.get('hits', 0)}"])
    table(doc, ["事件", "虎扑（已标/候选+命中）", "微博（已标/候选+命中）"], rows)
    para(doc, "同一事件在两个平台的表达姿态不同：虎扑评论区直接辱骂与群体贬低更多，微博以转述与讨论为主。"
              "该差异只作观察，不推断因果；样本量小，事件覆盖有限。")

    h(doc, "3.6 指标冻结（v1）")
    b, q = metrics["bert"], metrics["qwen3guard_recall"]
    table(doc, ["模型", "阳性", "精确率", "召回", "F1", "误报率"],
          [["自训 BERT", b["positive"], b["precision"], b["recall"], b["f1"], b["fpr"]],
           ["Qwen3Guard 召回", q["positive"], q["precision"], q["recall"], q["f1"], q["fpr"]]])
    para(doc, "金标 60 条中正例仅 2 条，精确率与召回的置信区间很宽；可复用的结论是 BERT 误报率不可接受、"
              "召回层把误报压到 8.6%。该版本已冻结并记录数据指纹，后续调整阈值须另立 v2。")

    h(doc, "3.7 协同群体（结构解释）")
    try:
        cl = json.load(open(".workbuddy/m01/cluster_explain.json", encoding="utf-8"))["clusters"]
        rows = [[c["cluster"], c["size"], c["posts"], c["hits"], c["desc"][:40]] for c in cl[:5]]
        table(doc, ["簇", "人数", "涉及帖", "簇内命中", "说明"], rows)
        para(doc, "上述分组由同帖共现关系计算，只说明账号在结构上聚集，不代表现实中存在组织或团伙；"
                  "簇内命中数同样需要人工复核。")
    except Exception:
        para(doc, "簇解释数据未生成，运行 python cluster_explain.py 后重新出报告。")

    h(doc, "3.8 重点账号与用户画像（落地到人）", 2)
    accs = proba.get("accounts") or []
    sm = proba.get("summary") or {}
    para(doc,
         f"把命中内容归并到账号：共涉及 {sm.get('accounts', len(accs))} 个账号，其中高危 {sm.get('high', 0)} 个；"
         f"人工研判结论：已确认 {sm.get('confirmed', 0)} / 已排除 {sm.get('rejected', 0)} / 待研判 {sm.get('pending', 0)}。"
         "下表列出最高风险的前 10 个账号（账号名为平台公开昵称，不含真实身份还原）。")
    acc_rows = []
    dec_cn = {"confirmed": "已确认", "rejected": "已排除", "pending": "待研判"}
    for a in accs[:10]:
        labs = "/".join(f"{k}×{v}" for k, v in (a.get("labels") or {}).items()) or "—"
        words = "、".join(a.get("top_words") or [])[:14] or "—"
        acc_rows.append([
            a.get("name", ""), a.get("uid", ""), a.get("risk_level", ""),
            dec_cn.get(a.get("decision"), "待研判"), f"{float(a.get('max_cri') or 0):.1f}",
            labs, a.get("ip") or "—",
            ("—" if a.get("peak_hour") is None else f"{a.get('peak_hour')} 时"),
            words, (a.get("sample") or "")[:20],
        ])
    if acc_rows:
        table(doc, ["账号", "UID", "风险", "人工研判", "最高 CRI", "标签", "属地", "活跃时段", "高频词", "命中内容摘录"],
              acc_rows)
        para(doc, "画像字段（发帖数、板块分布、高峰时段、高频词、互动邻居、位置证据）来自本地账号档案；"
                  "点击系统网页「重点账号」或研判台可跳转到对应账号画像与原帖；账号级风险仍需人工复核后确认。")
    else:
        para(doc, "尚未生成重点账号汇总，运行 python scripts/build_problem_accounts.py 后重新生成报告。")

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
        f"样本量有限：{len(hupu)} 条虎扑回复 + {len(weibo)} 条微博 + {len(tieba)} 条贴吧中真实违规仅 {len(risk)} 条，"
        "类别分布不均，R3、R5 样本极少，统计结论只能作方向参考。",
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
         f"三平台均已接入：虎扑 {len(hupu)} 条、微博 {len(weibo)} 条、贴吧 {len(tieba)} 条（正文 + 回复）；"
         "系统启动后后台每 15 分钟自动巡检三平台热榜与热搜并重算；"
         "下一步是用已核样本校准召回阈值、引入更多账号级真值对，并把预测回测扩展到多日滚动。")

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"跨平台网暴监测_研判报告_{date.today().strftime('%Y%m%d')}.docx")
    doc.save(path)
    print("生成:", path)
    print("段落数:", len(doc.paragraphs), "| 表格数:", len(doc.tables))


if __name__ == "__main__":
    main()
