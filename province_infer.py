"""M9 无 IP 属地时的「省份概率 Top3」弱证据推断 + 藏属地伪真值检验（规划 §9.2 / §9.3）。

证据与权重（按可靠性）：
    1. 平台公示 IP 属地 —— 本模块不用（测试时正是藏起它）
    2. 账号自述地名（loc_evidence 的 self_location）—— 强促升，×30（仍可能不实）
    3. 时区作息 —— 全中国基本 UTC+8，只在时区 Top1 为 UTC+6 时给新疆 ×1.3
    4. 方言/用词 —— language.json 的方言组命中数：东北→黑吉辽；吴语→沪苏浙；粤语→粤桂；川渝→川渝
    6. 地名提及 —— 不用于本批语料：虎扑正文里的地名多为球队/新闻（广东、辽宁、北京…），
       不是自述所在地，纳入会把「广东队」当成「在广东」；如实说明并排除。
    先验：第七次全国人口普查各省常住人口（近似值）归一。

公式：P(省) ∝ 先验(省) × 自述因子 × 方言因子 × 时区因子。

伪真值检验：取 100 个有 IP 属地的账号，藏起属地，只看自述/方言/作息，测 Top1 / Top3 命中率。
输出：.workbuddy/m09/province_prob.json
"""

import collections
import json
import os
import re
from datetime import datetime

LOC = ".workbuddy/m09/loc_evidence.json"
LANG = ".workbuddy/m09/language.json"
RAW = ".workbuddy/m01/hupu_raw.json"
OUT = ".workbuddy/m09/province_prob.json"

# 七普常住人口（万人，近似值；只用于先验排序与概率尺度）
POP = {
    "广东": 12601, "山东": 10153, "河南": 9937, "江苏": 8475, "四川": 8367, "河北": 7461,
    "湖南": 6644, "浙江": 6457, "安徽": 6103, "湖北": 5775, "广西": 5013, "云南": 4721,
    "江西": 4519, "辽宁": 4259, "福建": 4154, "陕西": 3953, "贵州": 3856, "山西": 3492,
    "重庆": 3205, "黑龙江": 3185, "新疆": 2585, "甘肃": 2502, "上海": 2487, "吉林": 2407,
    "内蒙古": 2400, "北京": 2189, "天津": 1387, "海南": 1008, "宁夏": 720, "青海": 592,
    "西藏": 365,
}
TOTAL_POP = sum(POP.values())

# 方言组 → 省份（language_style.py 的 DIALECT 键）
DIALECT_REGION = {
    "东北": ["黑龙江", "吉林", "辽宁"],
    "吴语": ["上海", "江苏", "浙江"],
    "粤语": ["广东", "广西"],
    "川渝": ["四川", "重庆"],
    # "网络" 不是地域方言，忽略
}

# 自述地名里的城市 → 省份（不必全，覆盖 loc_evidence.self_location 的取值即可）
CITY2PROV = {}
CITIES = {
    "广东": ["广州", "深圳", "东莞", "佛山", "珠海", "汕头", "湛江", "惠州", "中山"],
    "江苏": ["南京", "苏州", "无锡", "常州", "南通", "徐州", "扬州"],
    "浙江": ["杭州", "宁波", "温州", "金华", "绍兴", "嘉兴", "台州"],
    "山东": ["济南", "青岛", "烟台", "潍坊", "临沂", "淄博"],
    "河南": ["郑州", "洛阳", "开封", "新乡", "南阳"],
    "四川": ["成都", "绵阳", "宜宾", "泸州"],
    "河北": ["石家庄", "唐山", "保定", "邯郸", "廊坊"],
    "湖南": ["长沙", "株洲", "湘潭", "岳阳"],
    "安徽": ["合肥", "芜湖", "蚌埠", "阜阳"],
    "湖北": ["武汉", "宜昌", "襄阳", "荆州"],
    "广西": ["南宁", "桂林", "柳州", "北海"],
    "云南": ["昆明", "大理", "丽江", "曲靖"],
    "江西": ["南昌", "赣州", "九江", "上饶"],
    "辽宁": ["沈阳", "大连", "鞍山", "抚顺"],
    "福建": ["福州", "厦门", "泉州", "漳州"],
    "陕西": ["西安", "咸阳", "宝鸡", "延安"],
    "贵州": ["贵阳", "遵义", "六盘水"],
    "山西": ["太原", "大同", "运城", "临汾"],
    "黑龙江": ["哈尔滨", "齐齐哈尔", "大庆", "牡丹江"],
    "新疆": ["乌鲁木齐", "喀什", "伊犁"],
    "甘肃": ["兰州", "天水", "酒泉"],
    "吉林": ["长春", "吉林市", "延吉"],
    "内蒙古": ["呼和浩特", "包头", "赤峰", "鄂尔多斯"],
    "海南": ["海口", "三亚"],
    "宁夏": ["银川"],
    "青海": ["西宁"],
    "西藏": ["拉萨", "日喀则"],
}
for _p, _cs in CITIES.items():
    for _c in _cs:
        CITY2PROV[_c] = _p
