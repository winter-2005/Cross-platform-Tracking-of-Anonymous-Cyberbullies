"""关键人位置定位（省份级 · 证据链）：IP 属地为主，时区作息/方言词作辅证与冲突检测。

证据优先级按规划 §9.2：
  1) 平台公示 IP 属地（高，但可被代理掩盖）→ 省份
  2) 时区作息（中）→ 24 维活跃直方图与 25 个时区模板相关，Top3
  3) 方言词（中低）→ 只作用词习惯，不作籍贯结论
  融合规则：有属地以属地为主；时区/方言与属地明显矛盾时标「证据冲突」，两项并列展示。

输出 .workbuddy/m09/loc_evidence.json：
  - accounts: 账号属地证据（主属地、置信度、一致性、分布）
  - topics:   话题 → 关键发声者（回帖数 Top5）→ 属地证据 + 话题属地分布
"""

import json
import math
import os
import re
import time
from collections import Counter

OUT = ".workbuddy/m09/loc_evidence.json"
RAW = ".workbuddy/m01/hupu_raw.json"
TOPICS = ".workbuddy/m05/topics.json"
LANG = ".workbuddy/m09/language.json"
NE_DONGBEI = {"黑龙江", "吉林", "辽宁"}

PROV_JOIN = "|".join(sorted(["北京","天津","上海","重庆","河北","山西","辽宁","吉林","黑龙江","江苏","浙江","安徽","福建","江西","山东","河南","湖北","湖南","广东","海南","四川","贵州","云南","陕西","甘肃","青海","台湾","内蒙古","广西","西藏","宁夏","新疆","香港","澳门"], key=len, reverse=True))
SELF_RE = re.compile(r"(?:我在|人在|坐标|身在|来自|回)(?:" + PROV_JOIN + r")")
URL_RE = re.compile(r"https?://\S+")

PROVINCES = {
    "北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南",
    "广东", "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "台湾",
    "内蒙古", "广西", "西藏", "宁夏", "新疆", "香港", "澳门",
}
FOREIGN = {"新南威尔士", "北苏门答腊", "加利福尼亚", "卢瓦尔河谷", "巴登－符腾堡"}


def evidence(tags):
    """由一个人的全部属地标签给出省份与置信度（0.6–0.9），冲突时如实标记。"""
    tags = [t.strip() for t in tags if t and t.strip()]
    if not tags:
        return {"province": "", "confidence": 0.0, "consistent": None,
                "dist": {}, "evidence_n": 0, "total_tags": 0, "note": "无公开 IP 属地"}
    c = Counter(tags)
    top, n = c.most_common(1)[0]
    total = len(tags)
    share = n / total
    if total == 1:
        conf, consistent = 0.6, None
    elif share >= 0.8:
        conf, consistent = 0.85, True
    elif share >= 0.6:
        conf, consistent = 0.7, True
    else:
        conf, consistent = 0.4, False
    area = "province" if top in PROVINCES else ("foreign" if top in FOREIGN else "other")
    return {
        "province": top, "confidence": conf, "consistent": consistent,
        "area_type": area, "evidence_n": n, "total_tags": total,
        "dist": dict(c.most_common(4)),
        "note": ("多次属地不一致（可能跨省流动或使用代理），仅列分布" if consistent is False
                 else "平台公示 IP 属地，仅到省份，可被代理掩盖"),
    }



