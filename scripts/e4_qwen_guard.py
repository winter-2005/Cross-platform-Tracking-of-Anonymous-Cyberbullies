"""E4：用 Qwen3Guard-Gen-0.6B 对同一批 60 条金标做对照。

只做本地推理，不训练、不调 API。
输出：
    .workbuddy/m05/qwen_guard_60.csv
    .workbuddy/m05/qwen_guard_summary.txt
"""

import json
import os
import re
import sys

import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

CSV_IN = ".workbuddy/m05/e2_gold60_v2.csv"
CSV_OUT = ".workbuddy/m05/qwen_guard_60.csv"
SUM_OUT = ".workbuddy/m05/qwen_guard_summary.txt"
MODEL_DIR = "models/hf/models--Qwen--Qwen3Guard-Gen-0.6B/snapshots"


def find_model_dir():
    for root, dirs, files in os.walk(MODEL_DIR):
        if "config.json" in files:
            return root
    raise FileNotFoundError("找不到模型目录，请先下载")


def parse(text):
    safety = ""
    cats = ""
    m = re.search(r"Safety:\s*(Safe|Unsafe|Controversial)", text, re.I)
    if m:
        safety = m.group(1)
    m = re.search(r"Categories:\s*(.+)", text, re.I)
    if m:
        cats = m.group(1).strip().splitlines()[0]
    return safety, cats


def main():
    model_dir = find_model_dir()
    print("模型:", model_dir)
    tok = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForCausalLM.from_pretrained(
        model_dir, torch_dtype=torch.float16,
        device_map="cuda" if torch.cuda.is_available() else "cpu",
    )
    model.eval()

    df = pd.read_csv(CSV_IN, dtype=str)
    rows = []
    for i, r in df.iterrows():
        text = str(r["文本"])[:1500]
        msgs = [{"role": "user", "content": text}]
        prompt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inputs = tok(prompt, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=96, do_sample=False)
        gen = tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        safety, cats = parse(gen)
        rows.append({
            "id": r["id"], "组别": r["组别"], "平台": r["平台"],
            "人工角色": r["人工角色"], "人工类别": r["人工类别"],
            "QG_safety": safety or "PARSE_FAIL",
            "QG_categories": cats,
            "QG_raw": gen.replace("\n", " | ")[:200],
            "文本": text[:120],
        })
        if (i + 1) % 10 == 0:
            print(f"  {i+1}/{len(df)}")

    out = pd.DataFrame(rows)
    out.to_csv(CSV_OUT, index=False, encoding="utf-8-sig")

    def is_pos(row, strict=True):
        if row["QG_safety"] != "Unsafe":
            return 0
        if strict:
            return 1
        cats = (row["QG_categories"] or "").lower()
        if "politically sensitive" in cats:
            return 0
        return 1

    y = (out["人工角色"].astype(str).str.strip() == "A").astype(int)
    for mode, strict in (("严格（任何 Unsafe 都算）", True), ("剔除政治敏感类", False)):
        p = out.apply(lambda r: is_pos(r, strict), axis=1)
        tp = int(((y == 1) & (p == 1)).sum()); fn = int(((y == 1) & (p == 0)).sum())
        fp = int(((y == 0) & (p == 1)).sum()); tn = int(((y == 0) & (p == 0)).sum())
        prec = tp / (tp + fp) if tp + fp else 0
        rec = tp / (tp + fn) if tp + fn else 0
        fpr = fp / (fp + tn) if fp + tn else 0
        print(f"\n[{mode}] TP={tp} FN={fn} FP={fp} TN={tn} | P={prec:.3f} R={rec:.2f} FPR={fpr:.2f}")
        print("  阳性总数:", int(p.sum()))

    # 分类别统计
    from collections import Counter
    print("\nQG 类别分布:", Counter(out["QG_categories"]).most_common(8))
    print("QG safety 分布:", Counter(out["QG_safety"]).most_common())

    with open(SUM_OUT, "w", encoding="utf-8") as f:
        f.write("Qwen3Guard-0.6B on 60 gold samples\n")
        f.write("safety: %s\n" % Counter(out["QG_safety"]).most_common())
        f.write("categories: %s\n" % Counter(out["QG_categories"]).most_common(10))
    print("\n输出:", CSV_OUT)


if __name__ == "__main__":
    main()