for _p in POP:
    CITY2PROV[_p] = _p          # 直辖市/省名本身
for _p in ("北京", "上海", "天津", "重庆", "内蒙古", "广西", "西藏", "宁夏", "新疆"):
    CITY2PROV[_p] = _p

SELF_PART = re.compile(r"(?:我在|坐标|人在|IP|现在在|目前在|老家|长期在|居住在?)\s*([\u4e00-\u9fa5]{2,4})")


def self_to_province(s):
    s = (s or "").strip()
    if not s:
        return "", 0.0
    if s in CITY2PROV:
        return CITY2PROV[s], 30.0
    for city, prov in CITY2PROV.items():
        if city and city in s and len(city) >= 2:
            # 直接提到城市/省名 → 弱一点
            return prov, 12.0
    return "", 0.0


def dialect_factors(dialect_hits):
    """dialect_hits: {组名: 命中次数} → {省: 因子}。"""
    f = collections.defaultdict(lambda: 1.0)
    for g, n in (dialect_hits or {}).items():
        provs = DIALECT_REGION.get(g)
        if not provs or not n:
            continue
        k = 1.0 + 0.5 * min(float(n), 3.0)   # 1.5x – 2.5x
        for p in provs:
            f[p] *= k
    return f


def tz_factor(tz_top3):
    f = collections.defaultdict(lambda: 1.0)
    if tz_top3:
        top = tz_top3[0]
        if top.get("utc") == 6:
            f["新疆"] = 1.3    # 仅新疆有 UTC+6 的民间作息
    return f


def infer(self_location, dialect_hits, tz_top3):
    """返回 (top3 list, prior_only bool, evidence list)。"""
    s_prov, s_mult = self_to_province(self_location)
    d_f = dialect_factors(dialect_hits)
    t_f = tz_factor(tz_top3)
    ev = []
    if s_prov:
        ev.append(f"自述地名:{self_location}")
    for g, n in (dialect_hits or {}).items():
        if g in DIALECT_REGION and n:
            ev.append(f"方言:{g}×{n}")
    if tz_top3 and tz_top3[0].get("utc") == 6:
        ev.append("作息偏UTC+6")

    scores = {}
    for p, pop in POP.items():
        v = pop
        if s_prov == p:
            v *= s_mult
        v *= d_f.get(p, 1.0) * t_f.get(p, 1.0)
        scores[p] = v
    z = sum(scores.values()) or 1.0
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    top3 = [{"province": p, "prob": round(v / z, 4)} for p, v in ranked[:3]]
    prior_only = not ev
    return top3, prior_only, ev


