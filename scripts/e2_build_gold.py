"""E2 准备：构造 60 条金标候选（20 疑似施害 / 20 讨论网暴 / 20 无关），

并跑一遍现有 BERT（原文输入），把预测结果填进表里，
人工只需要填「人工角色 / 人工类别 / 强度」三列。

输出：.workbuddy/m05/e2_gold60.csv
"""

import os
import random
import re
import sys

import pandas as pd
import requests
import torch
from transformers import BertTokenizer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
import bert_cyberbully_train as m

OUT = ".workbuddy/m05/e2_gold60.csv"

ATTACK_PAT = re.compile(r"去死|开盒|弄死|杀你|杀了|滚出去|举报她|举报他|举报你|地址|电话|全家|人肉|曝光")
DISCUSS_PAT = re.compile(r"网暴|网络暴力|人肉|开盒")


def fetch_all():
    url, key = config.get_supabase()
    rows, off = [], 0
    while True:
        api = (f"{url}/rest/v1/model_outputs?select=id,platform,text,prediction,confidence"
               f"&order=id.asc&limit=1000&offset={off}")
        r = requests.get(api, headers={"apikey": key}, timeout=30)
        r.raise_for_status()
        b = r.json()
        if not b:
            break
        rows.extend(b)
        off += 1000
    return rows


def main():
    random.seed(20261208)
    rows = [r for r in fetch_all() if len((r.get("text") or "")) >= 10]
    print("可用记录:", len(rows))

    attack = [r for r in rows if ATTACK_PAT.search(r["text"])]
    discuss = [r for r in rows if DISCUSS_PAT.search(r["text"]) and r not in attack]
    other = [r for r in rows if r not in attack and r not in discuss]

    random.shuffle(attack); random.shuffle(discuss); random.shuffle(other)
    picked = (
        [dict(r, group="疑似施害") for r in attack[:20]]
        + [dict(r, group="讨论网暴") for r in discuss[:20]]
        + [dict(r, group="无关") for r in other[:20]]
    )

    tok = BertTokenizer.from_pretrained("./best_bert_cyberbully_tokenizer")
    cats, lex = m.load_lexicons("Vocabulary")
    model = m.FusionModel("bert-base-chinese", 3 + len(cats), num_labels=2)
    model.load_state_dict(torch.load("./best_bert_cyberbully_model/pytorch_model.bin", map_location="cpu"))
    model.eval()

    out = []
    for r in picked:
        t = r["text"]
        enc = tok(t, truncation=True, padding="max_length", max_length=128, return_tensors="pt")
        kw = m.compute_keyword_features(t, lex).unsqueeze(0)
        with torch.no_grad():
            p = torch.softmax(model(input_ids=enc["input_ids"],
                                    attention_mask=enc["attention_mask"],
                                    keyword_feats=kw).logits, dim=1)[0]
        out.append({
            "id": r["id"], "组别": r["group"], "平台": r.get("platform", ""),
            "文本": t.replace("\n", " "),
            "BERT判定": "网暴" if p[1] > p[0] else "非网暴",
            "BERT置信": round(float(max(p)), 3),
            "人工角色": "", "人工类别": "", "强度": "", "备注": "",
        })

    df = pd.DataFrame(out)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_csv(OUT, index=False, encoding="utf-8-sig")
    print("候选:", len(df), "| 各组:", df["组别"].value_counts().to_dict())
    print("BERT 在候选上的阳性率:", (df["BERT判定"] == "网暴").mean().round(3))
    print("输出:", OUT)


if __name__ == "__main__":
    main()
