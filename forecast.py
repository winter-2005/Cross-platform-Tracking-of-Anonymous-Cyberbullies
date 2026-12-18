"""M5 走向预测：对热度话题的回复累计曲线做 Logistic 饱和拟合，输出 +6h/+24h 区间。

方法（按规划 §7.3 第一层，单批次数据 <24 点）：
    y(t) = K / (1 + exp(-r × (t − t0)))     K=天花板 r=增速 t0=拐点
    区间 = 拟合值 ± 1.96 × 残差 RMSE（下界截断到当前累计值，累计量不可下降）

诚实边界：
    - 只有单批次（一个快照）的回复时间序列，**未做多日滚动回测**，不能当验收预测；
    - 每次运行把预测写入 forecast_log.jsonl（时间戳 + 话题 + 预测值/区间），
      供后续多日数据到位后做前向回填；
    - 同批数据的时间留出检验见 forecast_backtest.py，结果摘要嵌进本文件的 backtest 字段；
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
LOG = ".workbuddy/m05/forecast_log.jsonl"
BACKTEST = ".workbuddy/m05/forecast_backtest.json"
MAX_TOPICS = 8


def parse(ts):
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def logistic(t, K, r, t0):
    return K / (1.0 + np.exp(-r * (t - t0)))


def series(rs):
    """回复流 → (小时数组 xs, 累计回复数数组 ys)；观测小时点 <4 返回 None。"""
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
    return xs, ys


def fit_curve(xs, ys):
    """拟合 Logistic（K/r/t0）并返回残差 RMSE；失败或样本太薄返回 None。"""
    if len(xs) < 4 or ys[-1] < 5:
        return None
    try:
        from scipy.optimize import curve_fit
        p0 = [max(ys[-1] * 1.6, ys[-1] + 1), 0.4, float(xs[-1])]
        popt, _ = curve_fit(
            logistic, xs, ys, p0=p0,
            bounds=([ys[-1] * 1.0, 0.02, -24.0], [ys[-1] * 8.0, 5.0, xs[-1] + 48.0]),
            maxfev=6000,
        )
        K, r, t0 = [float(x) for x in popt]
    except Exception:
        return None
    pred = logistic(xs, K, r, t0)
    rmse = float(np.sqrt(np.mean((pred - ys) ** 2)))
    return K, r, t0, rmse


def interval(K, r, t0, rmse, last_h, last_y, dh):
    y = float(logistic(last_h + dh, K, r, t0))
    lo = max(last_y, y - 1.96 * rmse)
    hi = max(y + 1.96 * rmse, last_y)
    return {"point": round(y, 1), "lo": round(lo, 1), "hi": round(hi, 1)}


def fit_topic(rs):
    s = series(rs)
    if not s:
        return None
    xs, ys = s
    f = fit_curve(xs, ys)
    if not f:
        return None
    K, r, t0, rmse = f
    last_h, last_y = float(xs[-1]), float(ys[-1])
    return {
        "points": len(xs), "hours_span": int(last_h),
        "observed_last": round(last_y, 1),
        "K": round(K, 1), "r": round(r, 3), "t0_h": round(t0, 2),
        "rmse": round(rmse, 2),
        "p6h": interval(K, r, t0, rmse, last_h, last_y, 6),
        "p24h": interval(K, r, t0, rmse, last_h, last_y, 24),
    }


def append_log(out):
    """每次预测落一行/话题，供未来多日数据做前向回填（不覆盖历史）。"""
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    n = 0
    with open(LOG, "a", encoding="utf-8") as f:
        for t in out.get("topics", []):
            rec = {
                "logged_at": ts, "tid": t["tid"], "title": t.get("title", ""),
                "HI": t.get("HI"), "observed_last": t.get("observed_last"),
                "points": t.get("points"), "hours_span": t.get("hours_span"),
                "K": t.get("K"), "r": t.get("r"), "t0_h": t.get("t0_h"),
                "rmse": t.get("rmse"), "p6h": t.get("p6h"), "p24h": t.get("p24h"),
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return n


def load_backtest():
    """读同批数据时间留出回测的摘要；没有则返回 None。"""
    if not os.path.exists(BACKTEST):
        return None
    try:
        bt = json.load(open(BACKTEST, encoding="utf-8"))
    except Exception:
        return None
    sm = bt.get("summary") or {}
    if not sm.get("points"):
        return None
    return {
        "method": bt.get("method", ""),
        "horizon_h": bt.get("horizon_h"),
        "topics": sm.get("topics"), "points": sm.get("points"),
        "mape": sm.get("mape"), "coverage_pct": sm.get("coverage_pct"),
        "coverage_pi_pct": sm.get("coverage_pi_pct"),
        "wmape": sm.get("wmape"), "naive_mape": sm.get("naive_mape"),
        "naive_wmape": sm.get("naive_wmape"),
        "generated_at": bt.get("generated_at"),
        "note": "同批数据扩窗留出（walk-forward，视界 %sh），不是多日滚动回测" % bt.get("horizon_h"),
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

    bt = load_backtest()
    ready = len(out_topics) > 0
    note = ("单批次回复累计曲线拟合（观测小时点 4–14 个）；多日滚动回测未做，"
            "区间仅表示拟合残差范围，不能当验收预测。")
    if bt:
        note = ("单批次回复累计曲线拟合；同批数据扩窗留出回测（视界 %sh）：MAPE %s%%（持平基线 %s%%），"
                "现行区间覆盖 %s%%，标准 t 预测区间覆盖 %s%%（目标 70%%）；不是多日滚动回测。"
                % (bt.get("horizon_h"), bt.get("mape"), bt.get("naive_mape"),
                   bt.get("coverage_pct"), bt.get("coverage_pi_pct")))
    out = {
        "ready": ready,
        "method": "Logistic 拟合（K/r/t0）+ 残差区间 ±1.96·RMSE",
        "backtested": bool(bt and bt.get("points")),
        "backtest": bt,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": note,
        "topics": out_topics,
        "skipped_topics": skipped,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n_log = append_log(out)
    print(f"forecast ready={ready} 话题={len(out_topics)} 跳过={skipped} 日志+{n_log} "
          f"回测={'有' if bt else '无'}")
    for x in out_topics[:5]:
        print(f"  {x['title'][:22]:<22} 观测{x['observed_last']:>4} → +6h {x['p6h']['point']} [{x['p6h']['lo']},{x['p6h']['hi']}]"
              f" · +24h {x['p24h']['point']} [{x['p24h']['lo']},{x['p24h']['hi']}] rmse={x['rmse']}")


if __name__ == "__main__":
    main()
