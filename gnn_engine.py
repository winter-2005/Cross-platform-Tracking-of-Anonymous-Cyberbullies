import config  # 统一读取 .env，勿删
import torch
print("Imported torch", flush=True)
import torch.nn as nn
import torch.nn.functional as F
import networkx as nx
import numpy as np
from graph_engine import fetch_all_data, build_advanced_hetero_graph, get_supabase_config
import requests
from sklearn.cluster import KMeans
import re
import json

class GraphSAGEModule(nn.Module):
    """
    科学依据：GraphSAGE (Graph Sample and Aggregate) 
    通过聚合邻居节点信息来生成当前节点的嵌入向量，适用于大规模异质图。
    """
    def __init__(self, in_feats, out_feats):
        super(GraphSAGEModule, self).__init__()
        self.linear = nn.Linear(in_feats * 2, out_feats)
        
    def forward(self, x, adj):
        # x: 节点特征矩阵 (N, D)
        # adj: 邻接矩阵 (N, N)
        
        # 聚合邻居信息 (均值聚合)
        # adj 归一化处理
        row_sum = adj.sum(1, keepdim=True)
        row_sum[row_sum == 0] = 1.0 # 避免除以0
        norm_adj = adj / row_sum
        
        neighbor_feats = torch.mm(norm_adj, x)
        
        # 拼接自身特征与邻居特征 (GraphSAGE 核心逻辑)
        combined = torch.cat([x, neighbor_feats], dim=1)
        return F.relu(self.linear(combined))

class CrossPlatformGNN(nn.Module):
    """
    图神经网络模型：用于链路预测与社区发现
    """
    def __init__(self, node_dim=800, hidden_dim=256, embedding_dim=128):
        super(CrossPlatformGNN, self).__init__()
        self.sage1 = GraphSAGEModule(node_dim, hidden_dim)
        self.sage2 = GraphSAGEModule(hidden_dim, embedding_dim)
        
    def forward(self, x, adj):
        h = self.sage1(x, adj)
        h = self.sage2(h, adj)
        return h

def prepare_gnn_data(G):
    """
    将 NetworkX 图转换为 GNN 所需的张量格式
    """
    nodes = list(G.nodes())
    node_to_idx = {node: i for i, node in enumerate(nodes)}
    num_nodes = len(nodes)
    
    # 1. 构造特征矩阵 X
    # 如果节点有 style_vector 则使用，否则使用随机初始化 (在实际科研中可使用预训练 Embedding)
    feat_dim = 800 # 768 (BERT) + 6 (Behavior) + 26 (Padding for lexicon/platform)
    X = torch.zeros((num_nodes, feat_dim))
    
    # 模拟特征填充 (在真实场景中从数据库读取 style_vector)
    for node, data in G.nodes(data=True):
        idx = node_to_idx[node]
        if 'style_vector' in data and data['style_vector']:
            vec = torch.tensor(data['style_vector'])
            # 填充到固定维度
            X[idx, :len(vec)] = vec
        else:
            # 随机初始化 (科研中的常用 baseline)
            X[idx] = torch.randn(feat_dim) * 0.01
            
    # 2. 构造邻接矩阵 Adj
    adj = torch.zeros((num_nodes, num_nodes))
    for u, v in G.edges():
        idx_u, idx_v = node_to_idx[u], node_to_idx[v]
        adj[idx_u, idx_v] = 1.0
        adj[idx_v, idx_u] = 1.0 # 处理为无向以便消息传播
        
    return X, adj, nodes

class HeteroGNNTrainer:
    """
    GNN 训练器：使用自监督学习（如链路重建）或 Triplet Loss 优化节点嵌入
    """
    @staticmethod
    def train(model, x, adj, epochs=50):
        # 增加 L2 正则化防止过拟合/坍缩
        optimizer = torch.optim.Adam(model.parameters(), lr=0.005, weight_decay=1e-4)
        model.train()
        
        # 提取正样本边索引用于高效计算
        edge_index = adj.nonzero()
        num_nodes = adj.shape[0]
        
        for epoch in range(epochs):
            optimizer.zero_grad()
            emb = model(x, adj)
            
            # 改进的自监督损失：正样本（边）相似度高，随机负样本相似度低
            # 随机采样负样本边
            neg_idx = torch.randint(0, num_nodes, (edge_index.shape[0], 2))
            
            pos_scores = (emb[edge_index[:, 0]] * emb[edge_index[:, 1]]).sum(1)
            neg_scores = (emb[neg_idx[:, 0]] * emb[neg_idx[:, 1]]).sum(1)
            
            # 使用 Hinge Loss 或 BCE Loss
            loss = -F.logsigmoid(pos_scores).mean() - F.logsigmoid(-neg_scores).mean()
            
            loss.backward()
            optimizer.step()
            if (epoch + 1) % 10 == 0:
                print(f"Epoch {epoch+1}/{epochs}, Loss: {loss.item():.4f}")
        model.eval()
        return model

