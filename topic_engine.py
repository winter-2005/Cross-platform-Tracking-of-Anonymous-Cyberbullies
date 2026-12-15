"""M5 舆情引擎 v2：话题热度榜、五分量专业指数、话题风险、动态阈值预警。

按规划 §7.1–7.5 补齐：
    HI = 100 × Σ(w_i × pct(x_i))
    五分量：规模-scale(0.25) · 参与度-participation(0.25) · 增速-growth(0.25)
            · 扩散度-spread(0.15) · 互动强度-interaction(0.10)
    归一化用分位数（pct rank 0–1），不用 max-min（防爆帖把其他话题压到 0）。
    防刷：同一作者在 10 分钟内回复 >5 条时，该窗口只计 1 条。
    话题风险 Risk = 0.5×max(单条 CRI) + 0.3×P90(CRI) + 0.2×HI（复用 risk.topic_risk）。
    预警：动态阈值优先取历史 HI 的 P95（追加写 hi_history.jsonl），样本不足时回退截面 P95。
    榜单：实时榜 / 日榜（当前单日批次=当日汇总）/ 上升榜 / 平台榜。
    其余专业指数：AI 对抗强度 · BI 参与广度 · CI 集中度(HHI) · FR 新鲜度。

数据：`.workbuddy/m01/hupu_raw.json`（真实回复，含时间与作者）
"""

import argparse
import collections
import csv
import json
import math
import os
import re
from datetime import datetime

from risk import risk_hupu, topic_risk

RAW = ".workbuddy/m01/hupu_raw.json"
LABELS = ".workbuddy/m01/hupu_labels_all.csv"
OUT = ".workbuddy/m05/topics.json"
HISTORY = ".workbuddy/m05/hi_history.jsonl"

WEIGHTS = {"R2": 1.0, "R1": 0.9, "R5": 0.85, "R3": 0.8, "R4": 0.75}
HI_WEIGHTS = {"scale": 0.25, "participation": 0.25, "growth": 0.25,
              "spread": 0.15, "interaction": 0.10}
WEIGHTS_VERSION = "hi-v2-5comp-2026-12-15"


def clean_title(t):
    t = re.sub(r"\s*-\s*虎扑社区\s*$", "", t or "")
    for _ in range(2):   # 虎扑标题常带两层板块后缀：-国际足球-国际足球资讯-虎扑社区
        t = re.sub(r"\s*-\s*[\u4e00-\u9fa5A-Za-z]{2,8}\s*$", "", t)
    return t.strip() or "未命名话题"


def parse(ts):
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def pct_rank(vals):
    """分位数归一化：返回 0–1，同值取平均名次。"""
    n = len(vals)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: vals[i])
    out = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        p = ((i + j) / 2.0) / (n - 1) if n > 1 else 0.0
        for k in range(i, j + 1):
            out[order[k]] = p
        i = j + 1
    return out


