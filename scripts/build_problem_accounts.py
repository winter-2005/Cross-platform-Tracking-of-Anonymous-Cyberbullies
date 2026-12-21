"""重点账号汇总（落地到人）：把风险命中、账号画像与人工研判合并成 account 级列表。

输入：大创网页/data/risk.json、.workbuddy/m01/profiles.json、hupu_raw.json、
     queue.json、alerts.json、manual_reviews.json
输出：.workbuddy/m01/problem_accounts.json
字段：uid / name / platform / posts / max_cri / labels 计数 / 命中证据 / IP / 活跃时段 / 高频词 /
     原帖链接 / 画像链接（graph.html?uid=）/ 人工研判结论（confirmed / rejected / pending）
"""

import collections
import json
import os
import time

RISK = "大创网页/data/risk.json"
PROFILES = ".workbuddy/m01/profiles.json"
RAW = ".workbuddy/m01/hupu_raw.json"
QUEUE = ".workbuddy/m01/queue.json"
ALERTS = ".workbuddy/m01/alerts.json"
REVIEWS = ".workbuddy/m01/manual_reviews.json"
LOC = ".workbuddy/m09/loc_evidence.json"
OUT = ".workbuddy/m01/problem_accounts.json"


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def main():
    risk = load(RISK, [])
    profiles = {p["uid"]: p for p in load(PROFILES, []) if p.get("uid")}
    raw = load(RAW, [])
    queue = {q["uid"]: q for q in load(QUEUE, []) if q.get("uid")}
    alerts = {a["uid"]: a for a in load(ALERTS, []) if a.get("uid")}
    reviews = load(REVIEWS, {})
    loc_map = {a["uid"]: a for a in (load(LOC, {}).get("accounts") or []) if a.get("uid")}

    raw_name, raw_ip, raw_tid = {}, collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    raw_count = collections.Counter()
    raw_boards, raw_hours, raw_lens = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), collections.defaultdict(list)
    for r in raw:
        uid = str(r.get("author_uid") or "").strip()
        if not uid:
            continue
        raw_count[uid] += 1
        nm = (r.get("author_name") or "").strip()
        if nm and nm not in ("楼主",) and not nm.startswith("用户") and uid not in raw_name:
            raw_name[uid] = nm
        if r.get("ip_location"):
            raw_ip[uid][r["ip_location"]] += 1
        if r.get("tid"):
            raw_tid[uid][str(r["tid"])] += 1
        if r.get("board"):
            raw_boards[uid][r["board"]] += 1
        ts = str(r.get("created_at") or "")
        if len(ts) >= 13 and ts[10] == " " and ts[11:13].isdigit():
            raw_hours[uid][int(ts[11:13])] += 1
        if (r.get("text") or "").strip():
            raw_lens[uid].append(len(r["text"].strip()))

    acc = {}

    def ensure(uid, name=""):
        a = acc.get(uid)
        if not a:
            p = profiles.get(uid) or {}
            boards = p.get("boards") or (dict(raw_boards[uid]) if raw_boards[uid] else {})
            peak = p.get("peak_hour")
            if peak is None and raw_hours[uid]:
                peak = raw_hours[uid].most_common(1)[0][0]
            avg_len = p.get("avg_len")
            if avg_len is None and raw_lens[uid]:
                avg_len = round(sum(raw_lens[uid]) / len(raw_lens[uid]), 1)
            loc = loc_map.get(uid) or {}
            a = {
                "uid": uid, "platform": "虎扑",
                "name": p.get("name") or ("用户" + uid[-4:]),
                "posts": p.get("posts", raw_count.get(uid, 0)),
                "peak_hour": peak, "avg_len": avg_len,
                "top_words": p.get("top_words") or [],
                "boards": boards,
                "neighbors": p.get("neighbors"),
                "loc": {
                    "province": loc.get("province") or "",
                    "confidence": loc.get("confidence"),
                    "evidence_n": loc.get("evidence_n"),
                    "total_tags": loc.get("total_tags"),
                    "consistent": loc.get("consistent"),
                    "note": loc.get("note") or "",
                },
                "labels": {}, "risk_rows": [], "max_cri": 0.0,
                "verified_count": 0, "hit_count": 0,
                "ip": (raw_ip[uid].most_common(1)[0][0] if raw_ip[uid] else ""),
                "tid": (raw_tid[uid].most_common(1)[0][0] if raw_tid[uid] else ""),
                "graph_url": f"/graph.html?uid={uid}",
            }
            acc[uid] = a
        return a

    for r in risk:
        uid = str(r.get("author") or "").strip()
        if not uid:
            continue
        a = ensure(uid)
        for l in (r.get("labels") or []):
            a["labels"][l] = a["labels"].get(l, 0) + 1
        a["hit_count"] += 1
        cri = float(r.get("cri") or 0)
        a["max_cri"] = max(a["max_cri"], cri)
        if r.get("verified"):
            a["verified_count"] += 1
        if r.get("id") and not a.get("tid"):
            a["tid"] = str(r["id"]).split("-")[0]
        if not a.get("ip") and r.get("ip"):
            a["ip"] = r["ip"]
        a["risk_rows"].append({
            "id": r.get("id"), "labels": r.get("labels") or [], "cri": cri,
            "verified": bool(r.get("verified")), "time": r.get("time") or "",
            "ip": r.get("ip") or "", "board": r.get("board") or "",
            "text": (r.get("text") or "")[:220],
            "evidence": (r.get("evidence") or "")[:160],
        })

    # 待核/预警里出现但风险清单未覆盖的账号也纳入
    for src in (queue, alerts):
        for uid, item in src.items():
            a = ensure(uid, item.get("name") or "")
            a["max_cri"] = max(a["max_cri"], float(item.get("max_cri") or 0))
            if not a.get("labels") and item.get("sample"):
                a["sample_fallback"] = item.get("sample")[:160]

    accounts = []
    for uid, a in acc.items():
        a["risk_rows"].sort(key=lambda x: -x["cri"])
        a["labels"] = dict(sorted(a["labels"].items(), key=lambda kv: -kv[1]))
        a["risk_level"] = "高危" if a["max_cri"] >= 75 else ("中危" if a["max_cri"] >= 45 else "关注")
        a["thread_url"] = f"https://bbs.hupu.com/{a['tid']}.html" if a.get("tid") else ""
        a["sample"] = a["risk_rows"][0]["text"] if a["risk_rows"] else a.get("sample_fallback", "")
        rv = reviews.get(uid) or {}
        a["decision"] = rv.get("decision", "pending")
        a["decision_at"] = rv.get("at", "")
        a["decision_note"] = rv.get("note", "")
        accounts.append(a)

    accounts.sort(key=lambda x: (0 if x["decision"] == "confirmed" else 1,
                                 -x["max_cri"], -x["posts"]))
    summary = {
        "accounts": len(accounts),
        "high": sum(1 for a in accounts if a["risk_level"] == "高危"),
        "confirmed": sum(1 for a in accounts if a["decision"] == "confirmed"),
        "rejected": sum(1 for a in accounts if a["decision"] == "rejected"),
        "pending": sum(1 for a in accounts if a["decision"] == "pending"),
    }
    out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "summary": summary,
        "note": "账号级汇总：max_cri / labels 来自大模型命中（精确率约 50%），"
                "decision=confirmed/rejected 才是人工研判结论；不提供真实身份还原，uid 为平台公开账号 ID。",
        "accounts": accounts,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"problem_accounts: 账号 {summary['accounts']} | 高危 {summary['high']} | "
          f"已确认 {summary['confirmed']} / 已排除 {summary['rejected']} / 待研判 {summary['pending']}")
    for a in accounts[:6]:
        print(f"  {a['name']:<10} max_cri {a['max_cri']:>5} {a['labels']} {a['decision']:<9} {a['thread_url']}")


if __name__ == "__main__":
    main()
