"""M7 账号级跨平台候选（只给候选，不下结论）。

两平台账号体系不互通，没有可靠锚点。信号（可解释）：
    写作风格 = 166 维风格指纹（规划 §8.3：功能词/标点/表情/句长/用字/词汇/作息/互动；
               平台内 z-score → 整向量 L2）的作者向量余弦
               （由 style_fingerprint.py 生成 .workbuddy/m06/style_vectors.json，这里直接复用）
    昵称相似 = 字符 2-gram Jaccard
输出按分数排序的候选对，附理由；人工核验前不得当作同一人。

口径提醒：风格指纹在平台间仍有残余平台信号（M6 平台分类 AUC≈0.87），
跨平台高分只作候选线索，不是同一人结论。

输出：.workbuddy/m07/account_candidates.json
"""

import collections
import json
import os

VECTORS = ".workbuddy/m06/style_vectors.json"
OUT = ".workbuddy/m07/account_candidates.json"
HUPU_MIN_POSTS = 3
WEIBO_MIN_POSTS = 2
MIN_STYLE = 0.35     # 与 style_fingerprint.py 的候选压缩率口径一致
MIN_NAME = 0.5


def name_sim(a, b):
    ga = {a[i:i + 2] for i in range(len(a) - 1)}
    gb = {b[i:i + 2] for i in range(len(b) - 1)}
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def load_vectors():
    if not os.path.exists(VECTORS):
        print("未找到 style_vectors.json，自动运行 style_fingerprint.py 生成…")
        import style_fingerprint as sf
        sf.main()
    return json.load(open(VECTORS, encoding="utf-8"))


def main():
    import numpy as np

    vec_data = load_vectors()
    authors = vec_data.get("authors", {})
    hu = {u: v for u, v in authors.get("hupu", {}).items() if v.get("posts", 0) >= HUPU_MIN_POSTS}
    wu = {u: v for u, v in authors.get("weibo", {}).items() if v.get("posts", 0) >= WEIBO_MIN_POSTS}
    print(f"虎扑作者 {len(hu)}（≥{HUPU_MIN_POSTS} 帖）| 微博作者 {len(wu)}（≥{WEIBO_MIN_POSTS} 帖）| "
          f"指纹 {vec_data.get('dim')} 维")

    h_ids, w_ids = list(hu), list(wu)
    pairs = []
    if h_ids and w_ids:
        H = np.array([hu[u]["vector"] for u in h_ids], dtype=float)
        W = np.array([wu[u]["vector"] for u in w_ids], dtype=float)
        S = H @ W.T
        for i, a in enumerate(h_ids):
            for j, b in enumerate(w_ids):
                s = float(S[i, j])
                n = name_sim(hu[a].get("name") or a, wu[b].get("name") or b)
                if s < MIN_STYLE and n < MIN_NAME:
                    continue
                score = round(0.75 * s + 0.25 * n, 3)
                reasons = []
                if s >= MIN_STYLE:
                    reasons.append(f"风格指纹相近 {s:.2f}")
                if n >= 0.4:
                    reasons.append(f"昵称相近 {n:.2f}")
                pairs.append({
                    "hupu": {"uid": a, "name": hu[a].get("name") or a, "posts": hu[a]["posts"]},
                    "weibo": {"uid": b, "name": wu[b].get("name") or b, "posts": wu[b]["posts"]},
                    "style_sim": round(s, 3), "name_sim": round(n, 3),
                    "score": score, "reasons": reasons,
                })
    pairs.sort(key=lambda x: -x["score"])

    out = {
        "pairs": pairs[:30],
        "thresholds": {"min_style": MIN_STYLE, "min_name": MIN_NAME},
        "method": f"style_sim = {vec_data.get('dim')} 维风格指纹（规划 §8.3，平台内 z-score→L2）作者向量余弦；"
                  "name_sim = 昵称 2-gram Jaccard；score = 0.75×style_sim + 0.25×name_sim",
        "note": "仅为候选：两平台账号不可直接对齐；风格指纹在平台间仍有残余平台信号（M6 平台 AUC≈0.87），"
                "高分不等于同一人，须人工核验",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"候选对 {len(pairs)}，输出前 {min(30, len(pairs))} 条")
    for p in pairs[:8]:
        print(f"  {p['score']:.2f} {p['hupu']['name']} ↔ {p['weibo']['name']} "
              f"（指纹 {p['style_sim']} 昵称 {p['name_sim']}）")


if __name__ == "__main__":
    main()
