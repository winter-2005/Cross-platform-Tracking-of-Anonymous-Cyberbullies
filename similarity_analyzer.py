import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
import requests
import os
import json

def get_supabase_config():
    """获取 Supabase 配置"""
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY"))
    if not url or not key:
        # 尝试读取本地配置文件
        cfg_path = os.path.join(os.getcwd(), "supabase_config.json")
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                url = cfg.get("SUPABASE_URL", "").rstrip("/")
                key = (cfg.get("SUPABASE_SECRET_KEY") or cfg.get("SUPABASE_SERVICE_ROLE_KEY") or cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("SUPABASE_ANON_KEY"))
    return url, key

def fetch_user_vectors():
    """从数据库抓取所有带向量的用户记录"""
    url, key = get_supabase_config()
    if not url or not key:
        print("Error: Supabase config missing.")
        return []
    
    api = f"{url}/rest/v1/model_outputs?select=author_id,platform,style_vector,text&style_vector=not.is.null"
    headers = {"apikey": key}
    
    try:
        resp = requests.get(api, headers=headers)
        if resp.status_code == 200:
            return resp.json()
        else:
            print(f"Error fetching data: {resp.status_code} - {resp.text}")
            return []
    except Exception as e:
        print(f"Exception: {e}")
        return []

def analyze_cross_platform_similarity(threshold=0.85):
    """分析跨平台用户的说话风格相似度"""
    records = fetch_user_vectors()
    if not records:
        print("没有找到带风格向量的记录。")
        return []
    
    # 按照平台分组
    platform_users = {}
    for r in records:
        p = r['platform']
        if p not in platform_users:
            platform_users[p] = []
        platform_users[p].append(r)
    
    platforms = list(platform_users.keys())
    matches = []
    
    # 跨平台两两对比
    for i in range(len(platforms)):
        for j in range(i + 1, len(platforms)):
            p1, p2 = platforms[i], platforms[j]
            users1 = platform_users[p1]
            users2 = platform_users[p2]
            
            for u1 in users1:
                v1 = np.array(u1['style_vector']).reshape(1, -1)
                for u2 in users2:
                    v2 = np.array(u2['style_vector']).reshape(1, -1)
                    
                    score = cosine_similarity(v1, v2)[0][0]
                    
                    if score >= threshold:
                        matches.append({
                            "score": round(float(score), 4),
                            "user_a": {"id": u1['author_id'], "platform": p1, "text": u1['text'][:50]},
                            "user_b": {"id": u2['author_id'], "platform": p2, "text": u2['text'][:50]}
                        })
    
    # 按分数降序排列
    matches.sort(key=lambda x: x['score'], reverse=True)
    return matches

if __name__ == "__main__":
    print("开始执行跨平台风格相似度分析...")
    results = analyze_cross_platform_similarity(threshold=0.8)
    if results:
        print(f"发现 {len(results)} 组潜在的跨平台关联用户：")
        for m in results[:10]: # 只显示前10个
            print(f"[{m['score']}] 平台 {m['user_a']['platform']}({m['user_a']['id']}) <-> 平台 {m['user_b']['platform']}({m['user_b']['id']})")
    else:
        print("未发现高相似度的跨平台关联。")
