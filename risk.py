"""M5 风险度：SI（危害）× KD（传播）→ CRI 0–100。

口径（与计划 §7.4 一致，PR 待图谱接入）：
    SI  = max(类别权重) × min(强度,3)/3
    KD  = log1p(回复数)/log1p(最大回复数)
    CRI = 100 × SI × (0.6 + 0.4×KD)
没有标签的内容 CRI=0：不拿"热度"冒充"风险"。

CRI_100 = 100 × (0.4×SI + 0.6×KD) × (1 + PR_norm)，截断 [0,100]
    PR_norm 来自 graph_hupu.json 的 PageRank（归一化到 0–1）；缺失时按 0 处理。

CLI:
    python risk.py --source hupu
    python risk.py --source db
"""

import argparse
import csv
import json
import math
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

WEIGHTS = {"R2": 1.0, "R1": 0.9, "R5": 0.85, "R3": 0.8, "R4": 0.75}
LABELS = ["R1", "R2", "R3", "R4", "R5"]


def si_of(labels, intensity=0):
    if not labels:
        return 0.0
    i = intensity if intensity and intensity > 0 else 1
    return max(WEIGHTS.get(l, 0.7) for l in labels) * min(i, 3) / 3.0


def kd_of(replies, max_replies):
    if not replies or not max_replies or replies <= 0:
        return 0.0
    return min(1.0, math.log1p(replies) / math.log1p(max_replies))


_PR_CACHE = None


def load_pr(path=".workbuddy/m01/graph_hupu.json"):
    global _PR_CACHE
    if _PR_CACHE is None:
        try:
            _PR_CACHE = json.load(open(path, encoding="utf-8")).get("pagerank", {})
        except Exception:
            _PR_CACHE = {}
    return _PR_CACHE


def cri_of(si, kd, pr=0.0):
    pr = max(0.0, min(1.0, float(pr or 0.0)))
    v = 100.0 * (0.4 * si + 0.6 * kd) * (1.0 + pr)
    return round(min(100.0, max(0.0, v)), 1)


def level_of(cri):
    return "高" if cri >= 75 else ("中" if cri >= 45 else "低")


def topic_risk(cris, hi=0.0):
    """话题风险 = 0.5×max(CRI) + 0.3×P90(CRI) + 0.2×HI；无命中条目时前两项为 0。"""
    if not cris:
        return round(0.2 * hi, 1)
    s = sorted(cris)
    p90 = s[max(0, int(len(s) * 0.9) - 1)]
    return round(0.5 * max(cris) + 0.3 * p90 + 0.2 * hi, 1)


def risk_hupu(path=".workbuddy/m01/hupu_labels_all.csv"):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    thread_size = {}
    for r in rows:
        tid = r["native_id"].split("-")[0]
        thread_size[tid] = thread_size.get(tid, 0) + 1
    max_n = max(thread_size.values()) if thread_size else 1
    pr_map = load_pr()

    out = []
    for r in rows:
        labels = [x for x in (r.get("labels") or "").split("/") if x in LABELS]
        si = si_of(labels, int(float(r.get("intensity") or 0)))
        tid = r["native_id"].split("-")[0]
        kd = kd_of(thread_size.get(tid, 0), max_n)
        pr = pr_map.get(r.get("author_uid", ""), 0.0)
        cri = cri_of(si, kd, pr)
        out.append({
            "id": r["native_id"], "board": r["board"], "labels": labels,
            "intensity": int(float(r.get("intensity") or 0)),
            "replies": thread_size.get(tid, 0), "si": round(si, 3), "kd": round(kd, 3),
            "pr": pr, "cri": cri, "level": level_of(cri),
            "text": (r.get("text") or "")[:120],
        })
    return out


def risk_db():
    url, key = config.get_supabase()
    h = {"apikey": key}
    r = requests.get(f"{url}/rest/v1/content_labels?select=content_id,labels,intensity&limit=2000",
                     headers=h, timeout=30)
    labels = r.json()
    out = []
    for x in labels:
        ls = [l for l in (x.get("labels") or []) if l in LABELS]
        si = si_of(ls, x.get("intensity") or 0)
        cri = cri_of(si, 0.0)   # 传播度待 graph_engine 回填
        out.append({
            "id": x["content_id"], "labels": ls, "intensity": x.get("intensity") or 0,
            "si": round(si, 3), "kd": 0.0, "cri": cri, "level": level_of(cri),
        })
    return out


def report(rows, title):
    print(f"\n=== {title} ===")
    print("样本", len(rows), "| 有风险(>0)", sum(1 for x in rows if x["cri"] > 0))
    lv = {}
    for x in rows:
        lv[x["level"]] = lv.get(x["level"], 0) + 1
    print("等级:", {k: lv.get(k, 0) for k in ("高", "中", "低")})
    cris = [x["cri"] for x in rows if x["cri"] > 0]
    if cris:
        print(f"CRI 均值 {sum(cris)/len(cris):.1f} | 最大 {max(cris)} | P90 {sorted(cris)[int(len(cris)*0.9)-1]}")
    top = sorted(rows, key=lambda x: -x["cri"])[:10]
    for x in top:
        if x["cri"] <= 0:
            break
        print(f"  CRI {x['cri']:<5} {'/'.join(x['labels']):<6} 强度{x['intensity']} | {(x.get('text') or '')[:50]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["hupu", "db", "both"], default="both")
    args = ap.parse_args()

    outs = {}
    if args.source in ("hupu", "both"):
        rows = risk_hupu()
        report(rows, "虎扑 133 条候选")
        os.makedirs(".workbuddy/m01", exist_ok=True)
        json.dump(rows, open(".workbuddy/m01/risk_hupu.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        outs["hupu"] = rows

    if args.source in ("db", "both"):
        rows = risk_db()
        report(rows, "存量库 content_labels")
        os.makedirs(".workbuddy/m05", exist_ok=True)
        json.dump(rows, open(".workbuddy/m05/risk_db.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        outs["db"] = rows

    print("\n输出:", ", ".join(f"{k} -> .workbuddy/.../risk_{k}.json" for k in outs))


if __name__ == "__main__":
    main()
