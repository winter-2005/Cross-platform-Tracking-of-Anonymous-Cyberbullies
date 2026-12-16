"""M6 图谱：虎扑回复关系 → 账号共现网络。

节点=账号（uid），边=同一帖子下都发过言，权重=共同出现的帖子数。
输出：核心账号（度/k-core/中介中心性）、社区划分、活跃板块。

用法：python graph_hupu.py
"""

import collections
import json
import os
import sys
from itertools import combinations

import networkx as nx

IN = ".workbuddy/m01/hupu_raw.json"
OUT = ".workbuddy/m01/graph_hupu.json"


def build(rows):
    by_thread = collections.defaultdict(set)
    name_of = {}
    boards = collections.defaultdict(collections.Counter)
    posts = collections.Counter()
    for r in rows:
        uid = r.get("author_uid") or ""
        if not uid:
            continue
        name_of[uid] = r.get("author_name") or uid
        by_thread[r["tid"]].add(uid)
        boards[uid][r.get("board", "")] += 1
        posts[uid] += 1

    G = nx.Graph()
    for uid in name_of:
        G.add_node(uid, name=name_of[uid], posts=posts[uid])

    for tid, users in by_thread.items():
        if len(users) > 30:      # 大帖全连接会爆炸，取前 30 个活跃即可
            users = set(sorted(users, key=lambda u: -posts[u])[:30])
        for a, b in combinations(sorted(users), 2):
            if G.has_edge(a, b):
                G[a][b]["weight"] += 1
            else:
                G.add_edge(a, b, weight=1)
    return G, boards, name_of, posts


def main():
    rows = json.load(open(IN, encoding="utf-8"))
    G, boards, name_of, posts = build(rows)
    print(f"节点 {G.number_of_nodes()} | 边 {G.number_of_edges()}")

    deg = dict(G.degree())
    wdeg = dict(G.degree(weight="weight"))
    core = nx.core_number(G)
    # 中介中心性：图不大就直接算，k 采样保底
    if G.number_of_nodes() <= 3000:
        btw = nx.betweenness_centrality(G, weight="weight", k=min(500, G.number_of_nodes()))
    else:
        btw = nx.betweenness_centrality(G, k=500)
    comms = nx.algorithms.community.louvain_communities(G, weight="weight", seed=42)
    pr_raw = nx.pagerank(G, weight="weight")
    pr_max = max(pr_raw.values()) if pr_raw else 1.0
    pagerank = {u: round(v / pr_max, 4) for u, v in pr_raw.items()}

    def top(d, n=10):
        return sorted(d.items(), key=lambda kv: -kv[1])[:n]

    print("\n度数 Top5:", [(name_of[u], v) for u, v in top(deg, 5)])
    print("加权度 Top5:", [(name_of[u], v) for u, v in top(wdeg, 5)])
    print("k-core Top5:", [(name_of[u], v) for u, v in top(core, 5)])
    print("中介 Top5:", [(name_of[u], round(v, 3)) for u, v in top(btw, 5)])
    print("社区数:", len(comms), "| 最大社区:", sorted((len(c) for c in comms), reverse=True)[:5])

    top_nodes = []
    for u, _ in top(wdeg, 20):
        top_nodes.append({
            "uid": u, "name": name_of[u], "posts": posts[u],
            "degree": deg[u], "weighted_degree": wdeg[u], "k_core": core[u],
            "betweenness": round(btw.get(u, 0), 4),
            "boards": dict(boards[u]),
        })

    result = {
        "nodes": G.number_of_nodes(), "edges": G.number_of_edges(),
        "community_count": len(comms),
        "communities": [len(c) for c in sorted(comms, key=len, reverse=True)[:10]],
        "top": top_nodes,
        "pagerank": pagerank,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(result, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
