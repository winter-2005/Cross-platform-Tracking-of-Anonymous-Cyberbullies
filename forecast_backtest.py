"""M5 预测回测：时间留出（walk-forward）检验，用现有单批数据做样本外评估。

做法：
  对每个可拟合话题，在小时累计回复曲线上做扩窗留出：
    - 取 cutoff（至少已有 4 个观测小时点），只用 <= cutoff 的数据重新拟合 Logistic；
    - 预测 cutoff + H 小时的累计回复数（H=6h，与 forecast.py 的 +6h 一致），给 ±1.96·RMSE 区间；
    - 和留出段真实累计比较：APE、区间是否覆盖；同时算"持续不变"基线（pred=cutoff 累计）的 APE。
    - 下一个 cutoff 至少往后跳 H 小时，减少重叠。

局限（如实写进输出）：
  - 同一批数据的时间切分，不是多日滚动回测；只有 6h 视界，没有 24h；
  - 能进入回测的话题数受单批数据时间跨度限制（预计 3 个，不到规划说的 10 个）；
  - forecast_log.jsonl 已开始记录每次线上预测，等后续多日数据到位后可做真正的前向回填。

输出：.workbuddy/m05/forecast_backtest.json
"""

import collections
import json
import math
import os
from datetime import datetime

import numpy as np
from scipy.stats import t as tdist

from forecast import RAW, TOPICS, logistic, series, fit_curve

OUT = ".workbuddy/m05/forecast_backtest.json"
H = 6


def observed_at(xs, ys, t):
    """t 时刻（小时）的真实累计回复数：取 <= t 的最后一个观测桶。"""
    idx = int(np.searchsorted(xs, t, side="right")) - 1
    if idx < 0:
        return None
    return float(ys[idx])


