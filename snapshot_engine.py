"""M5 快照累积：只有多次快照才能算真实趋势，单次采集不算。

每次运行追加一条快照（时间、总量、各话题回复数），并给出与上一次的差值。
用于后续"实时趋势 / 动态预警"，避免拿单次数据冒充时间序列。

用法：python snapshot_engine.py
输出：.workbuddy/m05/snapshots.jsonl
"""

import collections
import json
import os
from datetime import datetime

RAW = ".workbuddy/m01/hupu_raw.json"
OUT = ".workbuddy/m05/snapshots.jsonl"


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    per = collections.Counter(r["tid"] for r in rows)
    titles = {r["tid"]: r.get("title", "") for r in rows}
    snap = {
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(rows),
        "topics": dict(per),
        "titles": titles,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    prev = None
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            lines = [l for l in f if l.strip()]
        if lines:
            prev = json.loads(lines[-1])
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")

    print(f"快照已写入：{snap['ts']} | 总量 {snap['total']} | 话题 {len(per)}")
    if not prev:
        print("这是第 1 次快照；趋势需要至少 2 次，暂不出结论。")
        return
    delta_total = snap["total"] - prev["total"]
    moved = []
    for tid, n in per.items():
        d = n - prev["topics"].get(tid, 0)
        if d > 0:
            moved.append((d, titles.get(tid, tid)))
    moved.sort(reverse=True)
    print(f"与上次（{prev['ts']}）相比：总量 {delta_total:+d}")
    for d, t in moved[:8]:
        print(f"  +{d:<3} {t[:40]}")


if __name__ == "__main__":
    main()
