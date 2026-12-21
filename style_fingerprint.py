"""M6 风格指纹（规划 §8.3 的八组维度）+ 风格一致性检验 + 候选对/候选压缩率。

八组维度（按 §8.3 明细）：
    功能词 80 | 标点排版 20 | 表情 15 | 句长分布 8 | 用字变体 15
    词汇丰富度 10 | 时间节律 10 | 互动习惯 8   =>  合计 166 维
    （注：规划标题写「180 维」，但明细相加为 166；这里按明细实现并如实标 166，不硬凑。）

关键处理（规划 §8.3）：
    同一平台内对每个维度做 z-score，再整向量 L2 归一。
    否则分类器学到的是「平台」而不是「人」。

验收（eval 字段）：
    - 平台分类 AUC ≤ 0.65：平台内 z-score 后训平台分类器（GroupKFold 按作者分组）。
      互动 8 维只有微博有字段，单报 158 维（纯文本风格）与全 166 维；另报未归一 158 维作参照。
    - 同一作者两批帖子余弦 > 随机配对：发帖 ≥4 的作者按时间前后对半切，比较两半向量余弦
      与随机跨作者配对的余弦分布。
    - 候选压缩率 ≤1%：跨平台作者对（发帖 ≥2）里风格余弦 ≥0.35 的比例（只作候选，不下同一人结论）。

输出：.workbuddy/m06/style.json
"""

import collections
import json
import math
import os
import re
from datetime import datetime

import jieba
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import roc_auc_score

RAW = ".workbuddy/m01/hupu_raw.json"
RAW_WB = ".workbuddy/m01/weibo_raw.json"
OUT = ".workbuddy/m06/style.json"
VECTORS_OUT = ".workbuddy/m06/style_vectors.json"
MIN_POSTS = 3
CAND_THRESHOLD = 0.35
DIM_TOTAL = 166
DIM_STYLE_ONLY = 158   # 去掉互动 8 维

# ---------- 1) 功能词 80 ----------
FUNC_WORDS = [
    "的", "了", "吧", "呢", "吗", "啊", "呀", "哦", "嘛", "哈", "嗯", "啦", "着", "过", "地", "得",
    "之", "也", "而", "且", "但", "却", "则", "就", "都", "还", "又", "再", "才", "很", "太", "最",
    "更", "挺", "已", "曾", "将", "会", "能", "可", "要", "想", "敢", "肯", "该", "应", "须", "必",
    "不", "没", "别", "非", "莫", "未", "无", "是", "有", "在", "于", "为", "与", "和", "及", "或",
    "跟", "同", "把", "被", "让", "给", "对", "从", "自", "向", "往", "到", "至", "因", "由", "以",
]
assert len(FUNC_WORDS) == 80, len(FUNC_WORDS)

# ---------- 2) 标点排版 19 + 换行率 1 = 20 ----------
PUNCT_PATS = [
    ("逗号率", re.compile(r"[，,]")),
    ("句号率", re.compile(r"[。.]")),
    ("问号率", re.compile(r"[？?]")),
    ("叹号率", re.compile(r"[！!]")),
    ("顿号率", re.compile(r"[、]")),
    ("分号率", re.compile(r"[；;]")),
    ("冒号率", re.compile(r"[：:]")),
    ("省略号率", re.compile(r"…|\.\.\.")),
    ("破折号率", re.compile(r"——|-")),
    ("引号率", re.compile("[\u201c\u201d\u2018\u2019\"'「」『』]")),
    ("括号率", re.compile(r"[（）()【】\[\]]")),
    ("空格率", re.compile(r"[ \t]")),
    ("句末标点率", re.compile(r"[。！？!?]")),
    ("连续标点率", re.compile(r"[，。！？!?,.、；;：:]{2,}")),
    ("数字率", re.compile(r"\d")),
    ("英文字母率", re.compile(r"[A-Za-z]")),
    ("大写字母率", re.compile(r"[A-Z]")),
    ("提及@率", re.compile(r"@")),
    ("话题#率", re.compile(r"#")),
]

