"""M7 账号级跨平台候选（只给候选，不下结论）。

两平台账号体系不互通，没有可靠锚点。这里只用可解释的信号：
    写作风格（字符 3-gram 的 TF-IDF 余弦） + 昵称相似（字符 2-gram Jaccard）
输出按分数排序的候选对，附理由；人工核验前不得当作同一人。

输出：.workbuddy/m07/account_candidates.json
"""

import collections
import json
import os

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def docs(path, min_posts):
    rows = json.load(open(path, encoding="utf-8"))
    d = collections.defaultdict(list)
    names = {}
    for r in rows:
        uid = r.get("author_uid")
        if not uid or not r.get("text"):
            continue
        d[uid].append(r["text"])
        names[uid] = r.get("author_name") or uid
    return {u: t for u, t in d.items() if len(t) >= min_posts}, names


def name_sim(a, b):
    ga = {a[i:i + 2] for i in range(len(a) - 1)}
    gb = {b[i:i + 2] for i in range(len(b) - 1)}
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def main():
    hd, hn = docs(".workbuddy/m01/hupu_raw.json", 3)
    wd, wn = docs(".workbuddy/m01/weibo_raw.json", 2)
    print(f"虎扑作者 {len(hd)} | 微博作者 {len(wd)}")

    hu, wu = list(hd), list(wd)
    corpus = ["\n".join(hd[u]) for u in hu] + ["\n".join(wd[u]) for u in wu]
    vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 3), min_df=2, max_features=8000)
    X = vec.fit_transform(corpus)
    sim = cosine_similarity(X[:len(hu)], X[len(hu):])

    pairs = []
    for i, a in enumerate(hu):
        for j, b in enumerate(wu):
            s = float(sim[i, j])
            n = name_sim(hn[a], wn[b])
            if s < 0.22 and n < 0.5:
                continue
            score = round(0.75 * s + 0.25 * n, 3)
            reasons = []
            if s >= 0.25:
                reasons.append(f"文风相近 {s:.2f}")
            if n >= 0.4:
                reasons.append(f"昵称相近 {n:.2f}")
            pairs.append({
                "hupu": {"uid": a, "name": hn[a], "posts": len(hd[a])},
                "weibo": {"uid": b, "name": wn[b], "posts": len(wd[b])},
                "style_sim": round(s, 3), "name_sim": round(n, 3),
                "score": score, "reasons": reasons,
            })
    pairs.sort(key=lambda x: -x["score"])

    out = {
        "pairs": pairs[:30],
        "thresholds": {"min_style": 0.22, "min_name": 0.5},
        "note": "仅为候选：两平台账号不可直接对齐，须人工核验；分数不等于同一人概率",
    }
    os.makedirs(".workbuddy/m07", exist_ok=True)
    json.dump(out, open(".workbuddy/m07/account_candidates.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print(f"候选对 {len(pairs)}，输出前 {min(30, len(pairs))} 条")
    for p in pairs[:8]:
        print(f"  {p['score']:.2f} {p['hupu']['name']} ↔ {p['weibo']['name']} "
              f"（文风 {p['style_sim']} 昵称 {p['name_sim']}）")


if __name__ == "__main__":
    main()