def backtest_topic(rs):
    s = series(rs)
    if not s:
        return None
    xs, ys = s
    last_h = float(xs[-1])
    if fit_curve(xs, ys) is None:      # 与 forecast.py 的入选条件一致
        return None

    windows = []
    prev_cut = None
    for i in range(3, len(xs)):
        cut = float(xs[i])
        if prev_cut is not None and cut < prev_cut + H:
            continue
        target = cut + H
        if target > last_h + 1e-9:
            break
        xs_p, ys_p = xs[:i + 1], ys[:i + 1]
        f = fit_curve(xs_p, ys_p)
        if not f:
            continue
        K, r, t0, rmse = f
        obs = observed_at(xs, ys, target)
        if obs is None:
            continue
        pred = float(logistic(target, K, r, t0))
        lo = max(float(ys_p[-1]), pred - 1.96 * rmse)
        hi = pred + 1.96 * rmse
        ape = abs(pred - obs) / max(obs, 1.0)
        naive = abs(float(ys_p[-1]) - obs) / max(obs, 1.0)
        # 诊断：标准外推预测区间（杠杆项 + t 分位）——不是现行展示公式，只看覆盖率能否接近目标
        n_fit = len(xs_p)
        xbar = float(xs_p.mean())
        sxx = float(((xs_p - xbar) ** 2).sum())
        lever = math.sqrt(1.0 + 1.0 / n_fit + (target - xbar) ** 2 / max(sxx, 1e-9))
        tcrit = float(tdist.ppf(0.975, max(1, n_fit - 3)))
        pi_w = tcrit * rmse * lever
        pi_lo = max(float(ys_p[-1]), pred - pi_w)
        pi_hi = pred + pi_w
        windows.append({
            "cutoff_h": round(cut, 1), "target_h": round(target, 1),
            "obs": obs, "pred": round(pred, 1),
            "lo": round(lo, 1), "hi": round(hi, 1),
            "ape_pct": round(ape * 100, 1),
            "naive_ape_pct": round(naive * 100, 1),
            "covered": bool(lo - 1e-9 <= obs <= hi + 1e-9),
            "pi_lo": round(pi_lo, 1), "pi_hi": round(pi_hi, 1),
            "covered_pi": bool(pi_lo - 1e-9 <= obs <= pi_hi + 1e-9),
            "n_fit_points": n_fit,
        })
        prev_cut = cut
    if not windows:
        return None
    return windows


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    topics = json.load(open(TOPICS, encoding="utf-8"))["topics"]
    by_tid = collections.defaultdict(list)
    for r in rows:
        by_tid[r["tid"]].append(r)

    out_topics, skipped = [], 0
    for t in sorted(topics, key=lambda x: -x["replies"]):
        w = backtest_topic(by_tid.get(t["tid"], []))
        if not w:
            skipped += 1
            continue
        mape = round(sum(x["ape_pct"] for x in w) / len(w), 1)
        naive = round(sum(x["naive_ape_pct"] for x in w) / len(w), 1)
        cov = round(sum(1 for x in w if x["covered"]) / len(w) * 100, 1)
        out_topics.append({
            "tid": t["tid"], "title": t["title"][:44], "board": t.get("board", ""),
            "replies": t["replies"], "windows": w,
            "mape_pct": mape, "naive_mape_pct": naive, "coverage_pct": cov,
        })

    pts = [x for t in out_topics for x in t["windows"]]
    n = len(pts)
    obs_sum = sum(max(x["obs"], 1.0) for x in pts) or 1.0
    summary = {
        "topics": len(out_topics), "points": n,
        "horizon_h": H,
        "mape": round(sum(x["ape_pct"] for x in pts) / n, 1) if n else None,
        "naive_mape": round(sum(x["naive_ape_pct"] for x in pts) / n, 1) if n else None,
        "wmape": round(sum(abs(x["pred"] - x["obs"]) for x in pts) / obs_sum * 100, 1) if n else None,
        "naive_wmape": round(sum(abs(x["obs"] * x["naive_ape_pct"] / 100) for x in pts) / obs_sum * 100, 1) if n else None,
        "coverage_pct": round(sum(1 for x in pts if x["covered"]) / n * 100, 1) if n else None,
        "coverage_pi_pct": round(sum(1 for x in pts if x["covered_pi"]) / n * 100, 1) if n else None,
        "pass_mape": (sum(x["ape_pct"] for x in pts) / n <= 30.0) if n else None,
        "pass_coverage": (sum(1 for x in pts if x["covered"]) / n >= 0.70) if n else None,
        "pass_coverage_pi": (sum(1 for x in pts if x["covered_pi"]) / n >= 0.70) if n else None,
        "ten_topics_met": len(out_topics) >= 10,
    }
    summary["interval_diagnostics"] = {
        "current_formula": "拟合值 ± 1.96·RMSE（forecast.py 现行公式）",
        "current_coverage_pct": summary["coverage_pct"],
        "prediction_interval_formula": "拟合值 ± t(0.975, max(1,n-3))·RMSE·sqrt(1+1/n+(x0-xbar)^2/Sxx)，下界截断到当前累计",
        "prediction_interval_coverage_pct": summary["coverage_pi_pct"],
        "note": "现行 ±1.96·RMSE 用的是样本内残差，未含外推杠杆；换成标准预测区间后覆盖到 "
                f"{summary['coverage_pi_pct']}%，仍{'未' if not summary['pass_coverage_pi'] else ''}达 70% 目标。"
                "若再叠加计数噪声 sqrt(pred) 可把覆盖推到 97%+，但区间宽到几乎必中，未采用。",
    }
    out = {
        "status": "ok" if n else "insufficient_data",
        "method": "同批数据扩窗留出（walk-forward，Logistic 重拟合，残差区间 ±1.96·RMSE）",
        "horizon_h": H,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "summary": summary,
        "limitations": [
            "单批数据的时间切分，不是多日滚动回测",
            "只有 %sh 视界，未覆盖规划的 +24h" % H,
            "受数据时间跨度限制，能回测的话题数为 %d（规划要求 10 个）" % len(out_topics),
            "同一话题的多个窗口共享重叠数据，点之间存在相关性",
        ],
        "skipped_topics": skipped,
        "topics": out_topics,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    sm = summary
    print(f"backtest status={out['status']} 话题={sm['topics']} 点={sm['points']} "
          f"MAPE={sm['mape']}% (基线 {sm['naive_mape']}%) WMAPE={sm['wmape']}% (基线 {sm['naive_wmape']}%) "
          f"现行区间覆盖={sm['coverage_pct']}% t预测区间覆盖={sm['coverage_pi_pct']}%")
    for t in out_topics:
        print(f"  {t['title'][:22]:<22} 窗口{len(t['windows']):>2} MAPE {t['mape_pct']}% "
              f"基线 {t['naive_mape_pct']}% 覆盖 {t['coverage_pct']}%")


if __name__ == "__main__":
    main()
