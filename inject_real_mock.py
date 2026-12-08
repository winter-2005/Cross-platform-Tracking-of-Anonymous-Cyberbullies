import config  # 统一读取 .env，勿删
import os
import json
import uuid
import time
import random
import requests
import graph_engine
import numpy as np

url, key = graph_engine.get_supabase_config()
headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}

def generate_style_vector():
    # 128-dimensional vector, we'll use standard normal
    return [random.uniform(-1, 1) for _ in range(128)]

# We will create two very distinct clusters
style_a = generate_style_vector()
style_b = generate_style_vector()

# Add slight noise to style vectors to simulate real embedding variations
def add_noise(base_vec, noise_level=0.01):
    return [v + random.uniform(-noise_level, noise_level) for v in base_vec]

now = time.time()

mock_posts = [
    # Cluster A: Li bullying incident
    {
        "post_id": f"weibo_{uuid.uuid4().hex[:8]}",
        "platform": "weibo",
        "text": "【清风徐来_8821】那个叫李某某的真是个恶心的人，大家一起去她学校官网留言举报她，让她滚出学校！",
        "prediction": "网暴",
        "confidence": 0.98,
        "risk_score": 92.5,
        "spread_score": 85.3,
        "created_at": int(now - 3600 * 2),
        "style_vector": add_noise(style_a)
    },
    {
        "post_id": f"tieba_{uuid.uuid4().hex[:8]}",
        "platform": "tieba",
        "text": "【贴吧网友_5519】李某某的家庭住址和电话我开盒出来了，兄弟们给我冲她，电话号码是138xxxx1234，看她还敢不敢嚣张！",
        "prediction": "网暴",
        "confidence": 0.99,
        "risk_score": 98.1,
        "spread_score": 91.2,
        "created_at": int(now - 3600 * 1.5),
        "style_vector": add_noise(style_a)
    },
    {
        "post_id": f"reddit_{uuid.uuid4().hex[:8]}",
        "platform": "reddit",
        "text": "【Anonymous_7731】The person named Li is completely garbage. We should dox her and make her lose her job. She deserves to be destroyed.",
        "prediction": "网暴",
        "confidence": 0.97,
        "risk_score": 94.3,
        "spread_score": 82.1,
        "created_at": int(now - 3600 * 3),
        "style_vector": add_noise(style_a)
    },
    
    # Cluster B: Another bullying incident
    {
        "post_id": f"douyin_{uuid.uuid4().hex[:8]}",
        "platform": "douyin",
        "text": "【正义使者_9920】这就是那个张某某的视频，长得真丑还出来作怪，大家给她点踩，让她赶紧去死吧，活着浪费空气。",
        "prediction": "网暴",
        "confidence": 0.96,
        "risk_score": 89.4,
        "spread_score": 95.5,
        "created_at": int(now - 3600 * 1),
        "style_vector": add_noise(style_b)
    },
    {
        "post_id": f"bilibili_{uuid.uuid4().hex[:8]}",
        "platform": "bilibili",
        "text": "【bili_1102】前面说张某某无辜的都是水军吧？这种垃圾就应该被全网封杀，别让她出来丢人现眼了，真的恶心到我了。",
        "prediction": "网暴",
        "confidence": 0.94,
        "risk_score": 85.2,
        "spread_score": 78.4,
        "created_at": int(now - 1800),
        "style_vector": add_noise(style_b)
    },
    {
        "post_id": f"twitter_{uuid.uuid4().hex[:8]}",
        "platform": "twitter",
        "text": "【Justice_4452】This Zhang girl is disgusting. Let's expose her real identity and ruin her life #CyberBully",
        "prediction": "网暴",
        "confidence": 0.95,
        "risk_score": 91.0,
        "spread_score": 88.0,
        "created_at": int(now - 3600 * 4),
        "style_vector": add_noise(style_b)
    }
]

print("Injecting mock posts into model_outputs...")
resp1 = requests.post(f"{url}/rest/v1/model_outputs", headers=headers, json=mock_posts)
print(resp1.status_code, resp1.text)

print("Clearing old user_associations...")
resp2 = requests.delete(f"{url}/rest/v1/user_associations?id=not.is.null", headers=headers)
print(resp2.status_code, resp2.text)

print("Done! You can now run gnn_engine.py to compute clusters.")
