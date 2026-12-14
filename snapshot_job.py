"""每小时快照（固定话题集）：保证相邻快照可比。

第一次运行选定 5 个帖子并写入 snapshot_topics.json；以后每次都采同一批，
这样两次快照的计数差才是真实增量（而不是"换了几个帖子"）。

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
TOPICS = ".workbuddy/m05/snapshot_topics.json"
BOARDS = [("bxj", 3), ("yingshi", 2)]


def pick_topics():
    from hupu_collect import list_threads
    picked = {}
    for board, n in BOARDS:
        try:
            tids = list_threads(board)[:n]
        except Exception:
            tids = []
        for tid in tids:
            picked[tid] = board
        time.sleep(1.0)
    return picked


def run_once():
    from hupu_collect import parse_thread

    if os.path.exists(TOPICS):
        topics = json.load(open(TOPICS, encoding="utf-8"))
    else:
        topics = pick_topics()
        if topics:
            os.makedirs(os.path.dirname(TOPICS), exist_ok=True)
            json.dump(topics, open(TOPICS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print(f"  已固定话题集：{len(topics)} 个帖子")

    per_topic, total = {}, 0
    for tid, board in topics.items():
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
    try:
        import trend_live
        trend_live.main()
    except Exception as e:
        print("  趋势更新失败", type(e).__name__, str(e)[:60])
    return snap


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    if args.once:
        run_once()
    else:
        ap.print_help()