def effective_replies(rs):
    """防刷：同一作者 10 分钟窗口内 >5 条只计 1 条。返回 (有效条数, 被压条数)。"""
    buckets = collections.defaultdict(list)
    for r in rs:
        t = parse(r.get("created_at") or "")
        uid = r.get("author_uid") or ("_" + r.get("native_id", ""))
        key = (uid, t.strftime("%Y-%m-%d %H") + str(t.minute // 10) if t else "")
        buckets[key].append(r)
    eff = 0
    for items in buckets.values():
        eff += 1 if len(items) > 5 else len(items)
    return eff, len(rs) - eff


def load_history():
    vals = []
    if os.path.exists(HISTORY):
        for line in open(HISTORY, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
                vals.extend(d.get("hi_values") or [])
            except Exception:
                pass
    return vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()

    rows = json.load(open(RAW, encoding="utf-8"))
    labels = {}
    for r in csv.DictReader(open(LABELS, encoding="utf-8-sig")):
        if r.get("labels"):
            labels[r["native_id"]] = r["labels"].split("/")

    # 单条 CRI（复用 risk 的口径），按话题聚合
    cris_by_tid = collections.defaultdict(list)
    for x in risk_hupu(LABELS):
        cris_by_tid[x["id"].split("-")[0]].append(x["cri"])

    by_tid = collections.defaultdict(list)
    for r in rows:
        by_tid[r["tid"]].append(r)

    all_times = [parse(r.get("created_at") or "") for r in rows]
    all_times = [t for t in all_times if t]
    if not all_times:
        print("无有效时间，退出")
        return
    now = max(all_times)

    topics = []
    for tid, rs in by_tid.items():
        times = [parse(r.get("created_at") or "") for r in rs]
        times = [t for t in times if t]
        if not times:
            continue
        authors = collections.Counter(r.get("author_uid") or "" for r in rs if r.get("author_uid"))
        n = len(rs)
        eff, trimmed = effective_replies(rs)
        first, last = min(times), max(times)

        risky = []
        for r in rs:
            ls = labels.get(r["native_id"])
            if ls:
                risky.append(max(WEIGHTS.get(l, 0.7) for l in ls))
        risk_share = len(risky) / n

        hourly = collections.Counter(t.strftime("%Y-%m-%d %H") for t in times)
        keys = sorted(hourly)
        spark = [hourly[k] for k in keys[-12:]]

        # 阶段：最后 6 小时 vs 前 6 小时
        stage, slope = "已沉淀", 0.0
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

        # 增速分量：近 1 小时新增 / 前 1 小时新增（相对批次最后时间 now）
        r1 = sum(1 for t in times if 0 <= (now - t).total_seconds() <= 3600)
        p1 = sum(1 for t in times if 3600 < (now - t).total_seconds() <= 7200)
        growth_raw = r1 / max(1, p1) if (r1 or p1) else 0.0
        boards_cnt = len({r.get("board") for r in rs if r.get("board")})
        spread_raw = boards_cnt + 1   # 单平台 +1；跨平台时再叠加平台数

        topics.append({
            "tid": tid,
            "title": clean_title(rs[0].get("title")),
            "board": rs[0].get("board", ""),
            "replies": n,
            "eff_replies": eff,
            "spam_trimmed": trimmed,
            "authors": len(authors),
            "first": first.strftime("%Y-%m-%d %H:%M"),
            "last": last.strftime("%Y-%m-%d %H:%M"),
            "risk_replies": len(risky),
            "risk_share": round(risk_share, 3),
            "spark": spark,
            "stage": stage,
            "slope": round(slope, 2),
            "_cris": cris_by_tid.get(tid, []),
            "_raw": {
                "scale": float(eff),
                "participation": float(len(authors)),
                "growth": round(growth_raw, 3),
                "spread": float(spread_raw),
                "interaction": round(n / max(1, len(authors)), 3),
            },
            "_last_dt": last,
        })

    # 分位数归一化（0–1）→ HI
    comp_keys = list(HI_WEIGHTS.keys())
    norms = {k: pct_rank([t["_raw"][k] for t in topics]) for k in comp_keys}
    for i, t in enumerate(topics):
        t["norm"] = {k: round(norms[k][i] * 100, 1) for k in comp_keys}
        hi = sum(HI_WEIGHTS[k] * norms[k][i] for k in comp_keys)
        t["HI"] = round(100 * hi, 1)
        t["AI"] = round(min(100, t["risk_share"] * 500), 1)
        t["BI"] = round(t["authors"] / max(1, t["replies"]) * 100, 1)
        cnt = collections.Counter(r.get("author_uid") for r in by_tid[t["tid"]] if r.get("author_uid"))
        total = sum(cnt.values()) or 1
        hhi = sum((v / total) ** 2 for v in cnt.values())
        t["CI"] = round(hhi * 100, 1)
        age_h = max(0, (now - t["_last_dt"]).total_seconds() / 3600)
        t["FR"] = round(max(0.0, 100 - age_h / 24 * 100), 1)
        t["risk_max"] = round(max(t["_cris"]), 1) if t["_cris"] else 0.0
        s = sorted(t["_cris"])
        t["risk_p90"] = round(s[max(0, int(len(s) * 0.9) - 1)], 1) if s else 0.0
        t["risk_topic"] = topic_risk(t["_cris"], t["HI"])

    topics.sort(key=lambda x: (-x["HI"], x["tid"]))
    for t in topics:
        t.pop("_cris", None)
        t.pop("_last_dt", None)

    # 动态阈值：历史同口径 HI 的 P95；不足则回退截面 P95
    hist = load_history()
    cur = sorted(t["HI"] for t in topics)
    cross_p95 = cur[min(len(cur) - 1, max(0, int(round(len(cur) * 0.95)) - 1))]
    if len(hist) >= 20:
        hs = sorted(hist)
        hi_th, basis = hs[min(len(hs) - 1, int(round(len(hs) * 0.95)) - 1)], "history_p95"
    else:
        hi_th, basis = cross_p95, "cross_section_p95_fallback"

    # 预警（按 §7.5：红/橙/黄，结合话题风险与增速）
    alerts = []
    for t in topics:
        risk, up = t["risk_topic"], (t["slope"] > 0 or t["_raw"]["growth"] > 1)
        if risk >= 75 and up and t["HI"] >= hi_th:
            level = "红"
        elif risk >= 60 and up:
            level = "橙"
        elif risk >= 45:
            level = "黄"
        else:
            continue
        alerts.append({
            "tid": t["tid"], "title": t["title"], "level": level,
            "risk_topic": t["risk_topic"], "HI": t["HI"], "AI": t["AI"],
            "stage": t["stage"], "growth": t["_raw"]["growth"],
            "reason": f"话题风险 {t['risk_topic']}（最高 {t['risk_max']} · P90 {t['risk_p90']}）"
                      f" · HI {t['HI']} · 增速 {t['_raw']['growth']} · {t['stage']}",
        })
    alerts.sort(key=lambda x: -x["risk_topic"])
    alerts = alerts[:8]

    # 榜单（存 tid 列表，前端用 topics 映射）
    by_board = collections.defaultdict(list)
    for t in topics:
        by_board[t["board"]].append(t)
    leaderboards = {
        "realtime": [t["tid"] for t in sorted(topics, key=lambda x: -x["HI"])[:15]],
        "daily": [t["tid"] for t in sorted(topics, key=lambda x: -x["HI"])[:15]],
        "daily_note": "当前批次仅单日数据，日榜=当日汇总，非多日日均",
        "rising": [t["tid"] for t in sorted(topics, key=lambda x: (-x["_raw"]["growth"], -x["slope"]))[:10]],
        "platform": {b: [t["tid"] for t in sorted(xs, key=lambda x: -x["HI"])[:8]]
                     for b, xs in by_board.items()},
        "cold_start": {"rising_available": len(hist) >= 20,
                       "note": "上升榜在历史基线不足时只代表相对增速，不代表持续上升"},
    }

    # 写入（先去掉内部字段用于 JSON）
    for t in topics:
        t["raw"] = t.pop("_raw")

    out = {
        "weights": {"HI": HI_WEIGHTS, "risk": {"max": 0.5, "p90": 0.3, "hi": 0.2}},
        "weights_version": WEIGHTS_VERSION,
        "threshold": {"hi_p95": hi_th, "basis": basis, "history_samples": len(hist)},
        "topics": topics,
        "alerts": alerts,
        "leaderboards": leaderboards,
        "generated_from": len(rows),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 追加历史 HI 供下次动态阈值
    with open(HISTORY, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": now.strftime("%Y-%m-%d %H:%M:%S"),
                            "weights_version": WEIGHTS_VERSION,
                            "hi_values": [t["HI"] for t in topics]}, ensure_ascii=False) + "\n")

    print(f"话题 {len(topics)} | 回复 {len(rows)} | 预警 {len(alerts)} | 阈值 {hi_th:.1f} ({basis})")
    print(f"{'HI':>5} {'风险':>5} {'AI':>4} {'回复':>4} {'阶段':<4} 标题")
    for t in topics[:args.top]:
        print(f"{t['HI']:>5.1f} {t['risk_topic']:>5.1f} {t['AI']:>4.0f} {t['replies']:>4} {t['stage']:<4} {t['title'][:32]}")
    if alerts:
        print("\n预警:")
        for a in alerts[:5]:
            print(f"  [{a['level']}] {a['title'][:24]} · {a['reason']}")
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
