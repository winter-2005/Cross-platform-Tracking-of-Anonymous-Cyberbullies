import config  # 统一读取 .env，勿删
import os
import time
import json
import requests
import torch
from transformers import BertTokenizer
from transformers import default_data_collator
import torch.utils.data as td
import numpy as np
import bert_cyberbully_train as m

def load_model_and_resources():
    categories, lexicon_sets = m.load_lexicons("Vocabulary")
    feat_dim = 3 + len(categories)
    tok_path = "./best_bert_cyberbully_tokenizer"
    if os.path.isdir(tok_path):
        tokenizer = BertTokenizer.from_pretrained(tok_path)
    else:
        tokenizer = BertTokenizer.from_pretrained("bert-base-chinese")
    model = m.FusionModel("bert-base-chinese", feat_dim, num_labels=2)
    sd = torch.load(os.path.join("best_bert_cyberbully_model", "pytorch_model.bin"), map_location="cpu")
    model.load_state_dict(sd)
    model.eval()
    return tokenizer, model, categories, lexicon_sets

def predict_batch(texts, tokenizer, model, lexicon_sets):
    enc = tokenizer(texts, truncation=True, padding=True, max_length=128, return_tensors="pt")
    feats = [m.compute_keyword_features(t, lexicon_sets) for t in texts]
    kw = torch.stack(feats, dim=0)
    with torch.no_grad():
        out = model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"], keyword_feats=kw, return_style_vector=True)
        logits = out.logits
        probs = torch.softmax(logits, dim=1)
        preds = torch.argmax(logits, dim=1)
    res = []
    for i, t in enumerate(texts):
        p = preds[i].item()
        c = probs[i][p].item()
        style_vector = out.hidden_states[i].cpu().numpy().tolist()
        res.append({"text": t, "prediction": "网暴" if p == 1 else "非网暴", "confidence": round(c, 4), "style_vector": style_vector})
    return res

def supabase_write(rows, table="model_outputs", platform="demo"):
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY"))
    if not url or not key:
        return False
    api = f"{url}/rest/v1/{table}"
    payload = []
    ts = int(time.time())
    for r in rows:
        payload.append({
            "text": r["text"],
            "prediction": r["prediction"],
            "style_vector": r["style_vector"],
            "confidence": r["confidence"],
            "platform": platform,
            "created_at": ts
        })
    headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "return=representation"}
    try:
        resp = requests.post(api, headers=headers, data=json.dumps(payload))
        return resp.status_code in (200, 201)
    except Exception:
        return False

def main():
    tokenizer, model, categories, lexicon_sets = load_model_and_resources()
    samples = [
        "你这人真讨厌，垃圾！",
        "今天天气真好，适合出去玩。",
        "这个观点我不同意，我们可以讨论一下。"
    ]
    results = predict_batch(samples, tokenizer, model, lexicon_sets)
    ok = supabase_write(results)
    payload = {"written_to_supabase": ok, "results": results}
    print(json.dumps(payload, ensure_ascii=False))
    try:
        with open("pipeline_output.json", "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

if __name__ == "__main__":
    main()
