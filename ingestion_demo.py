import config  # 统一读取 .env，勿删
import sys
import io

# 强制将标准输出和错误输出设置为 UTF-8，防止 Windows 下打印 Emoji 报错
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import os
import json
import time
import torch
from transformers import BertTokenizer

import bert_cyberbully_train as m
import adapters

def _load_supabase_config():
    cfg_path = os.path.join(os.getcwd(), "supabase_config.json")
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None

def supabase_write(rows, table="model_outputs", platform="demo"):
    import requests
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY"))
    key_type = "service" if (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")) else ("anon" if (os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY")) else None)
    if not url or not key:
        cfg = _load_supabase_config() or {}
        url = (cfg.get("SUPABASE_URL", "") or "").rstrip("/")
        key = (cfg.get("SUPABASE_SECRET_KEY") or cfg.get("SUPABASE_SERVICE_ROLE_KEY") or cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("SUPABASE_ANON_KEY"))
        key_type = "service" if (cfg.get("SUPABASE_SECRET_KEY") or cfg.get("SUPABASE_SERVICE_ROLE_KEY")) else ("anon" if (cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("SUPABASE_ANON_KEY")) else None)
    if not url or not key:
        return False, 0, "missing_url_or_key", key_type
    
    # --- 去重逻辑开始 ---
    # 1. 提取本次待写入的所有 post_id
    incoming_ids = [r.get("post_id") or r.get("id") for r in rows if (r.get("post_id") or r.get("id"))]
    existing_ids = set()
    
    if incoming_ids:
        # 2. 查询数据库中已存在的 ID
        safe_ids = [str(i) for i in incoming_ids if i]
        if safe_ids:
            # 分批查询，每批 10 个 ID，防止 URL 过长导致网络错误
            batch_size = 10
            for i in range(0, len(safe_ids), batch_size):
                batch_ids = safe_ids[i:i + batch_size]
                id_query = ",".join([f'"{bid}"' for bid in batch_ids])
                check_url = f"{url}/rest/v1/{table}?select=post_id&post_id=in.({id_query})"
                check_headers = {"apikey": key}
                try:
                    # 增加超时和重试逻辑
                    check_resp = requests.get(check_url, headers=check_headers, timeout=15)
                    if check_resp.status_code == 200:
                        existing_data = check_resp.json()
                        for d in existing_data:
                            if "post_id" in d:
                                existing_ids.add(d["post_id"])
                except Exception as e:
                    # 只有在真的失败时打印
                    print(f"[Warn] 去重检查分批查询异常 (Batch {i//batch_size}): {e}")
                    pass
    # --- 去重逻辑结束 ---

    api = f"{url}/rest/v1/{table}"
    payload = []
    ts = int(time.time())
    
    skipped_count = 0
    for r in rows:
        rid = r.get("post_id") or r.get("id")
        if rid in existing_ids:
            skipped_count += 1
            continue

        item = {
            "text": r["text"],
            "prediction": r["prediction"],
            "confidence": r["confidence"],
            "platform": platform,
            # 原生时间；拿不到就是 0，绝不用入库时刻冒充
            "created_at": int(r.get("created_at") or 0),
        }
        if rid:
            item["post_id"] = rid
        # 只写解析出来的真实作者；缺失就留空，不编 anon_xxx
        if r.get("author_uid"):
            item["author_id"] = str(r["author_uid"])
        for k in ("native_id", "author_name", "board", "url", "ip_location"):
            if r.get(k):
                item[k] = r[k]
        if r.get("media_count"):
            item["media_count"] = int(r.get("media_count") or 0)
        if "parent_id" in r:
            item["parent_id"] = r["parent_id"]
        if "style_vector" in r:
            item["style_vector"] = r["style_vector"]
            
        payload.append(item)
        
    if skipped_count > 0:
        print(f"[Info] 已跳过 {skipped_count} 条重复数据")

    headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "return=representation"}
    try:
        if not payload:
            return True, 200, "no_new_data", key_type
        resp = requests.post(api, headers=headers, data=json.dumps(payload))
        ok = resp.status_code in (200, 201)
        return ok, resp.status_code, getattr(resp, "text", ""), key_type
    except Exception as e:
        return False, 0, str(e), key_type

import siamese_vector_engine as sve