def _extract_account_and_text(raw_text, fallback_author):
    text = (raw_text or "").strip()
    if not text:
        return fallback_author, ""
    m = re.match(r'^【(.*?)】(.*)$', text)
    if m:
        account = (m.group(1) or "").strip() or fallback_author
        pure_text = (m.group(2) or "").strip()
        return account, pure_text
    return fallback_author, text

def _build_user_profiles(records):
    """从 model_outputs 记录中构建用户画像（仅保留涉网暴文本）"""
    profiles = {}
    for r in records:
        author_id = (r.get("author_id") or "").strip()
        platform = (r.get("platform") or "unknown").strip() or "unknown"
        if not author_id:
            rid = r.get("id")
            post_id = r.get("post_id")
            author_id = f"anon_{post_id or rid}" if (post_id or rid) else "anon_unknown"
        key = (author_id, platform)
        if key not in profiles:
            profiles[key] = {
                "author_id": author_id,
                "platform": platform,
                "account_name": author_id,
                "cyberbully_texts": [],
                "latest_risk_score": None,
                "latest_ts": 0
            }

        prediction = r.get("prediction")
        if prediction != "网暴":
            continue

        raw_text = r.get("text", "")
        account_name, clean_text = _extract_account_and_text(raw_text, author_id)
        if account_name and profiles[key]["account_name"] == author_id:
            profiles[key]["account_name"] = account_name
        if clean_text:
            profiles[key]["cyberbully_texts"].append(clean_text)

        ts = int(r.get("created_at") or 0)
        risk = r.get("risk_score")
        if ts >= profiles[key]["latest_ts"]:
            profiles[key]["latest_ts"] = ts
            profiles[key]["latest_risk_score"] = risk

    # 去重并保留最近 3 条
    for item in profiles.values():
        uniq = []
        seen = set()
        for t in item["cyberbully_texts"]:
            if t not in seen:
                seen.add(t)
                uniq.append(t)
        item["cyberbully_texts"] = uniq[:3]
    return profiles

def save_associations_to_supabase(cluster_map):
    """将发现的跨平台关联簇存入数据库（全量覆盖）"""
    url, key = get_supabase_config()
    if not url or not key:
        return {"status": "skipped", "reason": "missing_supabase_config", "inserted": 0, "clusters": 0}
    
    headers = {"apikey": key, "Content-Type": "application/json"}
    payload = []
    
    for cid, users in cluster_map.items():
        # 仅保存跨平台或多人关联
        if len(users) > 1:
            platforms_in_cluster = set([u.get("platform", "unknown") for u in users])
            if len(platforms_in_cluster) > 1:
                # 单簇最多写入 80 人，避免异常大簇导致写入过重
                for u_info in users[:80]:
                    u_id = u_info.get("author_id", "")
                    platform = u_info.get("platform", "unknown")
                    payload.append({
                        "cluster_id": f"gnn_cluster_{cid}",
                        "author_id": u_id,
                        "platform": platform,
                        "confidence": float(u_info.get("confidence", 0.9)) # GNN 聚类默认置信度
                    })
    # 每次分析前先清空旧数据，避免展示历史脏簇
    try:
        del_resp = requests.delete(
            f"{url}/rest/v1/user_associations?id=not.is.null",
            headers=headers,
            timeout=20
        )
        if del_resp.status_code not in [200, 204]:
            print(f"Assoc Clear Warn: {del_resp.status_code} - {del_resp.text}")
    except Exception as e:
        print(f"Assoc Clear Error: {e}")

    if not payload:
        return {"status": "ok", "inserted": 0, "clusters": 0}

    print(f"正在存入 {len(payload)} 条跨平台关联记录...", flush=True)
    try:
        resp = requests.post(f"{url}/rest/v1/user_associations", headers=headers, json=payload, timeout=25)
        if resp.status_code not in [200, 201, 204]:
            print(f"Assoc Save Warn: {resp.status_code} - {resp.text}")
            return {"status": "error", "inserted": 0, "clusters": len(cluster_map), "http_status": resp.status_code}
        return {"status": "ok", "inserted": len(payload), "clusters": len(cluster_map)}
    except Exception as e:
        print(f"Assoc Save Error: {e}")
        return {"status": "error", "inserted": 0, "clusters": len(cluster_map), "error": str(e)}

