"""M5 舆情引擎 v2：话题热度榜、五分量专业指数、话题风险、动态阈值预警。

按规划 §7.1–7.5：
    HI = 100 × Σ(w_i × pct(x_i))，分位归一；五分量：
        规模 0.25 · 参与度 0.25 · 增速 0.25 · 扩散度 0.15 · 互动强度 0.10
    防刷：同一作者 10 分钟内回复 >5 条时该窗口只计 1 条。
    话题：虎扑原生 tid 为主；微博按检索词归组；`topic_aliases.json` 提供跨平台别名归并。
    Risk = 0.5×max(单条 CRI) + 0.3×P90 + 0.2×HI（复用 risk.topic_risk，CRI 已接 PageRank PR）。
    预警：动态阈值优先历史 HI P95（hi_history.jsonl），样本不足回退截面 P95。
    榜单：实时 / 日榜（单日批次=当日汇总）/ 上升 / 平台（虎扑·微博）。

数据：`.workbuddy/m01/hupu_raw.json` + `.workbuddy/m01/weibo_raw.json`
"""

import argparse
import collections
import csv
import json
import os
import re
from datetime import datetime
from urllib.parse import quote

from risk import risk_hupu, topic_risk

RAW = ".workbuddy/m01/hupu_raw.json"
WEIBO = ".workbuddy/m01/weibo_raw.json"
TIEBA = ".workbuddy/m01/tieba_raw.json"
LABELS = ".workbuddy/m01/hupu_labels_all.csv"
OUT = ".workbuddy/m05/topics.json"
HISTORY = ".workbuddy/m05/hi_history.jsonl"
ALIAS = ".workbuddy/m05/topic_aliases.json"

WEIGHTS = {"R2": 1.0, "R1": 0.9, "R5": 0.85, "R3": 0.8, "R4": 0.75}
HI_WEIGHTS = {"scale": 0.25, "participation": 0.25, "growth": 0.25,
              "spread": 0.15, "interaction": 0.10}
WEIGHTS_VERSION = "hi-v2-5comp-2026-12-15"

DEFAULT_ALIASES = {
    "groups": [
        {"canonical": "韦德儿子事件", "keywords": ["韦德儿子", "韦德儿子 逮捕"]},
        {"canonical": "曼城球迷事件", "keywords": ["曼城 球迷"]},
        {"canonical": "詹姆斯肘击", "keywords": ["詹姆斯 肘击"]},
    ]
}


def clean_title(t):
    t = re.sub(r"\s*-\s*虎扑社区\s*$", "", t or "")
    for _ in range(2):
        t = re.sub(r"\s*-\s*[\u4e00-\u9fa5A-Za-z]{2,8}\s*$", "", t)
    return t.strip() or "未命名话题"


def parse(ts):
    """兼容虎扑 'YYYY-MM-DD HH:MM:SS' 与微博 'Tue Dec 08 12:13:04 +0800 2026'。"""
    if not ts:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%a %b %d %H:%M:%S %z %Y", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(ts, fmt)
            return dt.replace(tzinfo=None)
        except Exception:
            continue
    return None


def pct_rank(vals):
    n = len(vals)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: vals[i])
    out = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        p = ((i + j) / 2.0) / (n - 1) if n > 1 else 0.0
        for k in range(i, j + 1):
            out[order[k]] = p
        i = j + 1
    return out


