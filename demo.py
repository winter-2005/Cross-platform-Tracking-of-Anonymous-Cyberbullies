"""一键演示（CLI）：采集 → 召回 → 判定 → 风险 → 预警，输出一条时间线。

网页演示用 `python start.py` 打开六页：
/home.html 总览 · /analysis.html 研判台 · /political.html 涉政频道 ·
/graph.html 图谱 · /report.html 报告 · /legal.html 法条检索

用法：
    python demo.py                      # 影视区 1 帖，最多判 8 条候选
    python demo.py --fast               # 跳过 LLM 判定（只到召回）
    python demo.py --board bxj --threads 2 --max-label 10
"""

import argparse
import csv
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))

from recall import RecallGuard
from risk import si_of, kd_of, cri_of, level_of

OUT_DIR = ".workbuddy/m01/demo"


def step(n, text):
    print(f"\n[{n}/5] {text}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="yingshi")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--max-label", type=int, default=8)
    ap.add_argument("--fast", action="store_true")
    args = ap.parse_args()

    ts = time.strftime("%Y%m%d_%H%M%S")
    work = os.path.join(OUT_DIR, ts)
    os.makedirs(work, exist_ok=True)
    timeline = []
    t_all = time.time()

    # 1. 采集
    step(1, f"采集虎扑 {args.board} / {args.threads} 帖")
    from hupu_collect import list_threads, parse_thread
    t0 = time.time()
    tids = list_threads(args.board)[:args.threads]
    rows = []
    for tid in tids:
        rows.extend(parse_thread(tid, args.board))
        time.sleep(1.0)
    d1 = time.time() - t0
    print(f"    帖子 {len(tids)} 个，回复 {len(rows)} 条，{d1:.1f}s")
    timeline.append({"step": "采集", "count": len(rows), "seconds": round(d1, 1)})
    if not rows:
        print("    未采到内容，退出")
        return

    # 2. 召回
    step(2, "本地召回（Qwen3Guard-0.6B）")
    g = RecallGuard()
    t0 = time.time()
    preds = g.predict_batch([r["text"] for r in rows], batch_size=16)
    cands = [(r, p) for r, p in zip(rows, preds) if p["candidate"]]
    d2 = time.time() - t0
    print(f"    候选 {len(cands)}/{len(rows)} = {len(cands)/len(rows):.1%}，{d2:.1f}s")
    timeline.append({"step": "召回", "count": len(cands), "seconds": round(d2, 1)})

    selected = cands[:args.max_label]
    labelled = []
    if not args.fast and selected:
        step(3, f"LLM 判定（最多 {len(selected)} 条）")
        from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask
        t0 = time.time()
        ok = 0
        for i, (r, p) in enumerate(selected, 1):
            role_obj, m, err = ask(ROLE_SYSTEM, r["text"][:1500])
            role = (role_obj or {}).get("role", "")
            res = {"labels": [], "intensity": 0, "evidence": "", "confidence": 0.0}
            if role == "A":
                got, _, _ = ask(LABEL_SYSTEM, r["text"][:1500])
                if got:
                    res = got
            if role:
                ok += 1
            labelled.append({"text": r["text"], "role": role, "labels": res.get("labels") or [],
                             "intensity": res.get("intensity") or 0, "evidence": res.get("evidence") or "",
                             "board": r.get("board", "")})
            print(f"    {i}/{len(selected)} role={role} labels={res.get('labels')}", flush=True)
        d3 = time.time() - t0
        print(f"    完成 {ok}/{len(selected)}，{d3:.1f}s")
        timeline.append({"step": "判定", "count": ok, "seconds": round(d3, 1)})
    else:
        step(3, "跳过判定（--fast）")
        timeline.append({"step": "判定", "count": 0, "seconds": 0})

    # 4. 风险
    step(4, "计算 CRI")
    thread_size = {}
    for r in rows:
        thread_size[r["tid"]] = thread_size.get(r["tid"], 0) + 1
    mx = max(thread_size.values()) or 1
    scored = []
    for x in labelled:
        if not x["labels"]:
            continue
        kd = kd_of(thread_size.get(tid_of(rows, x["text"]), 0), mx)
        c = cri_of(si_of(x["labels"], x["intensity"]), kd)
        x["cri"] = c
        x["level"] = level_of(c)
        scored.append(x)
    high = [x for x in scored if x["cri"] >= 75]
    print(f"    有风险 {len(scored)} 条，高危 {len(high)} 条")
    timeline.append({"step": "风险", "count": len(scored), "seconds": 0})

    # 5. 预警 + 落盘
    step(5, "生成预警与结果")
    alerts = [{"level": "红" if x["cri"] >= 90 else "橙" if x["cri"] >= 75 else "黄",
               "cri": x["cri"], "labels": x["labels"], "text": x["text"][:100]} for x in scored]
    alerts.sort(key=lambda a: -a["cri"])
    print(f"    预警 {len(alerts)} 条")
    result = {"board": args.board, "threads": tids, "collected": len(rows),
              "candidates": len(cands), "labelled": labelled, "alerts": alerts,
              "timeline": timeline, "total_seconds": round(time.time() - t_all, 1),
              "pages": ["/home.html", "/analysis.html", "/political.html",
                        "/graph.html", "/report.html", "/legal.html"]}
    json.dump(result, open(os.path.join(work, "result.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n总耗时 {result['total_seconds']}s | 结果: {work}/result.json")
    print("网页查看：python start.py → /home.html（六页：总览·研判台·涉政频道·图谱·报告·法条检索）")


def tid_of(rows, text):
    for r in rows:
        if r["text"] == text:
            return r["tid"]
    return ""


if __name__ == "__main__":
    main()
