"""M6 风格指纹：同一账号的写作习惯向量 + 相似账号对。

特征：字符 3-gram TF-IDF（主）、句长、标点率、疑问率、表情/网络用语率、高频词。
输出：.workbuddy/m06/style.json
"""

import collections
import json
import math
import os
import re

import jieba
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

RAW = ".workbuddy/m01/hupu_raw.json"
OUT = ".workbuddy/m06/style.json"
MIN_POSTS = 3

EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
PUNCT = re.compile(r"[，。！？、；：…—,.!?;:~]")
WEBNET = re.compile(r"(yyds|绝了|xswl|u1s1|栓Q|破防|离谱|典|乐|绷|麻了|无语|真的会谢)", re.I)


def feats(texts):
    joined = "\n".join(texts)
    n = max(1, len(joined))
    lens = [len(t) for t in texts]
    top_terms = [w for w, _ in collections.Counter(
        w for t in texts for w in jieba.lcut(t)
        if len(w) >= 2 and not re.fullmatch(r"[\d\W]+", w)
    ).most_common(10)]
    return {
        "avg_len": round(sum(lens) / len(lens), 1),
        "punct_rate": round(len(PUNCT.findall(joined)) / n * 100, 2),
        "question_rate": round(joined.count("？") / max(1, len(texts)), 2),
        "emoji_rate": round(len(EMOJI.findall(joined)) / max(1, len(texts)), 2),
        "web_rate": round(len(WEBNET.findall(joined)) / max(1, len(texts)), 2),
        "top_terms": top_terms,
    }


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    docs = collections.defaultdict(list)
    names = {}
    for r in rows:
        uid = r.get("author_uid")
        if not uid or not r.get("text"):
            continue
        docs[uid].append(r["text"])
        names[uid] = r.get("author_name") or ("用户" + uid[-4:])

    uids = [u for u, ts in docs.items() if len(ts) >= MIN_POSTS]
    print(f"作者 {len(docs)}，发帖≥{MIN_POSTS} 的 {len(uids)} 个")

    corpus = ["\n".join(docs[u]) for u in uids]
    vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 3), min_df=2, max_features=8000)
    X = vec.fit_transform(corpus)
    sim = cosine_similarity(X)

    terms = {u: set(feats(docs[u])["top_terms"]) for u in uids}

    authors = []
    for i, u in enumerate(uids):
        f = feats(docs[u])
        authors.append({"uid": u, "name": names[u], "posts": len(docs[u]), **f})
    authors.sort(key=lambda x: -x["posts"])

    pairs, seen = [], set()
    for i in range(len(uids)):
        for j in range(i + 1, len(uids)):
            s = float(sim[i, j])
            if s < 0.28:
                continue
            a, b = sorted((uids[i], uids[j]))
            if (a, b) in seen:
                continue
            seen.add((a, b))
            shared = sorted(terms[a] & terms[b], key=lambda w: (-len(w), w))[:5]
            pairs.append({"a": a, "b": b, "a_name": names[a], "b_name": names[b],
                          "sim": round(s, 3), "shared": shared})
    pairs.sort(key=lambda x: -x["sim"])

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"authors": authors, "pairs": pairs[:30],
               "note": "相似不等于同一人；仅作候选，需人工核验"},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"相似对（≥0.28）{len(pairs)} 组，输出 {OUT}")
    for p in pairs[:5]:
        print(f"  {p['sim']:.2f} {p['a_name']} ↔ {p['b_name']}")
    if authors:
        a = authors[0]
        print(f"样例画像：{a['name']} 发帖{a['posts']} 均长{a['avg_len']} "
              f"问句{a['question_rate']} 网络语{a['web_rate']} 高频{a['top_terms'][:4]}")


if __name__ == "__main__":
    main()
