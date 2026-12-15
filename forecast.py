"""M5 走向预测：对热度话题的回复累计曲线做 Logistic 饱和拟合，输出 +6h/+24h 区间。

方法（按规划 §7.3 第一层，单批次数据 <24 点）：
    y(t) = K / (1 + exp(-r × (t − t0)))     K=天花板 r=增速 t0=拐点
    区间 = 拟合值 ± 1.96 × 残差 RMSE（下界截断到当前累计值，累计量不可下降）

诚实边界：
    - 只有单批次（一个快照）的回复时间序列，**没有回测**，不能作为验收预测；
    - 每 24h 回填真实值并算 MAPE 是下一步，需多日快照；
    - 观测小时点 <4 的话题跳过，不做预测。

输出：.workbuddy/m05/forecast.json
"""

import collections
import json
import os
from datetime import datetime

import numpy as np

RAW = ".workbuddy/m01/hupu_raw.json"
TOPICS = ".workbuddy/m05/topics.json"
OUT = ".workbuddy/m05/forecast.json"
MAX_TOPICS = 8


def parse(ts):
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def logistic(t, K, r, t0):
    return K / (1.0 + np.exp(-r * (t - t0)))


def fit_topic(rs):
    times = sorted(t for t in (parse(r.get("created_at") or "") for r in rs) if t)
    if len(times) < 4:
        return None
    t0_dt = times[0]
    buckets = collections.Counter()
    for t in times:
        buckets[int((t - t0_dt).total_seconds() // 3600)] += 1
    hours = sorted(buckets)
    if len(hours) < 4:
        return None
    xs = np.array(hours, dtype=float)
    ys = np.cumsum([buckets[h] for h in hours]).astype(float)
    if ys[-1] < 5:
        return None
    try:
        from scipy.optimize import curve_fit
        p0 = [max(ys[-1] * 1.6, ys[-1] + 1), 0.4, float(hours[-1])]
        popt, _ = curve_fit(
            logistic, xs, ys, p0=p0,
            bounds=([ys[-1] * 1.0, 0.02, -24.0], [ys[-1] * 8.0, 5.0, hours[-1] + 48.0]),
            maxfev=6000,
        )
        K, r, t0 = [float(x) for x in popt]
    except Exception:
        return None
    pred = logistic(xs, K, r, t0)
    rmse = float(np.sqrt(np.mean((pred - ys) ** 2)))
    last_h = float(hours[-1])
    last_y = float(ys[-1])

    def at(dh):
        y = float(logistic(last_h + dh, K, r, t0))
        lo = max(last_y, y - 1.96 * rmse)
        hi = max(y + 1.96 * rmse, last_y)
        return {"point": round(y, 1), "lo": round(lo, 1), "hi": round(hi, 1)}

    return {
        "points": len(hours), "hours_span": int(last_h),
        "observed_last": round(last_y, 1),
        "K": round(K, 1), "r": round(r, 3), "t0_h": round(t0, 2),
        "rmse": round(rmse, 2),
        "p6h": at(6), "p24h": at(24),
    }


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    topics = json.load(open(TOPICS, encoding="utf-8"))["topics"]
    by_tid = collections.defaultdict(list)
    for r in rows:
        by_tid[r["tid"]].append(r)

    out_topics, skipped = [], 0
    for t in sorted(topics, key=lambda x: -x["replies"]):
        if len(out_topics) >= MAX_TOPICS:
            break
        fit = fit_topic(by_tid.get(t["tid"], []))
        if not fit:
            skipped += 1
            continue
        out_topics.append({
            "tid": t["tid"], "title": t["title"][:44], "board": t.get("board", ""),
            "HI": t["HI"], "replies": t["replies"], **fit,
        })

    ready = len(out_topics) > 0
    out = {
        "ready": ready,
        "method": "Logistic 拟合（K/r/t0）+ 残差区间 ±1.96·RMSE",
        "backtested": False,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": ("单批次回复累计曲线拟合，观测点 4–14 个；未回测，"
                 "区间仅表示拟合残差范围，不能当验收预测；多日快照积累后 24h 回填算 MAPE。"),
        "topics": out_topics,
        "skipped_topics": skipped,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"forecast ready={ready} 话题={len(out_topics)} 跳过={skipped}")
    for x in out_topics[:5]:
        print(f"  {x['title'][:22]:<22} 观测{x['observed_last']:>4} → +6h {x['p6h']['point']} [{x['p6h']['lo']},{x['p6h']['hi']}]"
              f" · +24h {x['p24h']['point']} [{x['p24h']['lo']},{x['p24h']['hi']}] rmse={x['rmse']}")


if __name__ == "__main__":
    main()
