"""M0.5 取样：关键词命中 50 条 + BERT 阳性随机 50 条。

用法：
    python scripts/m05_sample.py
输出：
    .workbuddy/m05/samples100.json
"""

import json
import os
import random
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

KEYWORDS = [
    "去死", "死全家", "脑残", "废物", "垃圾", "滚出去", "开盒", "人肉",
    "弄死", "杀了", "畜生", "狗东西", "傻逼", "贱人", "杂种", "滚蛋",
    "举报他", "冲了", "扒出来", "曝光他", "地址", "全家", "恶心",
]

OUT = ".workbuddy/m05/samples100.json"


def fetch_all(limit=3000):
    url, key = config.get_supabase()
    rows = []
    page = 0
    while len(rows) < limit:
        api = (
            f"{url}/rest/v1/model_outputs"
            f"?select=id,platform,text,prediction"
            f"&order=id.asc&limit=1000&offset={page * 1000}"
        )
        r = requests.get(api, headers={"apikey": key}, timeout=30)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        rows.extend(batch)
        page += 1
    return rows


def main():
    random.seed(20261208)
    rows = fetch_all()
    print("拉到记录:", len(rows))

    usable = [r for r in rows if r.get("text") and len(r["text"]) >= 15]
    print("可用（≥15 字）:", len(usable))

    kw_hits = []
    for r in usable:
        hit = [k for k in KEYWORDS if k in r["text"]]
        if hit:
            r2 = dict(r)
            r2["hit_keywords"] = hit
            kw_hits.append(r2)
    print("关键词命中:", len(kw_hits))

    random.shuffle(kw_hits)
    picked_kw = kw_hits[:50]

    picked_ids = {r["id"] for r in picked_kw}
    bert_pool = [r for r in usable if r.get("prediction") == "网暴" and r["id"] not in picked_ids]
    random.shuffle(bert_pool)
    picked_bert = bert_pool[:50]

    samples = []
    for r in picked_kw:
        samples.append({
            "id": r["id"], "platform": r.get("platform", ""),
            "text": r["text"][:800], "source": "keyword",
            "hit_keywords": r.get("hit_keywords", []),
            "bert_pred": r.get("prediction", ""),
        })
    for r in picked_bert:
        samples.append({
            "id": r["id"], "platform": r.get("platform", ""),
            "text": r["text"][:800], "source": "bert_positive",
            "hit_keywords": [],
            "bert_pred": r.get("prediction", ""),
        })

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(samples, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"关键词样本 {len(picked_kw)} + BERT 阳性 {len(picked_bert)} = {len(samples)}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
