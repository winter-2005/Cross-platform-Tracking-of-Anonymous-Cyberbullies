"""M7 跨平台对照：同一事件在两平台的热度与对抗表达。

不做"认出同一个人"——两平台账号体系不互通，没有可靠锚点时会变成编故事。
只做可核查的事件级对照，并给出两平台的风险候选实例。

输入：.workbuddy/m01/hupu_recall.json、.workbuddy/m01/weibo_raw.json
输出：.workbuddy/m07/cross.json
"""

import collections
import json
import os

HUPU = ".workbuddy/m01/hupu_recall.json"
WEIBO = ".workbuddy/m01/weibo_raw.json"
OUT = ".workbuddy/m07/cross.json"

EVENTS = [
    ("库里复出", ["库里"]),
    ("76人三连败", ["76人"]),
    ("曼城切尔西", ["曼城", "切尔西"]),
    ("韦德儿子", ["韦德"]),
]


def main():
    hupu = json.load(open(HUPU, encoding="utf-8"))
    weibo = json.load(open(WEIBO, encoding="utf-8"))

    events = []
    for name, keys in EVENTS:
        ht = [r for r in hupu if any(k in (r.get("title") or "") for k in keys)]
        wb = [r for r in weibo if r.get("query") == name]
        ev = {
            "event": name,
            "hupu": {
                "replies": len(ht),
                "authors": len({r.get("author_uid") for r in ht if r.get("author_uid")}),
                "candidates": sum(1 for r in ht if r.get("candidate")),
                "risk_examples": [
                    {"text": r["text"][:80], "cats": r.get("qg_categories", [])}
                    for r in ht if r.get("candidate")
                ][:3],
            },
            "weibo": {
                "posts": len(wb),
                "authors": len({r.get("author_uid") for r in wb if r.get("author_uid")}),
                "candidates": sum(1 for r in wb if r.get("candidate")),
                "risk_examples": [
                    {"text": r["text"][:80], "cats": r.get("qg_categories", [])}
                    for r in wb if r.get("candidate")
                ][:3],
            },
        }
        h, w = ev["hupu"], ev["weibo"]
        ev["hupu"]["cand_rate"] = round(h["candidates"] / h["replies"], 3) if h["replies"] else 0
        ev["weibo"]["cand_rate"] = round(w["candidates"] / w["posts"], 3) if w["posts"] else 0
        events.append(ev)

    totals = {
        "hupu": {"items": len(hupu), "candidates": sum(1 for r in hupu if r.get("candidate"))},
        "weibo": {"items": len(weibo), "candidates": sum(1 for r in weibo if r.get("candidate"))},
    }
    cross = {
        "events": events,
        "totals": totals,
        "note": "事件级对照；两平台账号不可直接对齐，未做身份合并",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(cross, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"{'事件':<8} {'虎扑回复':>6} {'虎扑候选':>6} {'微博帖':>6} {'微博候选':>6}")
    for e in events:
        print(f"{e['event']:<8} {e['hupu']['replies']:>6} {e['hupu']['candidates']:>6} "
              f"{e['weibo']['posts']:>6} {e['weibo']['candidates']:>6}")
    print("\n输出:", OUT)


if __name__ == "__main__":
    main()
