"""账号画像与预警分级（M9/M10，只用现有虎扑数据）。

画像：发帖数、板块分布、活跃时段、平均长度、高频词、互动邻居、命中情况。
预警：按"命中次数 + 最高 CRI + 传播热度"分三级，给出理由。

输出：.workbuddy/m01/profiles.json、alerts.json
"""

import collections
import csv
import json
import os
import re
import sys

import jieba

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from risk import si_of, kd_of, cri_of

RAW = ".workbuddy/m01/hupu_raw.json"
LABELS = ".workbuddy/m01/hupu_labels_all.csv"
OUT_DIR = ".workbuddy/m01"

STOP = set("的 了 是 我 你 他 她 它 们 这 那 就 都 也 还 在 有 不 人 说 一个 什么 自己 没 很 吧 啊 呢".split())


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    gold = set()
    try:
        gold = {x["native_id"] for x in json.load(open(".workbuddy/m01/hupu_gold_seed.json", encoding="utf-8"))}
    except Exception:
        pass
    labels = {r["native_id"]: r for r in csv.DictReader(open(LABELS, encoding="utf-8-sig"))}

    # 原始公开昵称（按 uid 取出现最多的非空作者名）
    name_votes = collections.defaultdict(collections.Counter)
    thread_title = {}
    for r in rows:
        uid0 = r.get("author_uid") or ""
        nm = (r.get("author_name") or "").strip()
        if uid0 and nm and nm != "楼主":
            name_votes[uid0][nm] += 1
        if r.get("tid") and r.get("title") and r["tid"] not in thread_title:
            thread_title[r["tid"]] = r["title"]

    # 帖子热度：同帖回复数
    thread_size = collections.Counter(r["tid"] for r in rows)
    mx = max(thread_size.values()) or 1

    prof = collections.defaultdict(lambda: {
        "posts": 0, "boards": collections.Counter(), "hours": collections.Counter(),
        "length": [], "words": collections.Counter(), "threads": set(),
        "times": [], "hits": [], "max_cri": 0.0, "labels": collections.Counter(),
    })

    for r in rows:
        uid = r.get("author_uid") or ""
        if not uid:
            continue
        p = prof[uid]
        p["posts"] += 1
        p["boards"][r.get("board", "")] += 1
        p["threads"].add(r["tid"])
        ts = r.get("created_at") or ""
        if len(ts) >= 13:
            p["times"].append(ts)
            try:
                p["hours"][int(ts[11:13])] += 1
            except ValueError:
                pass
        p["length"].append(len(r["text"]))
        for w in jieba.lcut(r["text"]):
            w = w.strip()
            if len(w) >= 2 and w not in STOP and not re.fullmatch(r"[\d\W]+", w):
                p["words"][w] += 1
        lab = labels.get(r["native_id"])
        if lab and lab.get("labels"):
            ls = lab["labels"].split("/")
            ti = int(float(lab.get("intensity") or 0))
            kd = kd_of(thread_size[r["tid"]], mx)
            c = cri_of(si_of(ls, ti), kd)
            p["hits"].append({"id": r["native_id"], "labels": ls, "cri": c,
                              "verified": r["native_id"] in gold, "text": r["text"][:120],
                              "time": r.get("created_at") or "", "floor": r.get("floor"),
                              "tid": r.get("tid") or "", "board": r.get("board") or "",
                              "thread_title": thread_title.get(r.get("tid"), "")})
            p["max_cri"] = max(p["max_cri"], c)
            for l in ls:
                p["labels"][l] += 1

    # 互动邻居（同帖共现次数）
    neighbors = collections.defaultdict(collections.Counter)
    by_thread = collections.defaultdict(set)
    for r in rows:
        if r.get("author_uid"):
            by_thread[r["tid"]].add(r["author_uid"])
    for users in by_thread.values():
        us = list(users)[:30]
        for a in us:
            for b in us:
                if a != b:
                    neighbors[a][b] += 1

    profiles = []
    for uid, p in prof.items():
        peak = p["hours"].most_common(1)[0][0] if p["hours"] else None
        real_name = name_votes[uid].most_common(1)[0][0] if name_votes[uid] else ("用户" + uid[-4:])
        profiles.append({
            "uid": uid,
            "name": real_name,
            "posts": p["posts"],
            "threads": len(p["threads"]),
            "boards": dict(p["boards"]),
            "peak_hour": peak,
            "avg_len": round(sum(p["length"]) / len(p["length"]), 1),
            "top_words": [w for w, _ in p["words"].most_common(8)],
            "neighbors": len(neighbors[uid]),
            "hit_count": len(p["hits"]),
            "verified_count": sum(1 for h in p["hits"] if h["verified"]),
            "max_cri": round(p["max_cri"], 1),
            "labels": dict(p["labels"]),
            "hits": sorted(p["hits"], key=lambda x: -x["cri"])[:5],
        })
    profiles.sort(key=lambda x: (-x["hit_count"], -x["max_cri"], -x["posts"]))

    # 预警
    alerts, queue = [], []
    for x in profiles:
        vh = [h for h in x["hits"] if h["verified"]]
        uh = [h for h in x["hits"] if not h["verified"]]
        if uh:
            queue.append({"uid": x["uid"], "name": x["name"],
                          "count": len(uh), "max_cri": max(h["cri"] for h in uh),
                          "sample": uh[0]["text"], "boards": x["boards"]})
        if not vh:
            continue
        vmax = max(h["cri"] for h in vh)
        reasons, level = [], None
        if len(vh) >= 2 and vmax >= 75:
            level = "红"; reasons.append(f"已核命中 {len(vh)} 条，最高 {vmax}")
        elif vmax >= 75:
            level = "橙"; reasons.append(f"已核单条风险 {vmax}")
        elif len(vh) >= 2:
            level = "橙"; reasons.append(f"已核多次命中（{len(vh)} 条）")
        elif vmax >= 45:
            level = "黄"; reasons.append(f"已核单条风险 {vmax}")
        if level:
            alerts.append({"uid": x["uid"], "name": x["name"], "level": level,
                           "reasons": reasons, "hit_count": len(vh),
                           "max_cri": vmax, "boards": x["boards"],
                           "sample": vh[0]["text"]})

    order = {"红": 0, "橙": 1, "黄": 2}
    alerts.sort(key=lambda a: (order[a["level"]], -a["max_cri"]))

    json.dump(profiles, open(f"{OUT_DIR}/profiles.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump(alerts, open(f"{OUT_DIR}/alerts.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    queue.sort(key=lambda q: -q["max_cri"])
    json.dump(queue, open(f"{OUT_DIR}/queue.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    print(f"账号画像 {len(profiles)} 个（覆盖全部出现账号）")
    print(f"预警（仅已核）{len(alerts)} 条 | 分布: {collections.Counter(a['level'] for a in alerts)}")
    print(f"待核队列 {len(queue)} 条")
    for a in alerts[:6]:
        print(f"  [{a['level']}] {a['name']} 命中{a['hit_count']} 最高{a['max_cri']} | {a['sample'][:40]}")
    top = profiles[0]
    print(f"\n画像示例: {top['name']} 发帖{top['posts']} 板块{list(top['boards'])[:3]} "
          f"高峰{top['peak_hour']}时 均长{top['avg_len']} 邻居{top['neighbors']}")


if __name__ == "__main__":
    main()