# ---------- 3) 表情 15 ----------
EMOJI_PAT = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
EMOJI_DIMS = [
    ("emoji每帖", EMOJI_PAT, "post"),
    ("方括号表情每帖", re.compile(r"\[[^\]]{1,6}\]"), "post"),
    ("哈哈哈率", re.compile(r"哈{2,}"), "rate"),
    ("233率", re.compile(r"233+"), "rate"),
    ("呵呵率", re.compile(r"呵{2,}"), "rate"),
    ("呜呜哭率", re.compile(r"呜+|555+|哭"), "rate"),
    ("啊啊率", re.compile(r"啊{2,}"), "rate"),
    ("笑脸率", re.compile("[\U0001F602\U0001F923\U0001F604\U0001F600\U0001F60A]"), "rate"),
    ("哭脸率", re.compile("[\U0001F62D\U0001F622\U0001F614]"), "rate"),
    ("怒脸率", re.compile("[\U0001F621\U0001F92C\U0001F620]"), "rate"),
    ("爱心率", re.compile("[\u2764\u2665\U0001F496\U0001F495]"), "rate"),
    ("赞手率", re.compile("[\U0001F44D\U0001F44C\U0001F64F]"), "rate"),
    ("火焰率", re.compile("[\U0001F525]"), "rate"),
    ("狗头率", re.compile("[\U0001F436]|doge", re.I), "rate"),
    ("惊讶率", re.compile("[\U0001F631\U0001F632\U0001F62E]"), "rate"),
]

# ---------- 5) 用字变体 12 + 3 = 15 ----------
USAGE_CHARS = ["得", "地", "在", "再", "做", "作", "那", "哪", "他", "她", "它", "儿"]
USAGE_PATS = [
    ("叠字三连率", re.compile(r"(.)\1\1")),
    ("拼音缩写率", re.compile(r"(?:yyds|xswl|u1s1|nhml|zqsg|dbq|srds|awsl|bdjw)", re.I)),
    ("繁体字率", re.compile(r"[裡這說們來對時會開關還個為與從沒發實問題]")),
]

SENT_SPLIT = re.compile(r"[。！？!?…\n]+")
TOKEN_ONLY = re.compile(r"[\W\d_]+")