def effective_replies(rs):
    buckets = collections.defaultdict(list)
    for r in rs:
        t = parse(r.get("created_at"))
        uid = r.get("author_uid") or ("_" + str(r.get("native_id", "")))
        key = (uid, t.strftime("%Y-%m-%d %H") + str(t.minute // 10) if t else "")
        buckets[key].append(r)
    eff = 0
    for items in buckets.values():
        eff += 1 if len(items) > 5 else len(items)
    return eff, len(rs) - eff


def load_aliases():
    if not os.path.exists(ALIAS):
        os.makedirs(os.path.dirname(ALIAS), exist_ok=True)
        json.dump(DEFAULT_ALIASES, open(ALIAS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return DEFAULT_ALIASES["groups"]
    try:
        return json.load(open(ALIAS, encoding="utf-8")).get("groups", [])
    except Exception:
        return DEFAULT_ALIASES["groups"]


def match_alias(text, groups):
    norm = re.sub(r"\s+", "", text or "")
    for g in groups:
        for kw in g.get("keywords", []):
            if re.sub(r"\s+", "", kw) and re.sub(r"\s+", "", kw) in norm:
                return g["canonical"]
    return None


def load_history():
    vals = []
    if os.path.exists(HISTORY):
        for line in open(HISTORY, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                vals.extend(json.loads(line).get("hi_values") or [])
            except Exception:
                pass
    return vals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()

    hupu_rows = json.load(open(RAW, encoding="utf-8"))
    weibo_rows = json.load(open(WEIBO, encoding="utf-8")) if os.path.exists(WEIBO) else []
    tieba_rows = json.load(open(TIEBA, encoding="utf-8")) if os.path.exists(TIEBA) else []
    aliases = load_aliases()

    labels = {}
    for r in csv.DictReader(open(LABELS, encoding="utf-8-sig")):
        if r.get("labels"):
            labels[r["native_id"]] = r["labels"].split("/")

    # 单条 CRI（已含 PR），按 native_id 映射，合并话题也能取到
    cri_by_id = {x["id"]: x["cri"] for x in risk_hupu(LABELS)}

    # 分组：虎扑按 tid（命中别名则归并）· 微博按 query（命中别名则归并）
    groups = collections.defaultdict(lambda: {
        "rows": [], "platforms": set(), "boards": set(),
        "alias": None, "hupu_title": "", "hupu_tid": "", "weibo_q": "", "tieba_title": "", "tieba_tid": "",
    })
    for r in hupu_rows:
        al = match_alias(r.get("title"), aliases)
        key = f"alias:{al}" if al else str(r["tid"])
        g = groups[key]
        g["rows"].append(("hupu", r))
        g["platforms"].add("虎扑")
        g["boards"].add(r.get("board") or "")
        if al:
            g["alias"] = al
            if not g["hupu_tid"] and r.get("tid"):
                g["hupu_tid"] = str(r.get("tid"))
        elif not g["hupu_title"]:
            g["hupu_title"] = r.get("title") or ""
    for r in weibo_rows:
        q = r.get("query") or ""
        al = match_alias(q, aliases)
        key = f"alias:{al}" if al else f"weibo:{q}"
        g = groups[key]
        g["rows"].append(("weibo", r))
        g["platforms"].add("微博")
        g["boards"].add("微博")
        if al:
            g["alias"] = al
        elif not g["weibo_q"]:
            g["weibo_q"] = q
    for r in tieba_rows:
        al = match_alias(r.get("title"), aliases)
        key = f"alias:{al}" if al else f"tieba:{r.get('tid')}"
        g = groups[key]
        g["rows"].append(("tieba", r))
        g["platforms"].add("贴吧")
        g["boards"].add(r.get("board") or "贴吧")
        if al:
            g["alias"] = al
        else:
            if not g["tieba_title"]:
                g["tieba_title"] = r.get("title") or ""
                g["tieba_tid"] = str(r.get("tid") or "")

    all_times = [parse(r.get("created_at")) for r in hupu_rows + weibo_rows + tieba_rows]
    all_times = [t for t in all_times if t]
    if not all_times:
        print("无有效时间，退出")
        return
    now = max(all_times)

    topics = []
    for key, g in groups.items():
        entries = g["rows"]
        if not entries:
            continue
        rs = [r for _, r in entries]
        times = sorted(t for t in (parse(r.get("created_at")) for r in rs) if t)
        if not times:
            continue
        authors = collections.Counter(r.get("author_uid") for r in rs if r.get("author_uid"))
        n = len(rs)
        eff, trimmed = effective_replies(rs)
        first, last = times[0], times[-1]

        risky = []
        cris = []
        for r in rs:
            nid = r.get("native_id")
            ls = labels.get(nid)
            if ls:
                risky.append(max(WEIGHTS.get(l, 0.7) for l in ls))
            if nid in cri_by_id:
                cris.append(cri_by_id[nid])
        risk_share = len(risky) / max(1, n)

        hourly = collections.Counter(t.strftime("%Y-%m-%d %H") for t in times)
        hours = sorted(hourly)
        spark = [hourly[k] for k in hours[-12:]]

        stage, slope = "已沉淀", 0.0
        if len(times) >= 6 and (last - first).total_seconds() >= 3600:
            recent = sum(1 for t in times if (last - t).total_seconds() <= 6 * 3600)
            prev = sum(1 for t in times if 6 * 3600 < (last - t).total_seconds() <= 12 * 3600)
            slope = (recent - prev) / max(1, prev + 1)
            if recent > prev and recent >= 3:
                stage = "升温"
            elif recent == 0:
                stage = "已沉淀"
            elif recent >= prev:
                stage = "平稳"
            else:
                stage = "回落"

        r1 = sum(1 for t in times if 0 <= (now - t).total_seconds() <= 3600)
        p1 = sum(1 for t in times if 3600 < (now - t).total_seconds() <= 7200)
        growth_raw = r1 / max(1, p1) if (r1 or p1) else 0.0
        spread_raw = float(len({b for b in g["boards"] if b}) + len(g["platforms"]))

        if g["alias"]:
            title = g["alias"]
        elif g["hupu_title"]:
            title = clean_title(g["hupu_title"])
        elif g["weibo_q"]:
            title = f"微博·{g['weibo_q']}"
        elif g["tieba_title"]:
            title = clean_title(g["tieba_title"])
        else:
            title = "话题"
        boards = [b for b in g["boards"] if b]
        platforms = sorted(g["platforms"])

        topics.append({
            "tid": key,
            "title": title,
            "board": "跨平台" if len(platforms) > 1 else (boards[0] if boards else ""),
            "platforms": platforms,
            "merged": key.startswith("alias:"),
            "hupu_tid": g.get("hupu_tid", ""),
            "replies": n,
            "eff_replies": eff,
            "spam_trimmed": trimmed,
            "authors": len(authors),
            "first": first.strftime("%Y-%m-%d %H:%M"),
            "last": last.strftime("%Y-%m-%d %H:%M"),
            "risk_replies": len(risky),
            "risk_share": round(risk_share, 3),
            "spark": spark,
            "stage": stage,
            "slope": round(slope, 2),
            "_cris": cris,
            "_raw": {
                "scale": float(eff),
                "participation": float(len(authors)),
                "growth": round(growth_raw, 3),
                "spread": spread_raw,
                "interaction": round(n / max(1, len(authors)), 3),
            },
        })

    comp_keys = list(HI_WEIGHTS.keys())
    norms = {k: pct_rank([t["_raw"][k] for t in topics]) for k in comp_keys}
    for i, t in enumerate(topics):
        t["norm"] = {k: round(norms[k][i] * 100, 1) for k in comp_keys}
        t["HI"] = round(100 * sum(HI_WEIGHTS[k] * norms[k][i] for k in comp_keys), 1)
        t["AI"] = round(min(100, t["risk_share"] * 500), 1)
        t["BI"] = round(t["authors"] / max(1, t["replies"]) * 100, 1)
        # HHI 需要每个作者次数，按行重算
        # 从 group 中重新取（避免额外存大数组）
        t["CI"] = 0.0
        age_h = max(0, (now - datetime.strptime(t["last"], "%Y-%m-%d %H:%M")).total_seconds() / 3600)
        t["FR"] = round(max(0.0, 100 - age_h / 24 * 100), 1)
        t["risk_max"] = round(max(t["_cris"]), 1) if t["_cris"] else 0.0
        s = sorted(t["_cris"])
        t["risk_p90"] = round(s[max(0, int(len(s) * 0.9) - 1)], 1) if s else 0.0
        t["risk_topic"] = topic_risk(t["_cris"], t["HI"])

    # R5 集中度：用每个分组的作者计数重算（groups 顺序与 topics 对齐）
    for t, (key, g) in zip(topics, groups.items()):
        cnt = collections.Counter(r.get("author_uid") for _, r in g["rows"] if r.get("author_uid"))
        total = sum(cnt.values()) or 1
        t["CI"] = round(sum((v / total) ** 2 for v in cnt.values()) * 100, 1)

    topics.sort(key=lambda x: (-x["HI"], x["tid"]))
    for t in topics:
        t.pop("_cris", None)

    # 动态阈值
    hist = load_history()
    cur = sorted(t["HI"] for t in topics)
    cross_p95 = cur[min(len(cur) - 1, max(0, int(round(len(cur) * 0.95)) - 1))] if cur else 0
    if len(hist) >= 20:
        hs = sorted(hist)
        hi_th, basis = hs[min(len(hs) - 1, int(round(len(hs) * 0.95)) - 1)], "history_p95"
    else:
        hi_th, basis = cross_p95, "cross_section_p95_fallback"

    alerts = []
    for t in topics:
        risk, up = t["risk_topic"], (t["slope"] > 0 or t["_raw"]["growth"] > 1)
        if risk >= 75 and up and t["HI"] >= hi_th:
            level = "红"
        elif risk >= 60 and up:
            level = "橙"
        elif risk >= 45:
            level = "黄"
        else:
            continue
        alerts.append({
            "tid": t["tid"], "title": t["title"], "level": level,
            "risk_topic": t["risk_topic"], "HI": t["HI"], "AI": t["AI"],
            "stage": t["stage"], "growth": t["_raw"]["growth"],
            "reason": f"话题风险 {t['risk_topic']}（最高 {t['risk_max']} · P90 {t['risk_p90']}）"
                      f" · HI {t['HI']} · 增速 {t['_raw']['growth']} · {t['stage']}",
        })
    alerts.sort(key=lambda x: -x["risk_topic"])
    alerts = alerts[:8]

    # 榜单
    def by_platform(name):
        xs = [t for t in topics if name in (t.get("platforms") or [])]
        return [t["tid"] for t in sorted(xs, key=lambda x: -x["HI"])[:10]]

    platform_lb = {}
    for p in ("虎扑", "微博", "贴吧"):
        ids = by_platform(p)
        if ids:
            platform_lb[p] = ids

    leaderboards = {
        "realtime": [t["tid"] for t in sorted(topics, key=lambda x: -x["HI"])[:15]],
        "daily": [t["tid"] for t in sorted(topics, key=lambda x: -x["HI"])[:15]],
        "daily_note": "当前批次仅单日数据，日榜=当日汇总，非多日日均",
        "rising": [t["tid"] for t in sorted(topics, key=lambda x: (-x["_raw"]["growth"], -x["slope"]))[:10]],
        "platform": platform_lb,
        "cold_start": {"rising_available": len(hist) >= 20,
                       "note": "上升榜在历史基线不足时只代表相对增速，不代表持续上升"},
        "alias_groups": len([g for g in aliases if any(k.startswith("alias:") for k in groups)]),
    }

    for t in topics:
        t["raw"] = t.pop("_raw")
        tid = str(t.get("tid") or "")
        if tid.startswith("alias:"):
            if t.get("hupu_tid"):
                t["url"] = f"https://bbs.hupu.com/{t['hupu_tid']}.html"
                t["source"] = "虎扑原帖（跨平台话题）"
            elif "微博" in (t.get("platforms") or []):
                t["url"] = "https://m.weibo.cn/search?containerid=100103type%3D1%26q%3D" + quote(t["title"])
                t["source"] = "跨平台话题 · 微博搜索"
            elif "贴吧" in (t.get("platforms") or []):
                t["url"] = "https://tieba.baidu.com/f/search/res?ie=utf-8&qw=" + quote(t["title"])
                t["source"] = "跨平台话题 · 贴吧搜索"
            else:
                t["url"] = "https://bbs.hupu.com/search?q=" + quote(t["title"])
                t["source"] = "跨平台话题 · 虎扑搜索"
        elif tid.startswith("weibo:"):
            t["url"] = "https://m.weibo.cn/search?containerid=100103type%3D1%26q%3D" + quote(tid.split(":", 1)[1].strip())
            t["source"] = "微博搜索"
        elif tid.startswith("tieba:"):
            t["url"] = "https://tieba.baidu.com/p/" + tid.split(":", 1)[1].strip()
            t["source"] = "贴吧原帖"
        elif tid.isdigit():
            t["url"] = f"https://bbs.hupu.com/{tid}.html"
            t["source"] = "虎扑原帖"
        else:
            t["url"] = ""
            t["source"] = ""

    out = {
        "weights": {"HI": HI_WEIGHTS, "risk": {"max": 0.5, "p90": 0.3, "hi": 0.2}},
        "weights_version": WEIGHTS_VERSION,
        "threshold": {"hi_p95": hi_th, "basis": basis, "history_samples": len(hist)},
        "topics": topics,
        "alerts": alerts,
        "leaderboards": leaderboards,
        "generated_from": len(hupu_rows) + len(weibo_rows) + len(tieba_rows),
        "topic_merge": {"alias_groups": len(aliases), "merged_topics": sum(1 for t in topics if t["merged"])},
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(HISTORY, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": now.strftime("%Y-%m-%d %H:%M:%S"),
                            "weights_version": WEIGHTS_VERSION,
                            "hi_values": [t["HI"] for t in topics]}, ensure_ascii=False) + "\n")

    print(f"话题 {len(topics)}（合并 {out['topic_merge']['merged_topics']}）| 回复 {out['generated_from']} | 预警 {len(alerts)} | 阈值 {hi_th:.1f} ({basis})")
    print(f"{'HI':>5} {'风险':>5} {'回复':>4} {'平台':<6} 标题")
    for t in topics[:args.top]:
        print(f"{t['HI']:>5.1f} {t['risk_topic']:>5.1f} {t['replies']:>4} {'+'.join(t['platforms']):<6} {t['title'][:32]}")
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
