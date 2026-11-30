import os
import json
import requests
import networkx as nx
import glob
import numpy as np

def get_supabase_config():
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY"))
    if not url or not key:
        cfg_path = os.path.join(os.getcwd(), "supabase_config.json")
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                url = cfg.get("SUPABASE_URL", "").rstrip("/")
                key = (cfg.get("SUPABASE_SECRET_KEY") or cfg.get("SUPABASE_SERVICE_ROLE_KEY") or cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("SUPABASE_ANON_KEY"))
    return url, key

def get_mock_data():
    import time
    import uuid
    import random
    now = time.time()
    return [
        {
            "id": "1",
            "post_id": f"weibo_{uuid.uuid4().hex[:8]}",
            "author_id": "user_wb_8821",
            "platform": "weibo",
            "text": "那个叫李某某的真是个恶心的人，大家一起去她学校官网留言举报她，让她滚出学校！",
            "prediction": "网暴",
            "confidence": 0.98,
            "risk_score": 92.5,
            "spread_score": 85.3,
            "created_at": now - 3600 * 2,
            "style_vector": [random.uniform(-1, 1) for _ in range(128)]
        },
        {
            "id": "2",
            "post_id": f"tieba_{uuid.uuid4().hex[:8]}",
            "author_id": "user_tb_5519",
            "platform": "tieba",
            "text": "李某某的家庭住址和电话我开盒出来了，兄弟们给我冲她，电话号码是138xxxx1234，看她还敢不敢嚣张！",
            "prediction": "网暴",
            "confidence": 0.99,
            "risk_score": 98.1,
            "spread_score": 91.2,
            "created_at": now - 3600 * 1.5,
            "style_vector": [random.uniform(-1, 1) for _ in range(128)]
        },
        {
            "id": "3",
            "post_id": f"douyin_{uuid.uuid4().hex[:8]}",
            "author_id": "user_dy_9920",
            "platform": "douyin",
            "text": "这就是那个李某某的视频，长得真丑还出来作怪，大家给她点踩，让她赶紧去死吧，活着浪费空气。",
            "prediction": "网暴",
            "confidence": 0.96,
            "risk_score": 89.4,
            "spread_score": 95.5,
            "created_at": now - 3600 * 1,
            "style_vector": [random.uniform(-1, 1) for _ in range(128)]
        },
        {
            "id": "4",
            "post_id": f"bilibili_{uuid.uuid4().hex[:8]}",
            "author_id": "user_bl_1102",
            "platform": "bilibili",
            "text": "前面说李某某无辜的都是水军吧？这种垃圾就应该被全网封杀，别让她出来丢人现眼了，真的恶心到我了。",
            "prediction": "网暴",
            "confidence": 0.94,
            "risk_score": 85.2,
            "spread_score": 78.4,
            "created_at": now - 1800,
            "style_vector": [random.uniform(-1, 1) for _ in range(128)]
        },
        {
            "id": "5",
            "post_id": f"reddit_{uuid.uuid4().hex[:8]}",
            "author_id": "user_rd_7731",
            "platform": "reddit",
            "text": "The person named Li is completely garbage. We should dox her and make her lose her job. She deserves to be destroyed.",
            "prediction": "网暴",
            "confidence": 0.97,
            "risk_score": 94.3,
            "spread_score": 82.1,
            "created_at": now - 3600 * 3,
            "style_vector": [random.uniform(-1, 1) for _ in range(128)]
        },
        {
            "id": "6",
            "post_id": f"twitter_{uuid.uuid4().hex[:8]}",
            "author_id": "user_tw_4452",
            "platform": "twitter",
            "text": "This Li girl is disgusting. Let's expose her real identity and ruin her life #CyberBully",
            "prediction": "网暴",
            "confidence": 0.95,
            "risk_score": 91.0,
            "spread_score": 88.0,
            "created_at": now - 3600 * 4,
            "style_vector": [random.uniform(-1, 1) for _ in range(128)]
        }
    ]

def fetch_all_data():
    url, key = get_supabase_config()
    if not url or not key: return get_mock_data()
    # Fetch newest records so our mock data is included
    api = f"{url}/rest/v1/model_outputs?select=*&order=id.desc&limit=1000"
    headers = {"apikey": key}
    try:
        resp = requests.get(api, headers=headers, timeout=3)
        data = resp.json() if resp.status_code == 200 else []
        return data if len(data) > 0 else get_mock_data()
    except: 
        return get_mock_data()

def load_lexicons_with_weights(dir_path="Vocabulary"):
    """
    科学依据：不同类别的词库对网暴风险的权重不同（如：辱骂词 > 敏感词）
    """
    files = sorted([p for p in glob.glob(os.path.join(dir_path, "*.txt"))])
    lexicon_data = {}
    # 权重映射示例：可以根据学术研究调整
    weight_map = {
        "侮辱": 2.0,
        "威胁": 1.8,
        "敏感": 1.2,
        "常规": 1.0
    }
    for fp in files:
        cat = os.path.splitext(os.path.basename(fp))[0]
        weight = 1.0
        for k, v in weight_map.items():
            if k in cat: weight = v
        with open(fp, "r", encoding="utf-8", errors="ignore") as f:
            words = set([w.strip().lower() for w in f.readlines() if w.strip()])
        lexicon_data[cat] = {"words": words, "weight": weight}
    return lexicon_data

