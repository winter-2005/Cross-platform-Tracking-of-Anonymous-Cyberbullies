"""M5 趋势外推（24–72h 的简化版）：只在同范围快照足够时给线性外推。

少于 3 个点直接拒绝：两点连线的"预测"没有意义。
输出：.workbuddy/m05/forecast.json
"""

import json
import os

import numpy as np

SNAP = ".workbuddy/m05/snapshots.jsonl"
OUT = ".workbuddy/m05/forecast.json"


def main():
    if not os.path.exists(SNAP):
        print("没有快照")
        return
    snaps = [json.loads(l) for l in open(SNAP, encoding="utf-8") if l.strip()]
    # 固定话题集：允许个别帖子临时为空
    try:
        canon = set(json.load(open(".workbuddy/m05/snapshot_topics.json", encoding="utf-8")))
    except Exception:
        canon = set()
    # 外推要求"完整话题集"的快照；缺帖会让总量忽高忽低
    seq = [s for s in snaps
           if canon and set((s.get("topics") or {}).keys()) == canon]
    seq.sort(key=lambda s: s["ts"])

    from datetime import datetime
    span_h = 0.0
    if len(seq) >= 2:
        t0 = datetime.strptime(seq[0]["ts"], "%Y-%m-%d %H:%M:%S")
        t1 = datetime.strptime(seq[-1]["ts"], "%Y-%m-%d %H:%M:%S")
        span_h = (t1 - t0).total_seconds() / 3600

    if len(seq) < 4 or span_h < 2:
        out = {"ready": False, "points": len(seq), "span_hours": round(span_h, 2),
               "need": "≥4 个快照且跨度 ≥2 小时",
               "note": "点数或时间跨度不足，噪声会被误读成趋势；暂不外推"}
        json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"同范围快照 {len(seq)} 个，跨度 {span_h:.2f} 小时；条件不足，暂不外推。")
        return

    y = np.array([s["total"] for s in seq], dtype=float)
    x = np.arange(len(y))
    k, b = np.polyfit(x, y, 1)
    preds = [round(float(k * (len(y) + i) + b), 1) for i in range(1, 4)]
    out = {
        "ready": True, "points": len(seq),
        "slope_per_snapshot": round(float(k), 2),
        "last_total": int(y[-1]),
        "next": preds,
        "note": "线性外推，仅作方向参考；样本点数少时不代表真实拐点",
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"斜率 {k:+.2f}/次，当前 {int(y[-1])}，后续三次预计 {preds}")


if __name__ == "__main__":
    main()
