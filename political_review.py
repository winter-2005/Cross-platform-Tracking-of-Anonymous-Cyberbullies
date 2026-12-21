"""涉政频道抽样复核：对 recall 层标为 Politically Sensitive 的内容做两阶段判定。

目的：验证「涉政内容不直接当违规，也不直接丢弃」——
同一批涉政内容仍要过 LLM，若判出 R2/R3/R5 则进入「涉政-违法」，
其余留在「涉政-观察」。这里抽 32 条虎扑（按板块分层）+ 全部微博涉政。

输出：.workbuddy/m08/political_review.json（逐条增量保存，可断点续跑）
"""

import argparse
import json
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask

OUT = ".workbuddy/m08/political_review.json"
VIOLATION_LABELS = {"R2", "R3", "R5"}


def pick_samples():
    hupu = json.load(open(".workbuddy/m01/hupu_recall.json", encoding="utf-8"))
    weibo = json.load(open(".workbuddy/m01/weibo_raw.json", encoding="utf-8"))
    by_board = {}
    for r in hupu:
        if r.get("qg_political"):
            by_board.setdefault(r["board"], []).append(r)
    rnd = random.Random(42)
    items = []
    for board in sorted(by_board):
        rs = sorted(by_board[board], key=lambda x: x["native_id"])
        for r in rnd.sample(rs, min(4, len(rs))):
            items.append(("hupu", r, board))
    for r in weibo:
        if r.get("qg_political"):
            items.append(("weibo", r, r.get("query") or ""))
    return items


def label(text):
    for _ in range(3):
        role_obj, _, err = ask(ROLE_SYSTEM, text[:1500])
        if role_obj is not None:
            role = role_obj.get("role", "")
            res = {"labels": [], "intensity": 0, "evidence": ""}
            if role == "A":
                for _ in range(3):
                    got, _, err2 = ask(LABEL_SYSTEM, text[:1500])
                    if got:
                        res = got
                        break
                    if "1305" in str(err2) or "1302" in str(err2):
                        time.sleep(8)
                    else:
                        break
            return role, res
        if "1305" in str(err) or "1302" in str(err) or "超时" in str(err):
            time.sleep(8)
        else:
            time.sleep(2)
    return "", {"labels": [], "intensity": 0, "evidence": ""}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="本次最多新复核多少条（0=不限）")
    args = ap.parse_args()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    done = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    items = pick_samples()
    print(f"涉政抽样：{len(items)} 条（已完成 {len(done)}）", flush=True)
    used = 0
    for platform, r, channel in items:
        nid = r["native_id"]
        if nid in done and (done[nid].get("role") or done[nid].get("manual")):
            continue
        if args.limit and used >= args.limit:
            break
        used += 1
        role, res = label(r["text"])
        labels = res.get("labels") or []
        done[nid] = {
            "platform": platform, "native_id": nid, "board": channel,
            "text": r["text"][:160], "role": role, "labels": labels,
            "intensity": res.get("intensity") or 0,
            "evidence": (res.get("evidence") or "")[:160],
            "violation": bool(set(labels) & VIOLATION_LABELS),
            "reviewed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "manual": False,
        }
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(done, f, ensure_ascii=False, indent=1)
        print(f"  {platform} {role or '失败'} {labels} | {r['text'][:34]}", flush=True)
    viol = [v for v in done.values() if v.get("violation")]
    print(f"完成 {len(done)} 条，涉政-违法 {len(viol)} 条", flush=True)


if __name__ == "__main__":
    main()