def parse_time(ts, platform):
    ts = (ts or "").strip()
    if not ts:
        return None
    try:
        if platform == "weibo":
            return datetime.strptime(ts, "%a %b %d %H:%M:%S %z %Y")
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def doc_features(text, created_at, platform, meta=None):
    """单帖 166 维原始特征（未归一）。返回 (vec list, names list)。"""
    t = (text or "").strip()
    n = max(1, len(t))
    per100 = 100.0 / n
    v, names = [], []

    # 1 功能词 80（每 100 字出现次数）
    for w in FUNC_WORDS:
        v.append(t.count(w) * per100)
        names.append("功能词:" + w)

    # 2 标点排版 20
    for name, pat in PUNCT_PATS:
        v.append(len(pat.findall(t)) * per100)
        names.append("标点:" + name)
    v.append(float(t.count("\n")) * per100)
    names.append("标点:换行率")

    # 3 表情 15
    for name, pat, mode in EMOJI_DIMS:
        c = len(pat.findall(t))
        v.append(c if mode == "post" else c * per100)
        names.append("表情:" + name)

    # 4 句长分布 8
    sents = [s for s in SENT_SPLIT.split(t) if s.strip()]
    lens = [len(s.strip()) for s in sents] or [len(t)]
    arr = np.array(lens, dtype=float)
    v.extend([
        float(arr.mean()), float(arr.std()), float(arr.min()),
        float(np.percentile(arr, 25)), float(np.percentile(arr, 50)), float(np.percentile(arr, 75)),
        float(sum(1 for x in lens if x > 40) / max(1, len(lens))),
        float(sum(1 for x in lens if x < 8) / max(1, len(lens))),
    ])
    names.extend(["句长:均值", "句长:标准差", "句长:最小", "句长:P25", "句长:P50", "句长:P75",
                  "句长:长句占比", "句长:短句占比"])

    # 5 用字变体 15
    for ch in USAGE_CHARS:
        v.append(t.count(ch) * per100)
        names.append("用字:" + ch)
    for name, pat in USAGE_PATS:
        v.append(len(pat.findall(t)) * per100)
        names.append("用字:" + name)

    # 6 词汇丰富度 10
    toks = [w for w in jieba.lcut(t) if w.strip() and not TOKEN_ONLY.fullmatch(w)]
    nt = max(1, len(toks))
    freq = collections.Counter(toks)
    types = max(1, len(freq))
    top5 = sum(c for _, c in freq.most_common(5)) / nt
    v.extend([
        types / nt,
        len(set(t)) / max(1, len(t)),
        sum(1 for c in freq.values() if c == 1) / types,
        top5,
        sum(1 for w in toks if len(w) == 1) / nt,
        sum(len(w) for w in toks) / nt,
        sum(1 for w in toks if len(w) == 2) / nt,
        sum(1 for w in toks if len(w) >= 3) / nt,
        float(len(sents)),
        float(len(t)),
    ])
    names.extend(["词汇:TTR", "词汇:字符TTR", "词汇:hapax比例", "词汇:top5占比", "词汇:单字词率",
                  "词汇:平均词长", "词汇:二字词率", "词汇:长词率", "词汇:句数", "词汇:字数"])

    # 7 时间节律 10
    dt = parse_time(created_at, platform)
    if dt:
        h = dt.hour + dt.minute / 60.0
        v.extend([
            math.sin(2 * math.pi * h / 24), math.cos(2 * math.pi * h / 24),
            1.0 if dt.hour <= 5 else 0.0,
            1.0 if 6 <= dt.hour <= 8 else 0.0,
            1.0 if 9 <= dt.hour <= 11 else 0.0,
            1.0 if 12 <= dt.hour <= 13 else 0.0,
            1.0 if 14 <= dt.hour <= 17 else 0.0,
            1.0 if 18 <= dt.hour <= 21 else 0.0,
            1.0 if (dt.hour >= 22 or dt.hour <= 3) else 0.0,
            1.0 if dt.weekday() >= 5 else 0.0,
        ])
    else:
        v.extend([0.0] * 10)
    names.extend(["作息:sin小时", "作息:cos小时", "作息:深夜", "作息:清晨", "作息:上午", "作息:午间",
                  "作息:下午", "作息:晚间", "作息:深夜尾", "作息:周末"])

    # 8 互动习惯 8（只有微博有 likes/comments/reposts 字段；虎扑补 0）
    likes = comments = reposts = has = 0.0
    if meta:
        try:
            likes = float(meta.get("likes") or 0)
            comments = float(meta.get("comments") or 0)
            reposts = float(meta.get("reposts") or 0)
            has = 1.0
        except Exception:
            pass
    total = likes + comments + reposts
    v.extend([
        math.log1p(likes), math.log1p(comments), math.log1p(reposts),
        comments / likes if likes > 0 else 0.0,
        reposts / likes if likes > 0 else 0.0,
        math.log1p(total), total / n, has,
    ])
    names.extend(["互动:点赞log", "互动:评论log", "互动:转发log", "互动:评论赞比", "互动:转发赞比",
                  "互动:总量log", "互动:每字互动", "互动:字段存在"])

    assert len(v) == DIM_TOTAL, len(v)
    return v, names


def normalize_platform(rows):
    """平台内 z-score（本平台文档算均值/标准差），再做整向量 L2 归一。"""
    X = np.asarray(rows, dtype=float)
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < 1e-8] = 1.0
    Z = (X - mu) / sd
    norm = np.linalg.norm(Z, axis=1, keepdims=True)
    norm[norm < 1e-8] = 1.0
    return Z / norm


def load_docs(path, platform, with_meta=None):
    rows = json.load(open(path, encoding="utf-8"))
    out = []
    for r in rows:
        txt = (r.get("text") or "").strip()
        if len(txt) < 4:
            continue
        uid = r.get("author_uid") or ""
        meta = {k: r.get(k) for k in with_meta} if with_meta else None
        out.append({"text": txt, "created_at": r.get("created_at"), "uid": uid,
                    "name": r.get("author_name") or "", "platform": platform, "meta": meta})
    return out


def unit(vec):
    n = np.linalg.norm(vec)
    return vec / n if n > 1e-8 else vec


