"""近 24 小时三平台发帖量趋势（真实原始时间，小时级）。

口径：
- 横轴：过去 24 个小时（含当前小时，按发帖时间 created_at 落在哪个小时）
- 纵轴：该小时发布的公开帖/评论条数（虎扑 + 微博 + 贴吧）
- 来源：.workbuddy/m01/{hupu,weibo,tieba}_raw.json，随每次采集/巡检重算
输出：.workbuddy/m05/trend.json
"""

import collections
import json
import os
from datetime import datetime, timedelta

RAW = [
    ("hupu", ".workbuddy/m01/hupu_raw.json"),
    ("weibo", ".workbuddy/m01/weibo_raw.json"),
    ("tieba", ".workbuddy/m01/tieba_raw.json"),
]
OUT = ".workbuddy/m05/trend.json"


def parse(ts):
    if not ts:
        return None
    ts = str(ts).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%a %b %d %H:%M:%S %z %Y", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            d = datetime.strptime(ts, fmt)
            if d.tzinfo is not None:
                d = d.replace(tzinfo=None) - d.utcoffset()
            return d
        except Exception:
            pass
    try:
        d = datetime.fromisoformat(ts)
        return d.replace(tzinfo=None) - d.utcoffset() if d.tzinfo else d
    except Exception:
        return None


def main():
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    slots = [now - timedelta(hours=i) for i in range(23, -1, -1)]
    cur = {k: collections.Counter() for k in slots}
    prev = collections.Counter()
    prev_from = slots[0] - timedelta(hours=24)
    prev_slots = {slots[0] - timedelta(hours=i) for i in range(1, 25)}
    counts = {"hupu": 0, "weibo": 0, "tieba": 0}
    for key, path in RAW:
        if not os.path.exists(path):
            continue
        try:
            rows = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        for r in rows:
            d = parse(r.get("created_at"))
            if not d:
                continue
            h = d.replace(minute=0, second=0, microsecond=0)
            if h in cur:
                cur[h][key] += 1
                counts[key] += 1
            elif h in prev_slots:
                prev[h] += 1

    points = []
    for h in slots:
        c = cur[h]
        points.append({
            "ts": h.strftime("%m-%d %H:00"),
            "hour": h.strftime("%H:00"),
            "hupu": c["hupu"], "weibo": c["weibo"], "tieba": c["tieba"],
            "total": c["hupu"] + c["weibo"] + c["tieba"],
        })
    peak = max(points, key=lambda p: p["total"]) if points else None
    total = sum(p["total"] for p in points)
    prev_total = sum(prev.values())
    out = {
        "ready": total > 0,
        "definition": "过去 24 小时按发帖时间统计的三平台公开帖/评论条数（小时级），横轴为时刻、纵轴为条数/小时",
        "x_label": "时刻（近 24 小时，逐小时）",
        "y_label": "公开发帖量（条/小时）",
        "from": slots[0].strftime("%Y-%m-%d %H:00") if slots else "",
        "to": slots[-1].strftime("%Y-%m-%d %H:00") if slots else "",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "points": points,
        "counts": counts,
        "total": total,
        "prev_total": prev_total,
        "peak": {"hour": peak["hour"], "ts": peak["ts"], "total": peak["total"]} if peak else None,
        "note": "按发帖时间（非采集时间）分桶；数据来自本地采集的公开帖/评论，随巡检刷新。",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"trend ok: 近24h {total} 条（虎扑 {counts['hupu']} / 微博 {counts['weibo']} / 贴吧 {counts['tieba']}）"
          f" 峰值 {peak['hour']} {peak['total']} 条 | 前24h {prev_total} 条")


if __name__ == "__main__":
    main()
