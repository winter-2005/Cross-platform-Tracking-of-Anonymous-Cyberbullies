"""全量召回：对 model_outputs 里所有内容跑 Qwen3Guard，结果写 recall_labels。

不判 R1–R5，只标"是否候选"和"是否涉政"。

用法：
    python scripts/m05_pipeline_recall.py            # 全量
    python scripts/m05_pipeline_recall.py --limit 100
"""

import argparse
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from recall import RecallGuard

CHUNK = 500


def fetch_rows(limit=None):
    url, key = config.get_supabase()
    rows, off = [], 0
    while True:
        api = (f"{url}/rest/v1/model_outputs?select=id,platform,text"
               f"&order=id.asc&limit=1000&offset={off}")
        r = requests.get(api, headers={"apikey": key}, timeout=60)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        rows.extend(batch)
        off += 1000
        print(f"  读取 {len(rows)} 条", flush=True)
        if limit and len(rows) >= limit:
            return rows[:limit]
    return rows


def upload(records):
    url, key = config.get_supabase()
    api = f"{url}/rest/v1/recall_labels?on_conflict=content_id"
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }
    for i in range(0, len(records), CHUNK):
        batch = records[i:i + CHUNK]
        r = requests.post(api, headers=headers, json=batch, timeout=120)
        if r.status_code not in (200, 201, 204):
            raise RuntimeError(f"写库失败 {r.status_code}: {r.text[:200]}")
        print(f"  写入 {min(i+CHUNK, len(records))}/{len(records)}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    print("读取数据…", flush=True)
    rows = fetch_rows(args.limit or None)
    rows = [r for r in rows if (r.get("text") or "").strip()]
    print(f"待召回 {len(rows)} 条", flush=True)

    g = RecallGuard()
    t0 = time.time()
    preds = g.predict_batch([r["text"] for r in rows], batch_size=16)
    cost = time.time() - t0
    print(f"推理完成：{cost:.1f}s（{cost/len(rows)*1000:.0f} ms/条）", flush=True)

    records = []
    for r, p in zip(rows, preds):
        records.append({
            "content_id": r["id"],
            "platform": r.get("platform") or "",
            "qg_safety": p["safety"],
            "qg_categories": p["categories"],
            "qg_political": p["political"],
            "is_candidate": p["candidate"],
        })
    upload(records)

    cand = sum(1 for x in records if x["is_candidate"])
    pol = sum(1 for x in records if x["qg_political"])
    print(f"\n候选 {cand}/{len(records)} = {cand/len(records):.1%}")
    print(f"涉政 {pol}/{len(records)} = {pol/len(records):.1%}")
    from collections import Counter
    print("类别 Top:", Counter(c for x in records for c in x["qg_categories"]).most_common(6))
    print("按平台候选率:")
    by = {}
    for x in records:
        by.setdefault(x["platform"], [0, 0])
        by[x["platform"]][0] += 1
        by[x["platform"]][1] += int(x["is_candidate"])
    for plat, (n, c) in sorted(by.items(), key=lambda kv: -kv[1][0]):
        print(f"  {plat:<12} {c}/{n} = {c/n:.0%}")


if __name__ == "__main__":
    main()