def main():
    loc = json.load(open(LOC, encoding="utf-8"))["accounts"]
    lang = {a["uid"]: a for a in json.load(open(LANG, encoding="utf-8"))["authors"]}
    raw = json.load(open(RAW, encoding="utf-8"))
    texts = collections.defaultdict(list)
    for r in raw:
        if r.get("author_uid") and r.get("text"):
            texts[r["author_uid"]].append(r["text"])

    # 先把所有人（含无属地）都算一遍，输出概率
    out_accounts = []
    for a in loc:
        uid = a["uid"]
        d = (lang.get(uid) or {}).get("dialect") or {}
        top3, prior_only, ev = infer(a.get("self_location"), d, a.get("tz_top3"))
        out_accounts.append({
            "uid": uid, "name": a.get("name", ""), "posts": a.get("posts", 0),
            "ip_used_for_eval": False,
            "top3": top3, "evidence": ev, "prior_only": prior_only,
        })

    # ---------- 藏属地伪真值检验：100 个有 IP 属地的账号 ----------
    truth_pool = [a for a in loc if a.get("province") and (a.get("total_tags") or 0) >= 1
                  and a.get("confidence", 0) >= 0.6]
    truth_pool.sort(key=lambda x: (-x.get("posts", 0), x["uid"]))
    sample = truth_pool[:100]

    hits1 = hits3 = 0
    ev_cnt = 0
    by_ev = {"with_evidence": [0, 0, 0], "prior_only": [0, 0, 0]}   # n, top1, top3
    rows = []
    for a in sample:
        uid = a["uid"]
        d = (lang.get(uid) or {}).get("dialect") or {}
        top3, prior_only, ev = infer(a.get("self_location"), d, a.get("tz_top3"))
        truth = a["province"]
        t1 = bool(top3 and top3[0]["province"] == truth)
        t3 = any(x["province"] == truth for x in top3)
        hits1 += t1
        hits3 += t3
        key = "prior_only" if prior_only else "with_evidence"
        by_ev[key][0] += 1
        by_ev[key][1] += int(t1)
        by_ev[key][2] += int(t3)
        if not prior_only:
            ev_cnt += 1
        rows.append({"uid": uid, "name": a.get("name", ""), "truth": truth,
                     "top3": [x["province"] + " " + str(x["prob"]) for x in top3],
                     "evidence": ev, "top1_hit": t1, "top3_hit": t3, "prior_only": prior_only})

    n = len(sample)

    # 基线：不看任何证据，直接按人口先验 Top3
    prior_rank = sorted(POP.items(), key=lambda kv: -kv[1])
    base_top1 = prior_rank[0][0]
    base_top3 = [p for p, _ in prior_rank[:3]]
    base1 = sum(1 for r in rows if r["truth"] == base_top1) / max(1, n)
    base3 = sum(1 for r in rows if r["truth"] in base_top3) / max(1, n)

    eval_out = {
        "n_accounts": n,
        "ip_field": "按 loc_evidence 的 IP 属地多数票作为 truth（藏起不给推断用）",
        "top1_hits": hits1, "top1_hit_pct": round(hits1 / max(1, n) * 100, 1),
        "top3_hits": hits3, "top3_hit_pct": round(hits3 / max(1, n) * 100, 1),
        "accounts_with_nonprior_evidence": ev_cnt,
        "with_evidence": {"n": by_ev["with_evidence"][0],
                          "top1_pct": round(by_ev["with_evidence"][1] / max(1, by_ev["with_evidence"][0]) * 100, 1),
                          "top3_pct": round(by_ev["with_evidence"][2] / max(1, by_ev["with_evidence"][0]) * 100, 1)},
        "prior_only": {"n": by_ev["prior_only"][0],
                       "top1_pct": round(by_ev["prior_only"][1] / max(1, by_ev["prior_only"][0]) * 100, 1),
                       "top3_pct": round(by_ev["prior_only"][2] / max(1, by_ev["prior_only"][0]) * 100, 1)},
        "prior_baseline": {"top1_province": base_top1, "top1_pct": round(base1 * 100, 1),
                            "top3": base_top3, "top3_pct": round(base3 * 100, 1)},
        "interpretation": "弱证据（自述地名/方言/作息）在这批语料上覆盖极低，"
                          "多数账号只能落到人口先验；省份级 Top1/Top3 命中率接近/低于先验基线，"
                          "说明无 IP 时不应输出省份结论（与规划「绝不硬猜」一致）。",
    }

    out = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "method": "P(省) ∝ 人口先验 × 自述地名因子(×30/×12) × 方言因子(1+0.5×命中数，封顶3) × 作息因子(UTC+6→新疆×1.3)",
        "prior_source": "第七次全国人口普查各省常住人口（近似值）",
        "excluded_evidence": "地名提及（规划第 6 级）：本批虎扑语料里地名多为球队/新闻（广东、辽宁、北京…），不是自述所在地，纳入会误判，已排除",
        "note": "只输出概率分布 Top3，不给单一结论；prior_only=true 表示没有任何非先验证据，概率≈人口先验，不可当推断结果",
        "eval": eval_out,
        "accounts": out_accounts,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    ev = eval_out
    print(f"藏属地伪真值（n={n}）：Top1 {ev['top1_hit_pct']}%  Top3 {ev['top3_hit_pct']}% | "
          f"有非先验证据 {ev_cnt} 个（Top1 {ev['with_evidence']['top1_pct']}% / Top3 {ev['with_evidence']['top3_pct']}%）；"
          f"仅先验 {ev['prior_only']['n']} 个（Top1 {ev['prior_only']['top1_pct']}% / Top3 {ev['prior_only']['top3_pct']}%）")
    print(f"先验基线：恒猜 {base_top1} Top1={ev['prior_baseline']['top1_pct']}%，Top3 {base_top3}={ev['prior_baseline']['top3_pct']}%")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
