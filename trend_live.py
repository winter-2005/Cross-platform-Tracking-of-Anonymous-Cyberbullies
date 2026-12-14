"""M5 趋势：只用同一范围的连续快照算增量，避免把不同口径混在一起。

比较对象：最近两次"话题集合相同"的快照（由 snapshot_job 每小时写入）。
输出：.workbuddy/m05/trend.json
"""

import json
import os

SNAP = ".workbuddy/m05/snapshots.jsonl"
OUT = ".workbuddy/m05/trend.json"


def comparable(snaps):
    """筛出同一批话题的快照（键集合一致），按时间排序。"""
    groups = {}
    for s in snaps:
        key = tuple(sorted((s.get("topics") or {}).keys()))
        if len(key) < 3 or len(key) > 8:
            continue
        groups.setdefault(key, []).append(s)
    best = max(groups.values(), key=len) if groups else []
    return sorted(best, key=lambda x: x["ts"])


def main():
    if not os.path.exists(SNAP):
        print("没有快照文件")
        return
    snaps = [json.loads(l) for l in open(SNAP, encoding="utf-8") if l.strip()]
    seq = comparable(snaps)
    if len(seq) < 2:
        print(f"同范围快照只有 {len(seq)} 次，趋势需要至少 2 次；暂不出结论。")
        json.dump({"ready": False, "comparable": len(seq), "points": []},
                  open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return

    a, b = seq[-2], seq[-1]
    delta, risers = {}, []
    for tid, n in b["topics"].items():
        d = n - a["topics"].get(tid, 0)
        delta[tid] = d
        if d > 0:
            risers.append({"tid": tid, "delta": d, "now": n})
    risers.sort(key=lambda x: -x["delta"])

    out = {
        "ready": True,
        "from": a["ts"], "to": b["ts"],
        "total_delta": b["total"] - a["total"],
        "topics": delta,
        "risers": risers,
        "points": [{"ts": s["ts"], "total": s["total"]} for s in seq[-12:]],
        "note": "同范围快照间的真实增量；不包含未重复采集的话题",
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"对比 {a['ts']} → {b['ts']}：总量 {out['total_delta']:+d}")
    for r in risers[:5]:
        print(f"  +{r['delta']} {r['tid']}（当前 {r['now']}）")
    if not risers:
        print("  这段时间没有新增回复（正常：同一批老帖已沉淀）")


if __name__ == "__main__":
    main()