def main():
    hupu = load_docs(RAW, "hupu")
    weibo = load_docs(RAW_WB, "weibo", with_meta=["likes", "comments", "reposts"])
    docs = hupu + weibo
    print(f"文档：虎扑 {len(hupu)} + 微博 {len(weibo)} = {len(docs)}；抽取 {DIM_TOTAL} 维…", flush=True)

    raw_rows, dim_names = [], None
    for i, d in enumerate(docs):
        vec, nm = doc_features(d["text"], d["created_at"], d["platform"], d["meta"])
        raw_rows.append(vec)
        dim_names = nm
        if (i + 1) % 500 == 0:
            print(f"  抽特征 {i + 1}/{len(docs)}", flush=True)
    X_raw = np.asarray(raw_rows, dtype=float)

    m_h = np.array([d["platform"] == "hupu" for d in docs])
    m_w = np.array([d["platform"] == "weibo" for d in docs])
    X_norm = np.zeros_like(X_raw)
    X_norm[m_h] = normalize_platform(X_raw[m_h])
    X_norm[m_w] = normalize_platform(X_raw[m_w])

    eval_out = {}

    # --- 1) 平台分类 AUC ---
    y = np.array([1 if d["platform"] == "weibo" else 0 for d in docs])
    groups = np.array([d["platform"] + ":" + (d["uid"] or str(i)) for i, d in enumerate(docs)])

    def cv_auc(X, cols=None, C=1.0):
        """5 折 StratifiedGroupKFold（按作者分组）：折内 StandardScaler + LR，逐折算 AUC 再平均。
        池化各折概率会被折间截距差扭曲（实测会出现 <0.3 的假 AUC），所以逐折算再平均。"""
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        Xc = X[:, :cols] if cols else X
        gkf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
        aucs = []
        for tr, te in gkf.split(Xc, y, groups):
            clf = make_pipeline(StandardScaler(),
                                LogisticRegression(max_iter=5000, C=C))
            clf.fit(Xc[tr], y[tr])
            aucs.append(float(roc_auc_score(y[te], clf.predict_proba(Xc[te])[:, 1])))
        return round(float(np.mean(aucs)), 4), [round(a, 3) for a in aucs]

    auc_style, folds_style = cv_auc(X_norm, DIM_STYLE_ONLY)
    auc_all, folds_all = cv_auc(X_norm, None)
    auc_raw, folds_raw = cv_auc(X_raw, DIM_STYLE_ONLY)
    eval_out["platform_auc"] = {
        "style_158_after_platform_zscore": auc_style,
        "style_158_folds": folds_style,
        "full_166_after_platform_zscore": auc_all,
        "raw_158_un_normalized": auc_raw,
        "target": "<=0.65",
        "pass_158": auc_style <= 0.65,
        "n_docs_hupu": int(m_h.sum()), "n_docs_weibo": int(m_w.sum()),
        "method": "LogisticRegression(C=1, 折内 StandardScaler) + StratifiedGroupKFold(5, shuffle, 按作者分组)，"
                  "逐折 AUC 平均；特征先平台内 z-score 再整向量 L2（规划 §8.3）；raw 列为未做平台内 z-score 的参照",
        "note": "互动 8 维只有微博有字段，158 维为纯文本风格；166 维结果含互动字段泄露，仅作参照",
    }
    print(f"平台分类 AUC: 158维={auc_style} 166维={auc_all} 未归一158维={auc_raw}")

    # --- 2) 同一作者两批帖子 vs 随机配对 ---
    idx_of = collections.defaultdict(list)
    for i, d in enumerate(docs):
        if d["uid"]:
            idx_of[d["uid"]].append(i)

    def two_halves(idx):
        """返回 (a_idx, b_idx)：time=按时间前后对半；interleave=奇偶帖（各自都覆盖全时段）。"""
        seq = sorted(idx, key=lambda i: str(docs[i]["created_at"] or ""))
        h = len(seq) // 2
        return seq[:h], seq[h:], seq[0::2], seq[1::2]

    same_t, same_i, halves_t, halves_i, same_detail = [], [], [], [], []
    for uid, idx in idx_of.items():
        if len(idx) < 4:
            continue
        a_t, b_t, a_i, b_i = two_halves(idx)
        va_t, vb_t = unit(X_norm[a_t].mean(axis=0)), unit(X_norm[b_t].mean(axis=0))
        va_i, vb_i = unit(X_norm[a_i].mean(axis=0)), unit(X_norm[b_i].mean(axis=0))
        same_t.append(float(np.dot(va_t, vb_t)))
        same_i.append(float(np.dot(va_i, vb_i)))
        halves_t.append((uid, va_t, vb_t))
        halves_i.append((uid, va_i, vb_i))
        same_detail.append({"uid": uid, "name": docs[idx[0]]["name"], "platform": docs[idx[0]]["platform"],
                            "posts": len(idx), "cos_time": round(same_t[-1], 3), "cos_interleave": round(same_i[-1], 3)})

    def baseline(halves, seed=42):
        rng = np.random.RandomState(seed)
        out = []
        if len(halves) < 2:
            return out
        for _ in range(3000):
            i, j = rng.randint(0, len(halves)), rng.randint(0, len(halves))
            if i != j:
                out.append(float(np.dot(halves[i][1], halves[j][2])))
        return out

    rand_t, rand_i = baseline(halves_t), baseline(halves_i)

    def summarize(same, rand):
        sm = round(float(np.mean(same)), 4) if same else None
        rm = round(float(np.mean(rand)), 4) if rand else None
        p95 = round(float(np.percentile(rand, 95)), 4) if rand else None
        share = round(float(np.mean([1 if x >= sm else 0 for x in rand])), 4) if (same and rand and sm is not None) else None
        return {
            "n_authors": len(same),
            "same_mean_cos": sm,
            "same_median_cos": round(float(np.median(same)), 4) if same else None,
            "random_mean_cos": rm, "random_p95_cos": p95,
            "random_share_ge_same_mean": share,
            "pass": bool(sm is not None and p95 is not None and sm > p95),
        }

    st = summarize(same_t, rand_t)
    si = summarize(same_i, rand_i)
    eval_out["split_half"] = {
        "time_split": st,
        "interleaved_split": si,
        "primary": "interleaved_split",
        "pass": si["pass"],
        "method": "发帖≥4 的作者；两半帖向量各自取均值后 L2 归一算余弦。"
                  "interleaved=按时间排序后奇偶帖各成一批（主检验，控制作息/时段差异）；"
                  "time_split=前后两批（补充，含作息随时间变化的影响）。"
                  "随机基线=不同作者两半之间的 3000 次随机配对",
        "authors_preview": sorted(same_detail, key=lambda x: -x["cos_interleave"])[:8],
        "authors_preview_time": sorted(same_detail, key=lambda x: -x["cos_time"])[:8],
    }
    print(f"同一作者两半余弦：奇偶分批均值={si['same_mean_cos']}（随机均值={si['random_mean_cos']} P95={si['random_p95_cos']}）"
          f"｜前后分批均值={st['same_mean_cos']}（P95={st['random_p95_cos']}）｜作者数={st['n_authors']}")

    # --- 3) 跨平台候选压缩率 + 作者向量 ---
    plat_of, name_of = {}, {}
    by_uid = collections.defaultdict(list)
    for i, d in enumerate(docs):
        if d["uid"]:
            plat_of.setdefault(d["uid"], d["platform"])
            name_of.setdefault(d["uid"], d["name"])
            by_uid[d["uid"]].append(i)
    avec = {u: unit(X_norm[idx].mean(axis=0)) for u, idx in by_uid.items()}

    # 导出作者级 166 维向量，供 account_match.py（M7 跨平台候选）直接复用，不再各自造风格特征
    vec_out = {"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "dim": DIM_TOTAL,
               "normalization": "平台内 z-score → 整向量 L2；作者向量 = 帖向量均值后 L2",
               "authors": {"hupu": {}, "weibo": {}}}
    for u, idx in by_uid.items():
        if len(idx) < 2:
            continue
        key = plat_of.get(u, "")
        if key not in vec_out["authors"]:
            continue
        vec_out["authors"][key][u] = {
            "name": name_of.get(u, ""), "posts": len(idx),
            "vector": [round(float(x), 4) for x in avec[u]],
        }
    json.dump(vec_out, open(VECTORS_OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"作者向量: {VECTORS_OUT}（虎扑 {len(vec_out['authors']['hupu'])} / 微博 {len(vec_out['authors']['weibo'])}）")

    h_ids = [u for u, idx in by_uid.items() if plat_of.get(u) == "hupu" and len(idx) >= 2]
    w_ids = [u for u, idx in by_uid.items() if plat_of.get(u) == "weibo" and len(idx) >= 2]
    total_pairs = len(h_ids) * len(w_ids)
    cands = []
    if total_pairs:
        H = np.stack([avec[u] for u in h_ids])
        W = np.stack([avec[u] for u in w_ids])
        S = H @ W.T
        ii, jj = np.where(S >= CAND_THRESHOLD)
        for a, b in zip(ii, jj):
            cands.append({"hupu_uid": h_ids[int(a)], "hupu_name": name_of.get(h_ids[int(a)], ""),
                          "weibo_uid": w_ids[int(b)], "weibo_name": name_of.get(w_ids[int(b)], ""),
                          "sim": round(float(S[a, b]), 3)})
        cands.sort(key=lambda x: -x["sim"])
    comp = {
        "hupu_authors_ge2": len(h_ids), "weibo_authors_ge2": len(w_ids),
        "total_cross_pairs": total_pairs, "threshold": CAND_THRESHOLD,
        "candidate_pairs": len(cands),
        "ratio_pct": round(len(cands) / total_pairs * 100, 3) if total_pairs else None,
        "pass_le_1pct": bool(total_pairs and len(cands) / total_pairs <= 0.01),
        "top_preview": cands[:8],
        "note": "只算风格余弦、未加昵称信号；候选不等于同一人，需人工核验",
    }
    eval_out["candidate_compression"] = comp
    print(f"跨平台候选：{len(cands)}/{total_pairs} 对（{comp['ratio_pct']}%）阈值 {CAND_THRESHOLD}")

    # --- 4) 摘要 authors / 同平台相似 pairs（兼容 /api/style 旧字段） ---
    authors = []
    for u, idx in sorted(by_uid.items(), key=lambda kv: -len(kv[1])):
        if len(idx) < MIN_POSTS:
            continue
        texts = [docs[i]["text"] for i in idx]
        joined = "\n".join(texts)
        lens = [len(x) for x in texts]
        authors.append({
            "uid": u, "name": name_of.get(u, u), "platform": plat_of.get(u, ""),
            "posts": len(idx),
            "avg_len": round(sum(lens) / len(lens), 1),
            "punct_rate": round(len(PUNCT_PATS[0][1].findall(joined)) / max(1, len(joined)) * 100, 2),
            "question_rate": round(joined.count("？") / len(texts), 2),
            "emoji_rate": round(len(EMOJI_PAT.findall(joined)) / len(texts), 2),
            "web_rate": round(len(re.findall(r"(?:yyds|xswl|u1s1|nhml|zqsg|dbq|srds|awsl|bdjw)", joined, re.I)) / len(texts), 2),
        })

    pairs = []
    hu_ids = [u for u, idx in by_uid.items() if plat_of.get(u) == "hupu" and len(idx) >= MIN_POSTS]
    if len(hu_ids) >= 2:
        V = np.stack([avec[u] for u in hu_ids])
        S = V @ V.T
        for i in range(len(hu_ids)):
            for j in range(i + 1, len(hu_ids)):
                if S[i, j] >= 0.45:
                    pairs.append({"a": hu_ids[i], "b": hu_ids[j], "a_name": name_of.get(hu_ids[i], ""),
                                  "b_name": name_of.get(hu_ids[j], ""), "sim": round(float(S[i, j]), 3)})
        pairs.sort(key=lambda x: -x["sim"])

    out = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "meta": {
            "dim": DIM_TOTAL,
            "dim_note": "按规划 §8.3 的八组明细实现，合计 166 维（规划标题写 180，明细相加为 166）",
            "groups": {"功能词": 80, "标点排版": 20, "表情": 15, "句长": 8, "用字变体": 15,
                       "词汇丰富度": 10, "时间节律": 10, "互动习惯": 8},
            "normalization": "平台内 z-score → 整向量 L2",
        },
        "eval": eval_out,
        "authors": authors,
        "pairs": pairs[:30],
        "note": "风格相似不等于同一人，仅作候选；本次按规划 §8.3 重做指纹并做平台 AUC / 两半余弦 / 候选压缩率三项检验",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"输出 {OUT} | authors={len(authors)} pairs={len(pairs)}")


if __name__ == "__main__":
    main()