def tz_estimate(hours, posts):
    """24 维活跃小时直方图 × 25 个时区模板（UTC-12..+12）相关，返回 Top3。

    小样本规则（规划 §9.3 / M9 验收）：
      - n（发帖数）< 5：不输出；
      - n < 10：置信度上限 0.4，并标 low_sample；
      - 概率：25 个时区相关值做 softmax（温度 0.05）；confidence = 概率（受上限约束）。
    """
    if not hours or posts < 5:
        return []
    hist = [hours.get(h, 0) for h in range(24)]
    total = sum(hist) or 1
    hv = [x / total for x in hist]
    nv = math.sqrt(sum(x * x for x in hv)) or 1.0
    res = []
    for off in range(-12, 13):
        # 模板：当地时间 8–23 活跃，峰值 15 点，低噪底 0.03
        tmpl = [0.03 + math.exp(-((((h - 8 + off) % 24) - 15) ** 2) / (2 * 4.0 ** 2)) for h in range(24)]
        # 注：hv 的小时是北京时间（UTC+8），减去 8 换 UTC 再加 off 得当地时间
        tv = [0.03 + math.exp(-((((h - 8 + off) % 24) - 15) ** 2) / (2 * 4.0 ** 2)) for h in range(24)]
        tv_n = math.sqrt(sum(x * x for x in tv)) or 1.0
        corr = sum(a * b for a, b in zip(hv, tv)) / (nv * tv_n)
        res.append({"utc": off, "corr": round(corr, 3)})
    res.sort(key=lambda x: -x["corr"])
    mx = res[0]["corr"]
    exps = [math.exp((x["corr"] - mx) / 0.05) for x in res]
    z = sum(exps) or 1.0
    for x, e in zip(res, exps):
        x["prob"] = round(e / z, 3)
    top = res[:3]
    for x in top:
        conf = x["prob"]
        if posts < 10:
            conf = min(conf, 0.4)
            x["low_sample"] = True
        x["confidence"] = round(conf, 3)
    return top


def conflict_check(province, area_type, tz_top1, dialect_tags):
    """证据冲突：时区或方言与属地明显矛盾时并列展示，不硬下结论。"""
    reasons = []
    if province and area_type == "province":
        if tz_top1 and tz_top1.get("corr", 0) >= 0.55 and tz_top1.get("utc") not in (5, 6, 7, 8, 9, 10):
            reasons.append(f"属地{province}但作息更接近 UTC{tz_top1['utc']:+d}（相关 {tz_top1['corr']}）")
        if "东北口语" in (dialect_tags or []) and province not in NE_DONGBEI:
            reasons.append(f"属地{province}但有东北口语用词（用词≠籍贯）")
    return reasons