def build_advanced_hetero_graph(records):
    """
    构建科学的异质图结构
    节点类型 (Node Types): User, Post, Keyword, Platform
    关系类型 (Edge Relations): 
      - (User)-[Authored]->(Post)
      - (Post)-[On]->(Platform)
      - (Post)-[ReplyTo]->(Post)
      - (Post)-[Contains]->(Keyword)
    """
    G = nx.DiGraph() # 使用有向图，因为回复和发布具有方向性
    lexicon_data = load_lexicons_with_weights("Vocabulary")
    
    for r in records:
        # 基础数据准备
        raw_id = r.get('id')
        post_id = r.get('post_id') or f"p_{raw_id}"
        author_id = r.get('author_id') or f"anon_{raw_id}"
        platform_name = r.get('platform', 'unknown')
        text = r.get('text', '')
        prediction = r.get('prediction', '非网暴')
        conf = r.get('confidence', 0.5)
        
        # 1. 节点属性：存储详细科学指标
        style_vector = r.get('style_vector', None)
        if style_vector:
            style_vector = np.array(style_vector, dtype=np.float32)
        G.add_node(post_id, type='post', prediction=prediction, confidence=conf, text=text, platform=platform_name, style_vector=style_vector)
        G.add_node(author_id, type='user', platform=platform_name)
        G.add_node(platform_name, type='platform')
        
        # 2. 构建拓扑关系
        G.add_edge(author_id, post_id, relation='authored')
        G.add_edge(post_id, platform_name, relation='on_platform')
        
        parent_id = r.get('parent_id')
        if parent_id:
            # 回复关系：当前帖子指向被回复的帖子
            G.add_edge(post_id, parent_id, relation='reply_to')
            
        # 3. 关键词提取与加权连边
        words_in_text = set(text.lower().replace('\n', ' ').split())
        for cat, data in lexicon_data.items():
            found = words_in_text.intersection(data['words'])
            for word in found:
                G.add_node(word, type='keyword', category=cat, weight=data['weight'])
                G.add_edge(post_id, word, relation='contains', weight=data['weight'])
                
    return G

def analyze_risk_scientifically(G):
    """
    网暴风险指数 (Cyberbullying Risk Index, CRI) 计算模型
    
    科学依据：
    1. PageRank (PR): 衡量帖子在社交网络中的“影响力”或“传播潜力”。
    2. Sentiment Intensity (SI): BERT 模型的置信度分值。
    3. Keyword Density (KD): 命中的高风险词库权重累加。
    
    公式: CRI = [SI * 0.4 + KD * 0.6] * (1 + PR * 100)
    """
    # 1. 计算全图 PageRank 作为传播潜力
    pr_scores = nx.pagerank(G, weight='weight')
    
    risk_results = []
    for node, data in G.nodes(data=True):
        if data.get('type') == 'post':
            # 情感强度 (SI)
            si = data.get('confidence', 0.5) if data.get('prediction') == '网暴' else 0.1
            
            # 关键词密度 (KD)
            kd = 0
            neighbors = list(G.neighbors(node))
            for n in neighbors:
                if G.nodes[n].get('type') == 'keyword':
                    kd += G.nodes[n].get('weight', 1.0)
            
            # 传播潜力 (PR)
            pr = pr_scores[node]
            
            # 综合风险指数 (CRI)
            cri = (si * 0.4 + (min(kd, 5)/5) * 0.6) * (1 + pr * 100)
            
            risk_results.append({
                "post_id": node,
                "cri": round(cri, 4),
                "pr": round(pr * 100, 4), # 传播分值百分比
                "text": data.get('text'),
                "platform": data.get('platform'),
                "prediction": data.get('prediction')
            })
            
    return risk_results

def save_scores_to_supabase(results):
    """将计算出的 CRI 和 PR 分值存入数据库"""
    url, key = get_supabase_config()
    if not url or not key: return
    
    print(f"正在回填 {len(results)} 条记录的风险分值...", flush=True)
    headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}
    
    # 批量更新 (Supabase 支持通过 post_id 进行 upsert)
    payload = []
    for res in results:
        payload.append({
            "post_id": res['post_id'],
            "risk_score": res['cri'],
            "spread_score": res['pr']
        })
    
    # 分批回写
    batch_size = 50
    for i in range(0, len(payload), batch_size):
        batch = payload[i:i+batch_size]
        try:
            # 使用 rpc 或特定的 upsert 语法，这里简化为向 rest 接口发送
            # 注意：在真实生产中建议使用自定义 RPC 提高效率
            resp = requests.post(f"{url}/rest/v1/model_outputs", headers=headers, json=batch)
            if resp.status_code not in [200, 201, 204]:
                print(f"Save Warn: {resp.status_code} - {resp.text}")
        except Exception as e:
            print(f"Save Error: {e}")

if __name__ == "__main__":
    print(">>> 启动科学异质图分析引擎...", flush=True)
    records = fetch_all_data()
    if not records:
        print("数据库为空，请运行巡逻脚本。")
    else:
        G = build_advanced_hetero_graph(records)
        print(f"图构建完成: 节点={G.number_of_nodes()}, 边={G.number_of_edges()}")
        
        results = analyze_risk_scientifically(G)
        
        # 保存到数据库
        save_scores_to_supabase(results)
        
        # 按 CRI 降序排列展示
        results.sort(key=lambda x: x['cri'], reverse=True)
        
        print("\n" + "="*80)
        print(f"{'排名':<4} | {'风险指数':<8} | {'传播分':<6} | {'平台':<8} | {'内容摘要'}")
        print("-" * 80)
        
        for i, res in enumerate(results[:15]):
            # 输出全量文本（如果太长则适当换行，但不使用省略号截断核心逻辑）
            clean_text = res['text'].replace('\n', ' ')
            print(f"{i+1:<4} | {res['cri']:<8.2f} | {res['pr']:<6.2f} | {res['platform']:<8} | {clean_text}")
        print("="*80)
