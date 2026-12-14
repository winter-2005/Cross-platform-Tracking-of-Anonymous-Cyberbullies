"""每小时快照：重新采集少量帖子，记录各话题回复数，供趋势计算。

与 snapshot_engine.py 的区别：那个只读已有文件（不会变），这个会真的重新抓，
所以两次快照之间的差值才有意义。

用法：
    python snapshot_job.py --once
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

OUT = ".workbuddy/m05/snapshots.jsonl"
BOARDS = [("bxj", 3), ("yingshi", 2)]


def run_once():
    from hupu_collect import list_threads, parse_thread
    per_topic, total = {}, 0
    for board, n in BOARDS:
        try:
            tids = list_threads(board)[:n]
        except Exception as e:
            print(f"  {board} 列表失败 {type(e).__name__}")
            continue
        for tid in tids:
            try:
                rows = parse_thread(tid, board)
            except Exception:
                rows = []
            if rows:
                per_topic[tid] = len(rows)
                total += len(rows)
            time.sleep(1.0)

    if not per_topic:
        print("  未采到任何帖子，跳过本次快照")
        return None

    snap = {"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total": total, "topics": per_topic}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")
    print(f"  快照 {snap['ts']} | 帖子 {len(per_topic)} | 回复 {total}")
    return snap


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    if args.once:
        run_once()
    else:
        ap.print_help()
