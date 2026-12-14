"""M10 团伙层级：核心 / 中转 / 外围。

图：同帖共现（无向，边权=共现次数）。
层级：
    核心 = k-core ≥ P90 且 加权度 ≥ P90 且 发帖 ≥3
    中转 = 中介中心性 ≥ P95（连接多个圈子的人）
    其余 = 外围
输出：.workbuddy/m01/groups.json
"""

import collections
import json
import os

import networkx as nx

RAW = ".workbuddy/m01/hupu_raw.json"
OUT = ".workbuddy/m01/groups.json"


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    by_thread = collections.defaultdict(set)
    name, posts = {}, collections.Counter()
    for r in rows:
        uid = r.get("author_uid")
        if not uid:
            continue
        name[uid] = r.get("author_name") or ("用户" + uid[-4:])
        posts[uid] += 1
        by_thread[r["tid"]].add(uid)

    G = nx.Graph()
    for u in name:
        G.add_node(u, name=name[u])
    for users in by_thread.values():
        us = list(users)[:30]
        for i in range(len(us)):
            for j in range(i + 1, len(us)):
                a, b = us[i], us[j]
                if G.has_edge(a, b):
                    G[a][b]["weight"] += 1
                else:
                    G.add_edge(a, b, weight=1)

    core = nx.core_number(G)
    wdeg = dict(G.degree(weight="weight"))
    btw = nx.betweenness_centrality(G, k=min(300, G.number_of_nodes()), weight="weight")
    comms = nx.algorithms.community.louvain_communities(G, weight="weight", seed=42)

    def p90(d):
        vs = sorted(d.values())
        return vs[max(0, int(len(vs) * 0.9) - 1)] if vs else 0

    core_th, wdeg_th = p90(core), p90(wdeg)
    layers = {"核心": [], "中转": [], "外围": []}
    for u in G.nodes:
        if core[u] >= core_th and wdeg[u] >= wdeg_th and posts[u] >= 3:
            layers["核心"].append(u)
        else:
            layers["外围"].append(u)
    # 中介中心性在采样估计下会出现大量 0，按绝对阈值会误收 55 人；
    # 改为"非核心里中介最高的 20 人"，数量可控且每个都有实际桥接值。
    relay = sorted((u for u in layers["外围"] if btw[u] > 0), key=lambda u: -btw[u])[:20]
    layers["中转"] = relay
    layers["外围"] = [u for u in layers["外围"] if u not in set(relay)]
    btw_th = btw[relay[-1]] if relay else 0

    def pack(u, layer):
        return {"uid": u, "name": name[u], "layer": layer, "posts": posts[u],
                "degree": G.degree(u), "weighted_degree": wdeg[u],
                "k_core": core[u], "betweenness": round(btw[u], 4)}

    detail = {k: [pack(u, k) for u in sorted(v, key=lambda x: -wdeg[x])]
              for k, v in layers.items()}

    # 每个核心账号所在社区规模
    comm_of = {}
    for i, c in enumerate(comms):
        for u in c:
            comm_of[u] = (i, len(c))
    for x in detail["核心"]:
        i, n = comm_of.get(x["uid"], (-1, 0))
        x["community"] = f"簇{i}" if i >= 0 else "—"
        x["community_size"] = n

    out = {
        "counts": {k: len(v) for k, v in layers.items()},
        "thresholds": {"k_core_p90": core_th, "wdeg_p90": wdeg_th,
                       "relay_top": len(relay), "relay_min_btw": round(btw_th, 4)},
        "core": detail["核心"][:20],
        "relay": detail["中转"][:20],
        "communities": len(comms),
        "note": "层级按网络结构判定，不等于现实身份；仅作研判线索",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("节点", G.number_of_nodes(), "边", G.number_of_edges(), "社区", len(comms))
    print("阈值", out["thresholds"])
    print("层级", out["counts"])
    for x in detail["核心"][:6]:
        print(f"  核心 {x['name']:<12} 发帖{x['posts']:<3} 度{x['degree']:<4} "
              f"kcore{x['k_core']:<3} {x.get('community','')}({x.get('community_size',0)})")
    for x in detail["中转"][:3]:
        print(f"  中转 {x['name']:<12} 中介{x['betweenness']}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
