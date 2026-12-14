"""M8 指标冻结：把当前基线与召回层的指标固定为一版，后续改动必须另立版本。

数据：60 条人工金标（2 条施害）、BERT 判定、QG 召回结果。
输出：.workbuddy/m08/metrics_v1.json
"""

import csv
import hashlib
import json
import os
from datetime import date

GOLD = ".workbuddy/m05/e2_gold60_v2.csv"
RECALL = ".workbuddy/m05/e2_gold60_v2_recall.csv"
OUT = ".workbuddy/m08/metrics_v1.json"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return round(p, 3), round(r, 3), round(f, 3)


def main():
    gold = list(csv.DictReader(open(GOLD, encoding="utf-8-sig")))
    rec = {r["id"]: r for r in csv.DictReader(open(RECALL, encoding="utf-8-sig"))}

    y = [1 if (r.get("人工角色") or "").strip() == "A" else 0 for r in gold]
    bert = [1 if (r.get("BERT判定") or "").strip() == "网暴" else 0 for r in gold]

    def qg_candidate(r):
        cats = (r.get("QG_categories") or "")
        safety = (r.get("QG_safety") or "")
        political_only = ("Politically Sensitive Topics" in cats) and ("/" not in cats)
        return 1 if safety in ("Unsafe", "Controversial") and not political_only else 0
    qg = [qg_candidate(rec.get(r["id"], {})) for r in gold]

    def matrix(pred):
        tp = sum(1 for a, b in zip(y, pred) if a == 1 and b == 1)
        fn = sum(1 for a, b in zip(y, pred) if a == 1 and b == 0)
        fp = sum(1 for a, b in zip(y, pred) if a == 0 and b == 1)
        tn = sum(1 for a, b in zip(y, pred) if a == 0 and b == 0)
        p, r, f = prf(tp, fp, fn)
        return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
                "precision": p, "recall": r, "f1": f,
                "fpr": round(fp / (fp + tn), 3) if fp + tn else 0.0,
                "positive": sum(pred)}

    frozen = {
        "version": "v1",
        "date": date.today().isoformat(),
        "data": {"gold_n": len(gold), "positives": sum(y),
                 "sha256_16": sha(GOLD), "recall_sha256_16": sha(RECALL)},
        "bert": matrix(bert),
        "qwen3guard_recall": matrix(qg),
        "notes": [
            "正例仅 2 条，precision/recall 的置信区间很宽，不作为模型优劣的唯一依据。",
            "BERT 训练标签空间为群体歧视，与本项目 R1–R5 不对齐；误报率才是可复用的结论。",
            "QG 口径：Unsafe/Controversial 且非纯政治敏感；政治内容单独标记，不丢弃。",
            "冻结后调阈值/换模型须新建 v2，并保留本文件用于对比。",
        ],
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(frozen, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"金标 {len(gold)} 条，正例 {sum(y)}")
    for name, k in (("BERT", "bert"), ("Qwen3Guard", "qwen3guard_recall")):
        m = frozen[k]
        print(f"{name:<12} 阳性{m['positive']:>3} TP{m['tp']} FP{m['fp']} FN{m['fn']} "
              f"P={m['precision']} R={m['recall']} F1={m['f1']} FPR={m['fpr']}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
