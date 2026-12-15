"""导出前端用的静态数据：风险榜、图谱、漏斗。

输出到 大创网页/data/*.json
"""

import csv
import json
import os
import sys
import time
from itertools import combinations

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from risk import si_of, kd_of, cri_of, level_of

OUT_DIR = "大创网页/data"
HUPU = ".workbuddy/m01/hupu_labels_all.csv"
RAW = ".workbuddy/m01/hupu_raw.json"


def load_verified():
    import json as _j
    try:
        g = _j.load(open(".workbuddy/m01/hupu_gold_seed.json", encoding="utf-8"))
        return {x["native_id"] for x in g}
    except Exception:
        return set()


def export_risk():
    rows = list(csv.DictReader(open(HUPU, encoding="utf-8-sig")))
    thread_size = {}
    for r in rows:
        tid = r["native_id"].split("-")[0]
        thread_size[tid] = thread_size.get(tid, 0) + 1
    mx = max(thread_size.values()) or 1

    verified = load_verified()
    out = []
    for r in rows:
        labels = [x for x in (r.get("labels") or "").split("/") if x]
        if not labels:
            continue
        ti = int(float(r.get("intensity") or 0))
        kd = kd_of(thread_size.get(r["native_id"].split("-")[0], 0), mx)
        cri = cri_of(si_of(labels, ti), kd)
        out.append({
            "id": r["native_id"], "board": r["board"], "labels": labels,
            "intensity": ti, "cri": cri, "level": level_of(cri),
            "text": r["text"], "evidence": r.get("evidence", ""),
            "author": r.get("author_uid", ""), "time": r.get("created_at", ""),
            "ip": r.get("ip_location", ""), "verified": r["native_id"] in verified,
        })
    out.sort(key=lambda x: -x["cri"])
    json.dump(out, open(f"{OUT_DIR}/risk.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("risk:", len(out))


def export_graph(top_n=60):
    rows = json.load(open(RAW, encoding="utf-8"))
    by_thread = {}
    name = {}
    posts = {}
    for r in rows:
        uid = r.get("author_uid")
        if not uid:
            continue
        name[uid] = r.get("author_name") or uid
        posts[uid] = posts.get(uid, 0) + 1
        by_thread.setdefault(r["tid"], set()).add(uid)

    edges = {}
    for tid, users in by_thread.items():
        users = sorted(users)[:30]
        for a, b in combinations(users, 2):
            k = tuple(sorted((a, b)))
            edges[k] = edges.get(k, 0) + 1

    weight = {}
    for (a, b), w in edges.items():
        weight[a] = weight.get(a, 0) + w
        weight[b] = weight.get(b, 0) + w

    import networkx as nx
    keep = set(sorted(weight, key=lambda u: -weight[u])[:top_n])
    G = nx.Graph()
    for (a, b), w in edges.items():
        if a in keep and b in keep:
            G.add_edge(a, b, weight=w)
    comm = {}
    if G.number_of_nodes():
        for i, c in enumerate(nx.algorithms.community.louvain_communities(G, weight="weight", seed=42)):
            for u in c:
                comm[u] = i
    order = sorted(keep, key=lambda u: (-weight[u], u))
    nodes = [{
        "id": u, "name": "用户" + u[-4:], "posts": posts[u], "value": weight[u],
        "symbolSize": max(9, min(26, 7 + weight[u] ** 0.45 * 1.6)),
        "category": comm.get(u, 0),
    } for u in order]
    links = [{"source": a, "target": b, "value": w}
             for (a, b), w in edges.items() if a in keep and b in keep]
    cats = sorted({n["category"] for n in nodes})
    json.dump({"nodes": nodes, "links": links, "categories": cats},
              open(f"{OUT_DIR}/graph.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("graph:", len(nodes), "nodes", len(links), "links")


def export_funnel():
    data = {
        "db": {"采集": 3014, "候选": 179, "已标注": 165, "命中": 18},
        "hupu": {"采集": 1846, "候选": 133, "已标注": 125, "命中": 18},
    }
    json.dump(data, open(f"{OUT_DIR}/funnel.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("funnel ok")


def export_bundle():
    """把三份 JSON 打成一个 JS，file:// 直接打开也能用（避开 fetch 的 CORS）。"""
    data = {
        "risk": json.load(open(f"{OUT_DIR}/risk.json", encoding="utf-8")),
        "graph": json.load(open(f"{OUT_DIR}/graph.json", encoding="utf-8")),
        "funnel": json.load(open(f"{OUT_DIR}/funnel.json", encoding="utf-8")),
        "alerts": json.load(open(".workbuddy/m01/alerts.json", encoding="utf-8")),
        "queue": json.load(open(".workbuddy/m01/queue.json", encoding="utf-8")),
        "profiles": json.load(open(".workbuddy/m01/profiles.json", encoding="utf-8")),
        "topics": json.load(open(".workbuddy/m05/topics.json", encoding="utf-8")),
        "trend": json.load(open(".workbuddy/m05/trend.json", encoding="utf-8")),
        "clusters": json.load(open(".workbuddy/m01/cluster_explain.json", encoding="utf-8")),
        "events": json.load(open(".workbuddy/m07/events_summary.json", encoding="utf-8")),
        "groups": json.load(open(".workbuddy/m01/groups.json", encoding="utf-8")),
        "language": json.load(open(".workbuddy/m09/language.json", encoding="utf-8")),
        "metrics": json.load(open(".workbuddy/m08/metrics_v1.json", encoding="utf-8")),
        "forecast": json.load(open(".workbuddy/m05/forecast.json", encoding="utf-8")),
        "account_candidates": json.load(open(".workbuddy/m07/account_candidates.json", encoding="utf-8")),
        "political": json.load(open(".workbuddy/m08/political.json", encoding="utf-8")),
        "location": json.load(open(".workbuddy/m09/loc_evidence.json", encoding="utf-8")),
    }
    try:
        g = json.load(open(".workbuddy/m01/graph_hupu.json", encoding="utf-8"))
        data["graphStats"] = {
            "nodes": g.get("nodes"), "edges": g.get("edges"),
            "communities": g.get("community_count"),
            "profiles": len(data["profiles"]),
        }
    except Exception:
        pass
    # 报告文件清单（供离线打开时显示）
    reps = []
    if os.path.isdir("报告"):
        for fn in os.listdir("报告"):
            if fn.lower().endswith(".docx") and not fn.startswith("~$"):
                st = os.stat(os.path.join("报告", fn))
                reps.append({
                    "name": fn, "size_kb": round(st.st_size / 1024, 1),
                    "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
                    "url": "/reports/" + fn,
                })
    reps.sort(key=lambda x: x["mtime"], reverse=True)
    data["reports"] = reps
    with open(f"{OUT_DIR}/bundle.js", "w", encoding="utf-8") as f:
        f.write("window.DATA=" + json.dumps(data, ensure_ascii=False) + ";")
    print("bundle ok", os.path.getsize(f"{OUT_DIR}/bundle.js") // 1024, "KB")


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    export_risk()
    export_graph()
    export_funnel()
    export_bundle()
