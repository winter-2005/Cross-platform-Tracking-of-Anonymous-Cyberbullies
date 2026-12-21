"""虎扑热帖增量刷新：各板块取当前前列帖子 → 解析主帖/回复 → 合并进 hupu_raw.json。

用于后台自动巡检（不覆盖存量，只按 native_id 追加新行）。
用法：python scripts/hupu_hot_refresh.py --boards bxj,yingshi,all-nba --threads 1 --sleep 0.6
"""

import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from hupu_collect import list_threads, parse_thread  # noqa: E402

HUPU = os.path.join(ROOT, ".workbuddy/m01/hupu_raw.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boards", default="bxj,yingshi,all-nba")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--sleep", type=float, default=0.6)
    args = ap.parse_args()

    boards = [b.strip() for b in args.boards.split(",") if b.strip()]
    rows, tried = [], 0
    for board in boards:
        try:
            tids = list_threads(board)[:args.threads]
        except Exception as e:
            print(f"  板块 {board} 列表失败 {type(e).__name__}", flush=True)
            continue
        for tid in tids:
            tried += 1
            try:
                rows.extend(parse_thread(tid, board))
            except Exception as e:
                print(f"  {tid} 解析失败 {type(e).__name__}", flush=True)
            time.sleep(args.sleep)

    old = []
    if os.path.exists(HUPU):
        try:
            old = json.load(open(HUPU, encoding="utf-8"))
        except Exception:
            old = []
    by = {r.get("native_id"): r for r in old if r.get("native_id")}
    new = 0
    for r in rows:
        k = r.get("native_id")
        if k and k not in by:
            by[k] = r
            new += 1
    merged = list(by.values())
    os.makedirs(os.path.dirname(HUPU), exist_ok=True)
    json.dump(merged, open(HUPU, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[hupu] 热帖刷新：板块 {len(boards)} / 试 {tried} 帖 / 抓 {len(rows)} 条 / 新增 {new}（累计 {len(merged)}）", flush=True)
    print("HUPU_HOT_RESULT " + json.dumps({"new": new, "rows": len(rows), "tried": tried, "total": len(merged)},
                                         ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
