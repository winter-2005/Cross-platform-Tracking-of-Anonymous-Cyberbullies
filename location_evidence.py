"""关键人位置定位（省份级 · 证据链）：只使用平台公示 IP 属地，不硬猜。

证据优先级按规划 §9.2：
  1) 平台公示 IP 属地（高，但可被代理掩盖）→ 省份
  2) 时区作息 / 方言词（中）→ 只写进画像，不用于定位结论

输出 .workbuddy/m09/loc_evidence.json：
  - accounts: 账号属地证据（主属地、置信度、一致性、分布）
  - topics:   话题 → 关键发声者（回帖数 Top5）→ 属地证据 + 话题属地分布
"""

import json
import os
import time
from collections import Counter

OUT = ".workbuddy/m09/loc_evidence.json"
RAW = ".workbuddy/m01/hupu_raw.json"
TOPICS = ".workbuddy/m05/topics.json"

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


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    topics = json.load(open(TOPICS, encoding="utf-8"))["topics"]

    # 账号级
    by_author = {}
    names = {}
    for r in rows:
        uid = r.get("author_uid")
        if not uid:
            continue
        names[uid] = r.get("author_name") or ("用户" + uid[-4:])
        d = by_author.setdefault(uid, {"posts": 0, "tags": []})
        d["posts"] += 1
        if r.get("ip_location"):
            d["tags"].append(r["ip_location"])

    accounts = []
    for uid, d in by_author.items():
        ev = evidence(d["tags"])
        accounts.append({"uid": uid, "name": names[uid], "posts": d["posts"], **ev})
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
                                     "replies": 0, "tags": []})
            d["replies"] += 1
            if r.get("ip_location"):
                d["tags"].append(r["ip_location"])
        spreaders = []
        for d in sorted(per.values(), key=lambda x: (-x["replies"], x["uid"]))[:5]:
            ev = evidence(d["tags"])
            spreaders.append({"uid": d["uid"], "name": d["name"], "replies": d["replies"],
                              "province": ev["province"], "confidence": ev["confidence"],
                              "evidence_n": ev["evidence_n"], "total_tags": ev["total_tags"],
                              "dist": ev["dist"]})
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
        "note": "省份级位置证据：仅采用平台公示 IP 属地；属地可被代理掩盖，只代表发帖出口，不等于现居地。"
                "关键发声者按同帖回帖数排序，平台无楼层树，不代表传播链。",
        "coverage": round(coverage, 4),
        "source": "虎扑回复页「发布于 XX」字段",
        "accounts": accounts,
        "topics": t_out,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"loc_evidence ok | 覆盖率 {coverage:.0%} | 账号 {len(accounts)} | 话题 {len(t_out)}")
    top = t_out[0]
    print("示例话题:", top["title"][:28], "| 属地:", [(p["name"], p["n"]) for p in top["provinces"][:3]])
    for s in top["spreaders"][:3]:
        print(f"   {s['name']} 回帖{s['replies']} 属地={s['province']} 置信{s['confidence']} ({s['evidence_n']}/{s['total_tags']})")


if __name__ == "__main__":
    main()