def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    topics = json.load(open(TOPICS, encoding="utf-8"))["topics"]
    lang = {}
    try:
        for a in json.load(open(LANG, encoding="utf-8")).get("authors", []):
            lang[a["uid"]] = {"tags": a.get("tags") or [], "top_dialect": a.get("top_dialect") or ""}
    except Exception:
        pass

    # 账号级
    by_author = {}
    names = {}
    for r in rows:
        uid = r.get("author_uid")
        if not uid:
            continue
        names[uid] = r.get("author_name") or ("用户" + uid[-4:])
        d = by_author.setdefault(uid, {"posts": 0, "tags": [], "hours": Counter(),
                                       "self": Counter(), "links": set()})
        d["posts"] += 1
        if r.get("ip_location"):
            d["tags"].append(r["ip_location"])
        txt = r.get("text") or ""
        for m in SELF_RE.findall(txt):
            d["self"][m[-2:] if m[-2:] in PROVINCES else m] += 1
        for u in URL_RE.findall(txt):
            d["links"].add(u[:120])
        t = (r.get("created_at") or "")
        if len(t) >= 13:
            try:
                d["hours"][int(t[11:13])] += 1
            except Exception:
                pass

    accounts = []
    for uid, d in by_author.items():
        ev = evidence(d["tags"])
        self_loc = (d["self"].most_common(1)[0][0] if d.get("self") else "")
        if not ev.get("province") and self_loc:
            ev = {"province": self_loc, "confidence": 0.35, "consistent": None,
                  "area_type": "province" if self_loc in PROVINCES else "other",
                  "evidence_n": 1, "total_tags": 1, "dist": {self_loc: 1},
                  "source": "自述地名", "note": "无 IP 属地，仅正文自述地名（可能不实）"}
        else:
            ev["source"] = "IP属地" if ev.get("province") else ""
        tz = tz_estimate(d["hours"], d["posts"])
        dial = (lang.get(uid) or {}).get("tags") or []
        conflicts = conflict_check(ev.get("province", ""), ev.get("area_type"), tz[0] if tz else None, dial)
        if self_loc and d["tags"] and ev.get("source") == "IP属地" and self_loc != ev.get("province"):
            conflicts.append(f"自述“{self_loc}”与 IP 属地 {ev.get('province')} 不一致")
        accounts.append({"uid": uid, "name": names[uid], "posts": d["posts"], **ev,
                         "self_location": self_loc, "links_count": len(d.get("links") or []),
                         "tz_top3": tz, "dialect_tags": dial,
                         "conflict": bool(conflicts), "conflict_reasons": conflicts})
    accounts.sort(key=lambda x: (-x["posts"], -x["confidence"], x["uid"]))
    # 保留发帖 ≥2 的账号 + 全部有属地的前 100
    accounts = [a for a in accounts if a["posts"] >= 2][:120]

    # 话题级：关键发声者 = 同帖回帖最多的人（无楼层树，不能算传播链）
    by_thread = {}
    for r in rows:
        by_thread.setdefault(r["tid"], []).append(r)

    t_out = []
    for t in sorted(topics, key=lambda x: -x["replies"]):
        tid = t["tid"]
        rs = by_thread.get(tid, [])
        if len(rs) < 5:
            continue
        per = {}
        for r in rs:
            uid = r.get("author_uid")
            if not uid:
                continue
            d = per.setdefault(uid, {"uid": uid, "name": r.get("author_name") or ("用户" + uid[-4:]),
                                     "replies": 0, "tags": [], "hours": Counter()})
            d["replies"] += 1
            if r.get("ip_location"):
                d["tags"].append(r["ip_location"])
            ts = r.get("created_at") or ""
            if len(ts) >= 13:
                try:
                    d["hours"][int(ts[11:13])] += 1
                except Exception:
                    pass
        spreaders = []
        for d in sorted(per.values(), key=lambda x: (-x["replies"], x["uid"]))[:5]:
            ev = evidence(d["tags"])
            a = next((x for x in accounts if x["uid"] == d["uid"]), None)
            tz1 = (a or {}).get("tz_top3") or (tz_estimate(d.get("hours") or Counter(), d["replies"]) or [None])
            tz1 = tz1[0] if isinstance(tz1, list) and tz1 else None
            dial = (lang.get(d["uid"]) or {}).get("tags") or []
            cf = conflict_check(ev.get("province", ""), ev.get("area_type"), tz1, dial)
            spreaders.append({"uid": d["uid"], "name": d["name"], "replies": d["replies"],
                              "province": ev["province"], "confidence": ev["confidence"],
                              "evidence_n": ev["evidence_n"], "total_tags": ev["total_tags"],
                              "dist": ev["dist"], "tz_guess": (tz1 or {}).get("utc"),
                              "conflict": bool(cf), "conflict_reasons": cf})
        pd = Counter(r["ip_location"].strip() for r in rs if r.get("ip_location"))
        total_tags = sum(pd.values())
        t_out.append({
            "tid": tid, "title": t["title"], "board": t["board"],
            "replies": t["replies"], "authors": t["authors"],
            "tagged": total_tags, "tagged_rate": round(total_tags / max(1, len(rs)), 3),
            "provinces": [{"name": k, "n": v, "share": round(v / max(1, total_tags), 3)}
                          for k, v in pd.most_common(5)],
            "spreaders": spreaders,
        })

    coverage = sum(1 for r in rows if (r.get("ip_location") or "").strip()) / max(1, len(rows))
    out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "note": "省份级位置证据：主证据为平台公示 IP 属地（可被代理掩盖，只代表发帖出口）；"
                "时区作息（24 维直方图×25 模板）与方言用词只作辅证，时区作息 n<5 不输出、n<10 置信度上限 0.4；"
                "与属地矛盾时标「证据冲突」并列展示，不硬下结论。"
                "关键发声者按同帖回帖数排序，平台无楼层树，不代表传播链。",
        "coverage": round(coverage, 4),
        "source": "虎扑回复页「发布于 XX」字段",
        "accounts": accounts,
        "topics": t_out,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"loc_evidence ok | 覆盖率 {coverage:.0%} | 账号 {len(accounts)} | 话题 {len(t_out)} | 冲突 {sum(1 for a in accounts if a.get('conflict'))}")
    top = t_out[0]
    print("示例话题:", top["title"][:28], "| 属地:", [(p["name"], p["n"]) for p in top["provinces"][:3]])
    for s in top["spreaders"][:3]:
        print(f"   {s['name']} 回帖{s['replies']} 属地={s['province']} 置信{s['confidence']} ({s['evidence_n']}/{s['total_tags']})")


if __name__ == "__main__":
    main()