def predict_batch(items, tokenizer, model, lexicon_sets):
    if not items:
        return []
    
    texts = []
    for it in items:
        if isinstance(it, dict):
            texts.append(it.get("text", ""))
        else:
            texts.append(str(it))
            
    enc = tokenizer(texts, truncation=True, padding=True, max_length=128, return_tensors="pt")
    feats = [m.compute_keyword_features(t, lexicon_sets) for t in texts]
    kw = torch.stack(feats, dim=0)
    
    with torch.no_grad():
        out = model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"], keyword_feats=kw, return_style_vector=True)
        logits = out.logits
        probs = torch.softmax(logits, dim=1)
        preds = torch.argmax(logits, dim=1)
        bert_hidden_states = out.hidden_states.cpu().numpy()
        
    res = []
    for i, t in enumerate(texts):
        p = preds[i].item()
        c = probs[i][p].item()
        
        # 科学依据：融合 BERT 语言风格特征 + 行为元数据特征
        multimodal_vec = sve.extract_multimodal_user_vector(bert_hidden_states[i], items[i] if isinstance(items[i], dict) else {})
        
        result_item = {
            "text": t,
            "prediction": "网暴" if p == 1 else "非网暴",
            "confidence": round(c, 4),
            "style_vector": multimodal_vec # 存储多模态融合向量
        }
        
        if isinstance(items[i], dict):
            for k, v in items[i].items():
                if k not in result_item:
                    result_item[k] = v
                    
        res.append(result_item)
    return res

def main():
    # 默认平台改为 reddit
    platform = os.environ.get("PLATFORM", "reddit")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    
    # 根据不同平台打印不同的启动日志
    if platform == "weibo":
        keyword = os.environ.get("KEYWORD", "网络暴力")
        print(f"🚀 启动微博 Scrapling 爬虫，目标: {keyword}")
    elif platform == "tieba":
        tieba_name = os.environ.get("TIEBA_NAME", "python")
        print(f"🚀 启动贴吧 Scrapling 爬虫，目标: {tieba_name}吧")
    
    posts = []
    if platform == "v2ex":
        # 抓取 V2EX 热门话题
        posts = adapters.fetch_v2ex_real(limit=20)
    elif platform == "reddit":
        # 抓取 Reddit 中文板块
        subreddit = os.environ.get("SUBREDDIT", "China_irl")
        posts = adapters.fetch_reddit_public(subreddit=subreddit, limit=25)
    elif platform == "weibo":
        # 抓取微博移动端搜索结果
        keyword = os.environ.get("KEYWORD", "网络暴力")
        posts = adapters.fetch_weibo_scrapling(keyword=keyword, limit=20)
    elif platform == "tieba":
        # 抓取百度贴吧
        tieba_name = os.environ.get("TIEBA_NAME", "python")
        cookie_str = os.environ.get("TIEBA_COOKIE", "")
        if not cookie_str:
            print("[Warn] 未提供 TIEBA_COOKIE，尝试匿名抓取（可能失败）...")
        posts = adapters.fetch_tieba_scrapling(kw=tieba_name, limit=20, cookie_str=cookie_str)
    else:
        # 默认回退到 v2ex
        posts = adapters.fetch_v2ex_real(limit=20)
    
    categories, lexicon_sets = m.load_lexicons("Vocabulary")
    tokenizer_path = "./best_bert_cyberbully_tokenizer"
    if os.path.isdir(tokenizer_path):
        tokenizer = BertTokenizer.from_pretrained(tokenizer_path, local_files_only=True)
    else:
        try:
            tokenizer = BertTokenizer.from_pretrained("bert-base-chinese")
        except Exception:
            posts = [] 
            tokenizer = None
            
    model = m.FusionModel("bert-base-chinese", 3 + len(categories), num_labels=2)
    sd = torch.load(os.path.join("best_bert_cyberbully_model", "pytorch_model.bin"), map_location="cpu")
    model.load_state_dict(sd)
    model.eval()
    
    if not posts:
        print(f"[Warn] {platform} 平台抓取结果为空，可能被反爬或网络异常。")
        # 避免后续逻辑报错
        # 但不要直接退出，让它生成一个空的输出，以便上层调用者知道发生了什么
        
    results = predict_batch(posts, tokenizer, model, lexicon_sets) if tokenizer else []
    ok, status, resp_text, key_type = supabase_write(results, platform=platform)
    # 为了防止控制台被大量向量数据刷屏，打印时移除 style_vector
    out_for_print = {
        "platform": platform, 
        "written_to_supabase": ok, 
        "status": status, 
        "key_type": key_type, 
        "count": len(results), 
        "results_preview": []
    }
    
    # 只保留部分结果用于预览，且不包含向量
    for item in results[:3]:
        preview_item = item.copy()
        if "style_vector" in preview_item:
            del preview_item["style_vector"]
        out_for_print["results_preview"].append(preview_item)
        
    print(json.dumps(out_for_print, ensure_ascii=False))
    
    # 完整数据写入文件
    out = {"platform": platform, "written_to_supabase": ok, "status": status, "key_type": key_type, "count": len(results), "results": results}
    try:
        with open("ingestion_output.json", "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

if __name__ == "__main__":
    main()
