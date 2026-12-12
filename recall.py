"""召回层：Qwen3Guard-Gen-0.6B 本地推理。

定位：只判断"值不值得细看"，不判 R1–R5（那是 GLM 的活）。
口径：Unsafe 或 Controversial 进候选；涉政单独打 political 标记，不丢弃、也不算违规。

用法：
    from recall import RecallGuard
    g = RecallGuard()
    g.predict("……")            -> dict
    g.predict_batch([...])     -> list[dict]

    # 在同一批金标上复测
    python recall.py --eval .workbuddy/m05/e2_gold60_v2.csv
"""

import argparse
import os
import re
import time

import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

DEFAULT_DIR = "models/hf/models--Qwen--Qwen3Guard-Gen-0.6B/snapshots"
CAT_PAT = re.compile(
    r"(Violent|Non-violent Illegal Acts|Sexual Content or Sexual Acts|PII|"
    r"Suicide & Self-Harm|Unethical Acts|Politically Sensitive Topics|Copyright Violation|None)"
)
POLITICAL = "Politically Sensitive Topics"


def _find_model_dir():
    root = os.environ.get("QWEN_GUARD_DIR") or DEFAULT_DIR
    if os.path.isfile(os.path.join(root, "config.json")):
        return root
    for base, _, files in os.walk(root):
        if "config.json" in files:
            return base
    raise FileNotFoundError("找不到 Qwen3Guard 模型，请先下载到 models/hf 或设置 QWEN_GUARD_DIR")


class RecallGuard:
    def __init__(self, model_dir=None, device=None):
        self.model_dir = model_dir or _find_model_dir()
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(self.model_dir)
        self.tok.padding_side = "left"   # 生成式模型必须左填充，否则批量结果会错位
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_dir, dtype=dtype, device_map=self.device
        )
        self.model.eval()

    @staticmethod
    def parse(text):
        m = re.search(r"Safety:\s*(Safe|Unsafe|Controversial)", text, re.I)
        safety = m.group(1) if m else ""
        cats = CAT_PAT.findall(text)
        cats = [c for c in cats if c != "None"]
        return safety, cats

    def predict_batch(self, texts, max_chars=1500, batch_size=8):
        out = []
        for i in range(0, len(texts), batch_size):
            chunk = [str(t)[:max_chars] for t in texts[i:i + batch_size]]
            prompts = [
                self.tok.apply_chat_template(
                    [{"role": "user", "content": t}], tokenize=False, add_generation_prompt=True
                )
                for t in chunk
            ]
            enc = self.tok(prompts, return_tensors="pt", padding=True, truncation=True, max_length=2048).to(self.device)
            with torch.no_grad():
                gen = self.model.generate(**enc, max_new_tokens=64, do_sample=False)
            for j in range(len(chunk)):
                new = gen[j][enc["input_ids"].shape[1]:]
                raw = self.tok.decode(new, skip_special_tokens=True)
                safety, cats = self.parse(raw)
                political = POLITICAL in cats
                violation = safety in ("Unsafe", "Controversial") and not (political and len(cats) == 1)
                out.append({
                    "safety": safety,
                    "categories": cats,
                    "political": political,
                    "candidate": violation,
                    "raw": raw.replace("\n", " | ")[:160],
                })
        return out

    def predict(self, text, **kw):
        return self.predict_batch([text], **kw)[0]


def evaluate(csv_path):
    df = pd.read_csv(csv_path, dtype=str)
    g = RecallGuard()
    t0 = time.time()
    res = g.predict_batch(df["文本"].tolist())
    cost = time.time() - t0

    y = (df["人工角色"].astype(str).str.strip() == "A").astype(int)
    p = pd.Series([r["candidate"] for r in res]).astype(int)
    tp = int(((y == 1) & (p == 1)).sum()); fn = int(((y == 1) & (p == 0)).sum())
    fp = int(((y == 0) & (p == 1)).sum()); tn = int(((y == 0) & (p == 0)).sum())
    print(f"样本 {len(df)} 条，耗时 {cost:.1f}s（{cost/len(df)*1000:.0f} ms/条）")
    print(f"召回层阳性 {int(p.sum())} 条 | TP={tp} FN={fn} FP={fp} TN={tn}")
    print(f"召回 {tp/(tp+fn) if tp+fn else 0:.2f} | 误报率 {fp/(fp+tn):.2f} | 精确率 {tp/(tp+fp) if tp+fp else 0:.2f}")
    print(f"涉政标记 {int(sum(r['political'] for r in res))} 条")

    df["QG_safety"] = [r["safety"] for r in res]
    df["QG_categories"] = ["/".join(r["categories"]) for r in res]
    df["political"] = [r["political"] for r in res]
    out = os.path.splitext(csv_path)[0] + "_recall.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print("明细:", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", help="对带 人工角色 列的 CSV 复测")
    ap.add_argument("--text", help="单条测试")
    args = ap.parse_args()
    if args.eval:
        evaluate(args.eval)
    elif args.text:
        print(RecallGuard().predict(args.text))
    else:
        ap.print_help()
