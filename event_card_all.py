"""汇总三个事件的对照结果，供接口与前端消费。"""

import collections
import glob
import json
import os

WADE = ".workbuddy/m07/event_wade.json"
DIR = ".workbuddy/m07/events"
OUT = ".workbuddy/m07/events_summary.json"


MAP = {
    "韦德儿子被逮捕": ("韦德", "韦德儿子"),
    "詹姆斯肘击": ("詹姆斯", "詹姆斯 肘击"),
    "曼城球迷": ("曼城", "曼城 球迷"),
}


def expected(name):
    kw, q = MAP.get(name, ("", ""))
    h = sum(1 for r in json.load(open(".workbuddy/m01/hupu_recall.json", encoding="utf-8"))
            if r.get("candidate") and kw in (r.get("title") or ""))
    w = sum(1 for r in json.load(open(".workbuddy/m01/weibo_raw.json", encoding="utf-8"))
            if r.get("candidate") and r.get("query") == q)
    return {"hupu": h, "weibo": w}


def summarize(name, platforms):
    out = {"event": name, "platforms": {}}
    exp = expected(name)
    for side, items in platforms.items():
        roles = collections.Counter((i.get("role") or "失败") for i in items)
        cats = collections.Counter(c for i in items for c in (i.get("labels") or []))
        hits = [i for i in items if i.get("labels")]
        out["platforms"][side] = {
            "candidates": len(items), "expected": exp.get(side, len(items)),
            "hits": len(hits),
            "roles": dict(roles), "labels": dict(cats),
            "examples": [{"labels": i["labels"], "text": i["text"][:80]} for i in hits[:3]],
        }
    return out


def main():
    events = []
    if os.path.exists(WADE):
        d = json.load(open(WADE, encoding="utf-8"))
        events.append(summarize(d["event"], d["platforms"]))
    for p in sorted(glob.glob(os.path.join(DIR, "*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        events.append(summarize(d["event"], d["platforms"]))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"events": events, "n": len(events)},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"{'事件':<10} {'虎扑候选':>6} {'虎扑命中':>6} {'微博候选':>6} {'微博命中':>6}")
    for e in events:
        h, w = e["platforms"].get("hupu", {}), e["platforms"].get("weibo", {})
        print(f"{e['event']:<10} {h.get('candidates',0):>6} {h.get('hits',0):>6} "
              f"{w.get('candidates',0):>6} {w.get('hits',0):>6}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
