"""跨平台内容比对：找出同一段话在不同平台出现的情况。

为什么先做内容级而不是账号级：
    各平台账号体系不互通，昵称可改、ID 不可比；没有可靠锚点时，
    强行"认出同一个人"是编故事。内容级重复是可验证的硬信号。

方法：
    1) 归一化（去空白/标点/表情，转小写）；
    2) 完全相同的直接成对；
    3) 长度相近的做 3-gram Jaccard，≥0.85 视为近似重复。

输出：.workbuddy/m01/xmatch.json
"""

import json
import os
import re
import sys
from collections import defaultdict

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

OUT = ".workbuddy/m01/xmatch.json"


def norm(t):
    t = re.sub(r"https?://\S+", "", t or "")
    t = re.sub(r"[\s\W_]+", "", t.lower())
    return t


def grams(t, n=3):
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def fetch():
    url, key = config.get_supabase()
    rows, off = [], 0
    while True:
        r = requests.get(
            f"{url}/rest/v1/model_outputs?select=id,platform,text&order=id.asc&limit=1000&offset={off}",
            headers={"apikey": key}, timeout=60,
        )
        r.raise_for_status()
        b = r.json()
        if not b:
            break
        rows.extend(b)
        off += 1000
    return [x for x in rows if (x.get("text") or "").strip()]


def main():
    rows = fetch()
    print("记录", len(rows))

    buckets = defaultdict(list)
    for r in rows:
        n = norm(r["text"])
        if len(n) >= 12:
            buckets[n].append(r)

    exact = []
    for n, items in buckets.items():
        plats = {x["platform"] for x in items}
        if len(plats) > 1:
            exact.append({"type": "exact", "text": items[0]["text"][:200],
                          "platforms": sorted(plats), "ids": [x["id"] for x in items]})

    # 近似：按长度分桶，桶内两两比
    near = []
    items = [(norm(r["text"]), r) for r in rows if len(norm(r["text"])) >= 20]
    by_len = defaultdict(list)
    for n, r in items:
        by_len[len(n) // 10].append((n, r))
    for k, group in by_len.items():
        for other in (k - 1, k, k + 1):
            group += by_len.get(other, [])
        seen = set()
        for i in range(len(group)):
            ni, ri = group[i]
            gi = grams(ni)
            for j in range(i + 1, len(group)):
                nj, rj = group[j]
                if ri["platform"] == rj["platform"]:
                    continue
                key = tuple(sorted((ri["id"], rj["id"])))
                if key in seen:
                    continue
                gj = grams(nj)
                if not gi or not gj:
                    continue
                jac = len(gi & gj) / len(gi | gj)
                if jac >= 0.85:
                    seen.add(key)
                    near.append({"type": "near", "sim": round(jac, 3),
                                 "a": {"id": ri["id"], "platform": ri["platform"], "text": ri["text"][:160]},
                                 "b": {"id": rj["id"], "platform": rj["platform"], "text": rj["text"][:160]}})

    near.sort(key=lambda x: -x["sim"])
    print(f"完全重复（跨平台）: {len(exact)} 组")
    print(f"近似重复（跨平台）: {len(near)} 对")
    for x in exact[:3]:
        print("  [exact]", x["platforms"], x["text"][:60])
    for x in near[:3]:
        print(f"  [near {x['sim']}] {x['a']['platform']}↔{x['b']['platform']} | {x['a']['text'][:40]}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"exact": exact, "near": near[:200]},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("输出:", OUT)


if __name__ == "__main__":
    main()
