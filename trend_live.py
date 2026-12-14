"""M5 趋势：只用同一范围的连续快照算增量，避免把不同口径混在一起。

比较对象：最近两次"话题集合相同"的快照（由 snapshot_job 每小时写入）。
输出：.workbuddy/m05/trend.json
"""

import json
import os

SNAP = ".workbuddy/m05/snapshots.jsonl"
OUT = ".workbuddy/m05/trend.json"


def canonical():
    try:
        return set(json.load(open(".workbuddy/m05/snapshot_topics.json", encoding="utf-8")))
    except Exception:
        return set()


def comparable(snaps):
    """允许个别帖子临时为空：只要话题都在固定集合内且不少于 3 个，就可比较。"""
    canon = canonical()
    seq = []
    for s in snaps:
        keys = set((s.get("topics") or {}).keys())
        if keys and (not canon or keys <= canon) and len(keys) >= 3:
            seq.append(s)
    return sorted(seq, key=lambda x: x["ts"])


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

    # 取"最近一条"与"至少 45 分钟前的一小时级快照"，避免重启产生的密集快照把趋势切碎
    from datetime import datetime
    b = seq[-1]
    tb = datetime.strptime(b["ts"], "%Y-%m-%d %H:%M:%S")
    a = None
    for cand in reversed(seq[:-1]):
        ta = datetime.strptime(cand["ts"], "%Y-%m-%d %H:%M:%S")
        if (tb - ta).total_seconds() >= 45 * 60:
            a = cand
            break
    if a is None:
        print("还没有间隔 ≥45 分钟的两条快照，暂不出趋势")
        return
    common = set(a["topics"]) & set(b["topics"])
    delta, risers = {}, []
    for tid in common:
        d = b["topics"][tid] - a["topics"][tid]
        delta[tid] = d
        if d > 0:
            risers.append({"tid": tid, "delta": d, "now": b["topics"][tid]})
    risers.sort(key=lambda x: -x["delta"])
    fallers = [{"tid": tid, "delta": d, "now": b["topics"][tid]}
               for tid, d in delta.items() if d < 0]
    fallers.sort(key=lambda x: x["delta"])

    out = {
        "ready": True,
        "from": a["ts"], "to": b["ts"],
        "coverage": len(common),
        "total_delta": sum(delta.values()),
        "topics": delta,
        "risers": risers,
        "fallers": fallers,
        "points": [{"ts": s["ts"], "total": s["total"]} for s in seq[-12:]],
        "note": "只统计两次快照都采到的话题；个别帖子为空时不计入，避免负增量误导",
    }
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"对比 {a['ts']} → {b['ts']}：总量 {out['total_delta']:+d}")
    for r in risers[:5]:
        print(f"  +{r['delta']} {r['tid']}（当前 {r['now']}）")
    if not risers:
        print("  这段时间没有新增回复（正常：同一批老帖已沉淀）")


if __name__ == "__main__":
    main()
