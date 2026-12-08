"""E1 + E3：预处理一致性与平台分层检查（只读，不改模型、不改库）。

E1：同一批文本，分别用「原文」和「训练式预处理（jieba+去停用词+丢单字）」跑模型，
    看阳性率、置信度、结论翻转率。
E3：按平台分层（微博/贴吧/Reddit/V2EX 各 30 条），看阳性率与置信度差异。

输出：.workbuddy/m05/e1e3_results.csv + 终端摘要
"""

import json
import os
import random
import re
import sys

import jieba
import pandas as pd
import requests
import torch
from transformers import BertTokenizer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
import bert_cyberbully_train as m

PER_PLATFORM = 30
PLATFORMS = ["weibo", "tieba", "reddit", "v2ex"]
OUT = ".workbuddy/m05/e1e3_results.csv"

EMOJI_MAP = {
    r"[😡😠👊💢]": "[愤怒表情]",
    r"[🤢🤮]": "[厌恶表情]",
    r"[😭😢]": "[悲伤表情]",
    r"[👍👏]": "[积极表情]",
}
SLANG_MAP = {"mmp": "[不雅词汇]", "傻X": "[不雅词汇]", "屌": "[不雅词汇]",
             "龟儿子": "[不雅词汇]", "脑瘫": "[不雅词汇]", "绝了": "非常", "yyds": "非常好"}


def normalize_text(text):
    for pat, rep in EMOJI_MAP.items():
        text = re.sub(pat, rep, text)
    for k, v in SLANG_MAP.items():
        text = text.replace(k, v)
    text = re.sub(r"[^\u4e00-\u9fa50-9，。！？；：“”‘’（）\[\]a-zA-Z\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def cut_text(text):
    words = jieba.lcut(text)
    return " ".join(w for w in words if w not in STOPWORDS and len(w) > 1 and w.strip())


def fetch(platform, n):
    url, key = config.get_supabase()
    pool, off = [], 0
    while True:
        api = (f"{url}/rest/v1/model_outputs?select=id,platform,text,prediction,confidence"
               f"&platform=eq.{platform}&order=id.asc&limit=1000&offset={off}")
        r = requests.get(api, headers={"apikey": key}, timeout=30)
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        pool.extend(x for x in batch if len(x.get("text") or "") >= 10)
        off += 1000
    random.shuffle(pool)
    return pool[:n]


def main():
    global STOPWORDS
    with open("stopwords.txt", encoding="utf-8") as f:
        STOPWORDS = {line.strip() for line in f}

    random.seed(20261208)
    tok = BertTokenizer.from_pretrained("./best_bert_cyberbully_tokenizer")
    cats, lex = m.load_lexicons("Vocabulary")
    model = m.FusionModel("bert-base-chinese", 3 + len(cats), num_labels=2)
    model.load_state_dict(torch.load("./best_bert_cyberbully_model/pytorch_model.bin", map_location="cpu"))
    model.eval()

    def run(text):
        enc = tok(text, truncation=True, padding="max_length", max_length=128, return_tensors="pt")
        kw = m.compute_keyword_features(text, lex).unsqueeze(0)
        with torch.no_grad():
            p = torch.softmax(model(input_ids=enc["input_ids"],
                                    attention_mask=enc["attention_mask"],
                                    keyword_feats=kw).logits, dim=1)[0]
        return int(p[1] > p[0]), float(max(p)), float(p[1])

    rows = []
    for plat in PLATFORMS:
        batch = fetch(plat, PER_PLATFORM)
        print(f"{plat}: 取到 {len(batch)} 条")
        for x in batch:
            raw = x["text"]
            prep = cut_text(normalize_text(raw))
            r1, c1, p1 = run(raw)
            r2, c2, p2 = run(prep)
            rows.append({
                "id": x["id"], "platform": plat,
                "text": raw.replace("\n", " ")[:200],
                "orig_pred": "网暴" if r1 else "非网暴", "orig_conf": round(c1, 3), "orig_p": round(p1, 3),
                "prep_pred": "网暴" if r2 else "非网暴", "prep_conf": round(c2, 3), "prep_p": round(p2, 3),
                "flip": r1 != r2,
                "db_pred": x.get("prediction", ""),
            })

    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_csv(OUT, index=False, encoding="utf-8-sig")

    print("\n=== E1 总体：原文 vs 训练式预处理 ===")
    print(f"样本 {len(df)} 条")
    print(f"原文阳性率 {(df.orig_pred=='网暴').mean():.1%} | 预处理后阳性率 {(df.prep_pred=='网暴').mean():.1%}")
    print(f"结论翻转 {df.flip.sum()} 条（{df.flip.mean():.1%}）")
    print(f"原文平均置信度 {df.orig_conf.mean():.3f} | 预处理后 {df.prep_conf.mean():.3f}")
    print(f"与库中旧预测一致率（原文输入） {(df.orig_pred==df.db_pred).mean():.1%}")

    print("\n=== E3 平台分层（原文输入）===")
    g = df.groupby("platform").agg(
        n=("id", "count"),
        阳性率=("orig_pred", lambda s: (s == "网暴").mean()),
        平均置信度=("orig_conf", "mean"),
        翻转率=("flip", "mean"),
    ).round(3)
    print(g.to_string())

    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
