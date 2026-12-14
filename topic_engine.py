"""M5 舆情引擎：话题热度榜、阶段判定、专业指数、升温预警。

数据：`.workbuddy/m01/hupu_raw.json`（真实回复，含时间与作者）
口径：只用已有快照；趋势指"该话题按回复时间的历史曲线"，不冒充实时监测。

指数：
    HI 热度   = 0.45×规模 + 0.30×参与 + 0.25×新鲜度（各归一后加权）
    AI 对抗强度 = 风险回复占比 × 500，封顶 100
    BI 参与广度 = 独立作者/回复数 × 100
    CI 参与集中度 = 作者份额 HHI × 100（越接近 100 越集中在少数人）
    FR 新鲜度 = max(0, 100 − 距最后回复小时数×2)
"""

import argparse
import collections
import csv
import json
import math
import os
import re

from scipy.stats import theilslopes

RAW = ".workbuddy/m01/hupu_raw.json"
LABELS = ".workbuddy/m01/hupu_labels_all.csv"
OUT = ".workbuddy/m05/topics.json"

WEIGHTS = {"R2": 1.0, "R1": 0.9, "R5": 0.85, "R3": 0.8, "R4": 0.75}


def clean_title(t):
    t = re.sub(r"\s*-\s*虎扑社区\s*$", "", t or "")
    for _ in range(2):   # 虎扑标题常带两层板块后缀：-国际足球-国际足球资讯-虎扑社区
        t = re.sub(r"\s*-\s*[\u4e00-\u9fa5A-Za-z]{2,8}\s*$", "", t)
    return t.strip() or "未命名话题"


def parse(ts):
    from datetime import datetime
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()

    rows = json.load(open(RAW, encoding="utf-8"))
    labels = {}
    for r in csv.DictReader(open(LABELS, encoding="utf-8-sig")):
        if r.get("labels"):
            labels[r["native_id"]] = r["labels"].split("/")

    by_tid = collections.defaultdict(list)
    for r in rows:
        by_tid[r["tid"]].append(r)

    topics = []
    for tid, rs in by_tid.items():
        times = [parse(r.get("created_at") or "") for r in rs]
        times = [t for t in times if t]
        if not times:
            continue
        authors = collections.Counter(r.get("author_uid") or "" for r in rs if r.get("author_uid"))
        n = len(rs)
        last = max(times)
        first = min(times)

        # 风险
        risky = []
        for r in rs:
            ls = labels.get(r["native_id"])
            if ls:
                risky.append(max(WEIGHTS.get(l, 0.7) for l in ls))
        risk_share = len(risky) / n

        # 小时曲线
        hourly = collections.Counter(t.strftime("%Y-%m-%d %H") for t in times)
        keys = sorted(hourly)
        spark = [hourly[k] for k in keys[-12:]]

        # 阶段：最后 6 小时 vs 前 6 小时
        keys_dt = sorted({t.replace(minute=0, second=0) for t in times})
        stage = "已沉淀"
        slope = 0.0
        if len(times) >= 6 and (last - first).total_seconds() >= 3600:
            split = last
            recent = sum(1 for t in times if (split - t).total_seconds() <= 6 * 3600)
            prev = sum(1 for t in times if 6 * 3600 < (split - t).total_seconds() <= 12 * 3600)
            slope = (recent - prev) / max(1, prev + 1)
            if recent > prev and recent >= 3:
                stage = "升温"
            elif recent == 0:
                stage = "已沉淀"
            elif recent >= prev:
                stage = "平稳"
            else:
                stage = "回落"

        topics.append({
            "tid": tid,
            "title": clean_title(rs[0].get("title")),
            "board": rs[0].get("board", ""),
            "replies": n,
            "authors": len(authors),
            "first": first.strftime("%Y-%m-%d %H:%M"),
            "last": last.strftime("%Y-%m-%d %H:%M"),
            "risk_replies": len(risky),
            "risk_share": round(risk_share, 3),
            "spark": spark,
            "stage": stage,
            "slope": round(slope, 2),
            "_last_dt": last,
        })

    max_r = max(t["replies"] for t in topics)
    max_a = max(t["authors"] for t in topics)
    now = max(t["_last_dt"] for t in topics)

    for t in topics:
        age_h = max(0, (now - t["_last_dt"]).total_seconds() / 3600)
        scale = math.log1p(t["replies"]) / math.log1p(max_r)
        part = math.log1p(t["authors"]) / math.log1p(max_a)
        fresh = max(0.0, 1 - age_h / 24)
        t["HI"] = round(100 * (0.45 * scale + 0.30 * part + 0.25 * fresh), 1)
        t["AI"] = round(min(100, t["risk_share"] * 500), 1)
        t["BI"] = round(t["authors"] / t["replies"] * 100, 1)
        # HHI 集中度
        cnt = collections.Counter()
        for r in by_tid[t["tid"]]:
            if r.get("author_uid"):
                cnt[r["author_uid"]] += 1
        total = sum(cnt.values()) or 1
        hhi = sum((v / total) ** 2 for v in cnt.values())
        t["CI"] = round(hhi * 100, 1)
        t["FR"] = round(max(0, 100 - age_h / 1 * 100 / 24), 1)
        t.pop("_last_dt", None)

    topics.sort(key=lambda x: -x["HI"])
    # 预警收紧：只报真正高热且在升温的少数话题，避免"满屏都是预警"
    p90 = sorted((t["HI"] for t in topics))[max(0, int(len(topics) * 0.9) - 1)]
    alerts = [
        {"tid": t["tid"], "title": t["title"],
         "level": "红" if t["HI"] >= p90 and t["AI"] >= 25 else "橙",
         "reason": f"热度 {t['HI']}（前 10%）· 对抗 {t['AI']} · {t['stage']} · 增速 {t['slope']:+.1f}"}
        for t in topics
        if t["HI"] >= max(85, p90) and t["stage"] == "升温" and (t["AI"] >= 20 or t["slope"] >= 0.5)
    ]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"topics": topics, "alerts": alerts, "generated_from": len(rows)},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"话题 {len(topics)} 个 | 回复 {len(rows)} 条 | 升温预警 {len(alerts)} 条\n")
    print(f"{'HI':>5} {'AI':>5} {'回复':>4} {'作者':>4} {'阶段':<4} 标题")
    for t in topics[:args.top]:
        print(f"{t['HI']:>5.1f} {t['AI']:>5.1f} {t['replies']:>4} {t['authors']:>4} {t['stage']:<4} {t['title'][:34]}")
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