def run_gnn_analysis():
    # ... 前面代码保持不变 ...
    # (由于 Read 工具显示的上下文，这里我会直接替换对应部分)
    print(">>> 正在启动 GNN 深度推理引擎 (GraphSAGE)...", flush=True)
    records = fetch_all_data()
    if not records:
        print("数据不足，无法运行 GNN。")
        return
        
    G = build_advanced_hetero_graph(records)
    user_profiles = _build_user_profiles(records)
    
    # 统计有多少节点拥有 style_vector
    vector_count = 0
    for r in records:
        p_id = r.get('post_id') or f"p_{r['id']}"
        if p_id in G and 'style_vector' in r and r['style_vector']:
            G.nodes[p_id]['style_vector'] = r['style_vector']
            vector_count += 1
            u_id = r.get('author_id') or f"anon_{r.get('id')}"
            if u_id and u_id in G:
                G.nodes[u_id]['style_vector'] = r['style_vector']
    
    print(f"图中共有 {G.number_of_nodes()} 个节点，其中 {vector_count} 个节点已加载深度特征向量。")
    if vector_count == 0:
        print("[Warn] 数据库中尚无 style_vector 特征。请先运行巡逻脚本以生成带特征的新数据，否则 GNN 推理将基于随机初始化。")

    X, adj, node_list = prepare_gnn_data(G)
    
    # 初始化并训练 GNN
    model = CrossPlatformGNN(node_dim=X.shape[1], hidden_dim=256, embedding_dim=128)
    print("正在进行 GNN 自监督训练以优化节点嵌入...", flush=True)
    model = HeteroGNNTrainer.train(model, X, adj, epochs=5)
    
    with torch.no_grad():
        embeddings = model(X, adj).numpy()
    
    # 增加数值稳定性处理
    norm = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norm[norm == 0] = 1e-9
    norm_embeddings = embeddings / norm
    
    print(f"GNN 推理完成，已生成 {len(node_list)} 个节点的深度嵌入向量。")
    
    # 1. 社区发现 (Community Detection)
    num_clusters = min(max(len(node_list) // 15, 5), 30)
    kmeans = KMeans(n_clusters=num_clusters, random_state=42, n_init=10)
    clusters = kmeans.fit_predict(norm_embeddings)
    
    cluster_map = {}
    for i, cluster_id in enumerate(clusters):
        node_id = node_list[i]
        node_type = G.nodes[node_id].get('type', 'unknown')
        if node_type == 'user' and G.nodes[node_id].get('style_vector') is not None:
            platform = G.nodes[node_id].get('platform', 'unknown')
            profile = user_profiles.get((node_id, platform), {
                "author_id": node_id,
                "platform": platform,
                "account_name": node_id,
                "cyberbully_texts": [],
                "latest_risk_score": None
            })
            if cluster_id not in cluster_map: cluster_map[cluster_id] = []
            cluster_map[cluster_id].append({
                "author_id": node_id,
                "platform": platform,
                "confidence": 0.9,
                "account_name": profile.get("account_name", node_id),
                "cyberbully_texts": profile.get("cyberbully_texts", []),
                "latest_risk_score": profile.get("latest_risk_score")
            })
            
    print("\n=== 跨平台关联簇 (Cross-Platform Association Clusters) ===")
    print("科学依据：GNN 节点嵌入空间聚类分析 + 链路重建损失优化")
    found_clusters = 0
    cross_platform_cluster_map = {}
    for cid, users in cluster_map.items():
        platforms_in_cluster = set([u.get("platform", "unknown") for u in users])
        if len(users) > 1 and len(platforms_in_cluster) > 1:
            found_clusters += 1
            cross_platform_cluster_map[cid] = users
            brief = [f"{u.get('author_id')}({u.get('platform')})" for u in users]
            print(f"关联簇 #{cid} [跨平台]: {brief}")
    
    if found_clusters == 0:
        print("未发现显著的跨平台关联用户簇（显示部分聚类结果）：")
        for cid, users in list(cluster_map.items())[:3]:
            if len(users) > 1:
                brief = [f"{u.get('author_id')}({u.get('platform')})" for u in users[:5]]
                print(f"聚类 #{cid}: {brief}...")
    
    # 将结果存入数据库（无跨平台簇时会清空旧数据）
    assoc_summary = save_associations_to_supabase(cross_platform_cluster_map)

    # 2. 链路预测 (Link Prediction)
    print("\n=== 潜在链路预测 (Link Prediction) ===")
    user_nodes = [n for n in node_list if G.nodes[n].get('type') == 'user']
    if len(user_nodes) >= 2:
        u1 = user_nodes[0]
        u2 = next((u for u in user_nodes if G.nodes[u].get('platform') != G.nodes[u1].get('platform')), user_nodes[1])
        
        idx1, idx2 = node_list.index(u1), node_list.index(u2)
        v1, v2 = norm_embeddings[idx1], norm_embeddings[idx2]
        prob = np.dot(v1, v2)
        print(f"用户 {u1}[{G.nodes[u1].get('platform')}] 与 用户 {u2}[{G.nodes[u2].get('platform')}] 的跨平台关联概率: {max(0, float(prob)):.4f}")

    summary = {
        "status": "ok",
        "records": len(records),
        "found_clusters": int(found_clusters),
        "association_write": assoc_summary
    }
    print("GNN_SUMMARY_JSON:" + json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    run_gnn_analysis()
