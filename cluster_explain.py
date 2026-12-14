"""M10 簇解释：给每个社区生成"为什么这群人在一起"的证据。

证据只用已有数据：共同出现的帖子、板块、活跃时间窗、高频词、簇内命中。
不推断现实关系，不给人定性。

输出：.workbuddy/m01/cluster_explain.json
"""

import collections
import csv
import json
import os

import jieba
import networkx as nx

from topic_engine import clean_title

RAW = ".workbuddy/m01/hupu_raw.json"
LABELS = ".workbuddy/m01/hupu_labels_all.csv"
OUT = ".workbuddy/m01/cluster_explain.json"
MIN_SIZE = 5


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    hits = {}
    for r in csv.DictReader(open(LABELS, encoding="utf-8-sig")):
        if r.get("labels"):
            hits[r["native_id"]] = r["labels"]

    # 建图
    G = nx.Graph()
    by_thread = collections.defaultdict(set)
    for r in rows:
        uid = r.get("author_uid")
        if uid:
            by_thread[r["tid"]].add(uid)
    for users in by_thread.values():
        us = list(users)[:30]
        for i in range(len(us)):
            for j in range(i + 1, len(us)):
                a, b = us[i], us[j]
                if G.has_edge(a, b):
                    G[a][b]["weight"] += 1
                else:
                    G.add_edge(a, b, weight=1)

    comms = [c for c in nx.algorithms.community.louvain_communities(G, weight="weight", seed=42)
             if len(c) >= MIN_SIZE]
    comms.sort(key=len, reverse=True)

    by_uid = collections.defaultdict(list)
    for r in rows:
        if r.get("author_uid"):
            by_uid[r["author_uid"]].append(r)

    clusters = []
    for idx, members in enumerate(comms[:12]):
        ms = set(members)
        recs = [r for u in ms for r in by_uid.get(u, [])]
        threads = collections.Counter(r["tid"] for r in recs)
        boards = collections.Counter(r.get("board", "") for r in recs)
        times = [r.get("created_at") for r in recs if r.get("created_at")]
        words = collections.Counter(
            w for r in recs for w in jieba.lcut(r.get("text", ""))
            if len(w) >= 2 and not w.isdigit()
        )
        cluster_hits = [(r["native_id"], hits[r["native_id"]]) for r in recs if r["native_id"] in hits]

        top_threads = threads.most_common(3)
        title_of = {}
        for r in recs:
            title_of.setdefault(r["tid"], clean_title(r.get("title", "")))
        window = f"{min(times)[:16]} ~ {max(times)[:16]}" if times else "—"
        desc = (f"{len(ms)} 人在 {len(threads)} 个帖子中共同出现，主要围绕 "
                f"「{title_of.get(top_threads[0][0], '')[:32]}」" if top_threads else f"{len(ms)} 人")
        if boards:
            desc += f"，集中在 {boards.most_common(1)[0][0]}"
        if times:
            desc += f"，活跃于 {window}"
        if cluster_hits:
            desc += f"，簇内命中 {len(cluster_hits)} 条"

        clusters.append({
            "cluster": f"簇{idx}",
            "size": len(ms),
            "posts": len(threads),
            "boards": dict(boards),
            "window": window,
            "top_threads": [{"tid": t, "title": title_of.get(t, "")[:50], "members": n}
                            for t, n in top_threads],
            "top_words": [w for w, _ in words.most_common(8)],
            "hits": len(cluster_hits),
            "hit_examples": [{"id": i, "labels": l} for i, l in cluster_hits[:3]],
            "desc": desc,
            "members": [{"uid": u, "posts": len(by_uid.get(u, []))}
                        for u in sorted(ms, key=lambda x: -len(by_uid.get(x, [])))[:8]],
        })

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"clusters": clusters, "total_communities": len(comms),
               "note": "结构解释，不代表现实中的团伙或组织"},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"社区 {len(comms)} 个（≥{MIN_SIZE} 人），输出前 {len(clusters)} 个")
    for c in clusters[:5]:
        print(f"  {c['cluster']} {c['size']}人/{c['posts']}帖 命中{c['hits']} | {c['desc'][:70]}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
