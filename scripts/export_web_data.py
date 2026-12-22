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
from risk import si_of, kd_of, cri_of, level_of, load_pr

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
    pr_map = load_pr()
    out = []
    for r in rows:
        labels = [x for x in (r.get("labels") or "").split("/") if x]
        if not labels:
            continue
        ti = int(float(r.get("intensity") or 0))
        kd = kd_of(thread_size.get(r["native_id"].split("-")[0], 0), mx)
        pr = pr_map.get(r.get("author_uid", ""), 0.0)
        cri = cri_of(si_of(labels, ti), kd, pr)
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


def export_graph(top_n=60, filename="graph.json"):
    rows = json.load(open(RAW, encoding="utf-8"))
    by_thread = {}
    name_votes = {}
    posts = {}
    first_of = {}
    thread_first = {}
    for r in rows:
        uid = r.get("author_uid")
        if not uid:
            continue
        nm = (r.get("author_name") or "").strip()
        if nm and nm != "楼主":
            name_votes.setdefault(uid, {})
            name_votes[uid][nm] = name_votes[uid].get(nm, 0) + 1
        posts[uid] = posts.get(uid, 0) + 1
        by_thread.setdefault(r["tid"], set()).add(uid)
        t = r.get("created_at") or ""
        if t:
            if uid not in first_of or t < first_of[uid]:
                first_of[uid] = t
            k2 = (r["tid"], uid)
            if k2 not in thread_first or t < thread_first[k2]:
                thread_first[k2] = t

    edges = {}
    edge_first = {}
    for tid, users in by_thread.items():
        users = sorted(users)[:30]
        for a, b in combinations(users, 2):
            k = tuple(sorted((a, b)))
            edges[k] = edges.get(k, 0) + 1
            et = max(thread_first.get((tid, a), ""), thread_first.get((tid, b), ""))
            if et and (k not in edge_first or et < edge_first[k]):
                edge_first[k] = et

    weight = {}
    for (a, b), w in edges.items():
        weight[a] = weight.get(a, 0) + w
        weight[b] = weight.get(b, 0) + w

    import networkx as nx
    name = {u: (max(name_votes.get(u, {}).items(), key=lambda kv: kv[1])[0] if name_votes.get(u) else u) for u in posts}
    try:
        proba = json.load(open(".workbuddy/m01/problem_accounts.json", encoding="utf-8"))
        focus_uids = {str(a.get("uid")) for a in (proba.get("accounts") or []) + (proba.get("resolved") or []) if a.get("uid")}
    except Exception:
        focus_uids = set()
    ranked = sorted(weight, key=lambda u: -weight[u])
    keep = set(ranked[:top_n])
    must = [u for u in focus_uids if u in posts]     # 重点账号必须出现在 60/300 视图里
    for u in must:
        keep.add(u)
    if len(keep) > top_n:
        removable = [u for u in ranked if u in keep and u not in must]
        keep -= set(removable[:len(keep) - top_n])
    G = nx.Graph()
    for u in keep:
        G.add_node(u)
    for (a, b), w in edges.items():
        if a in keep and b in keep:
            G.add_edge(a, b, weight=w)
    comm = {}
    if G.number_of_nodes():
        for i, c in enumerate(nx.algorithms.community.louvain_communities(G, weight="weight", seed=42)):
            for u in c:
                comm[u] = i

    # ---- 时间轴（F11 回放）：按首现时间分桶。批次当天按小时，更早的按天 ----
    order = sorted(keep, key=lambda u: (-weight.get(u, 0), u))
    max_date = max(first_of.values())[:10] if first_of else ""

    def bucket(t):
        if not t:
            return "未知"
        return t[:13] if t[:10] == max_date else t[:10]

    n_bucket = {u: bucket(first_of.get(u, "")) for u in keep}
    l_bucket = {}
    for (a, b), w in edges.items():
        if a in keep and b in keep:
            et = edge_first.get((a, b)) or max(first_of.get(a, ""), first_of.get(b, ""))
            l_bucket[(a, b)] = bucket(et)
    labels = sorted(set(n_bucket.values()) | set(l_bucket.values()))
    idx = {b: i for i, b in enumerate(labels)}
    node_step = {u: idx[n_bucket[u]] for u in keep}
    link_step = {k: max(idx[l_bucket[k]], node_step[k[0]], node_step[k[1]]) for k in l_bucket}
    steps = []
    for i, lab in enumerate(labels):
        steps.append({
            "label": lab,
            "nodes": sum(1 for u in keep if node_step[u] <= i),
            "edges": sum(1 for k in l_bucket if link_step[k] <= i),
        })

    nodes = [{
        "id": u, "name": name.get(u, u), "posts": posts[u], "value": weight.get(u, 0),
        "symbolSize": max(9, min(26, 7 + (weight.get(u, 0) or 0.6) ** 0.45 * 1.6)),
        "is_focus": u in focus_uids,
        "category": comm.get(u, 0), "step": node_step[u],
    } for u in order]
    links = [{"source": a, "target": b, "value": w, "step": link_step[(a, b)]}
             for (a, b), w in edges.items() if a in keep and b in keep]
    cats = sorted({n["category"] for n in nodes})
    json.dump({"nodes": nodes, "links": links, "categories": cats,
               "timeline": {"steps": steps, "max_date": max_date}},
              open(f"{OUT_DIR}/{filename}", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("graph:", len(nodes), "nodes", len(links), "links | 重点账号已纳入", len(must), "| 时间轴", len(steps), "步 |", filename)
    for st in steps:
        print("   ", st["label"], st["nodes"], "节点", st["edges"], "边")


def export_funnel():
    """漏斗按当前真实数据动态计算（旧库 3014 为历史对照基线，固定）。"""
    try:
        hupu_n = len(json.load(open(RAW, encoding="utf-8")))
    except Exception:
        hupu_n = 0
    cand = 0
    try:
        rec = json.load(open(".workbuddy/m01/hupu_recall.json", encoding="utf-8"))
        cand = sum(1 for r in rec if r.get("candidate"))
    except Exception:
        pass
    labeled = hits = 0
    try:
        for r in csv.DictReader(open(".workbuddy/m01/hupu_labels_all.csv", encoding="utf-8-sig")):
            if r.get("role") or r.get("labels"):
                labeled += 1
            if r.get("labels"):
                hits += 1
    except Exception:
        pass
    data = {
        "db": {"采集": 3014, "候选": 179, "已标注": 165, "命中": 18},
        "hupu": {"采集": hupu_n, "候选": cand, "已标注": labeled, "命中": hits},
    }
    json.dump(data, open(f"{OUT_DIR}/funnel.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"funnel ok（虎扑 采集 {hupu_n} / 候选 {cand} / 已标注 {labeled} / 命中 {hits}）")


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
    for key, path, default in (
        ("problem_accounts", ".workbuddy/m01/problem_accounts.json", {"summary": {}, "accounts": []}),
        ("reviews", ".workbuddy/m01/manual_reviews.json", {}),
    ):
        try:
            data[key] = json.load(open(path, encoding="utf-8"))
        except Exception:
            data[key] = default
    try:
        h = len(json.load(open(".workbuddy/m01/hupu_raw.json", encoding="utf-8")))
        w = len(json.load(open(".workbuddy/m01/weibo_raw.json", encoding="utf-8")))
        t = len(json.load(open(".workbuddy/m01/tieba_raw.json", encoding="utf-8")))
        data["today"] = {"hupu": h, "weibo": w, "tieba": t, "total": h + w + t,
                         "updated_at": time.strftime("%Y-%m-%d %H:%M")}
    except Exception:
        pass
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
    export_graph(300, "graph_300.json")
    export_funnel()
    export_bundle()
