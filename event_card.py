"""事件对照卡：把两侧标注聚合成可展示的摘要。"""

import collections
import json
import os

SRC = ".workbuddy/m07/event_wade.json"
OUT = ".workbuddy/m07/event_card.json"


def main():
    d = json.load(open(SRC, encoding="utf-8"))
    card = {"event": d["event"], "platforms": {}}
    for name, items in d["platforms"].items():
        roles = collections.Counter((i.get("role") or "失败") for i in items)
        cats = collections.Counter(c for i in items for c in (i.get("labels") or []))
        hits = [i for i in items if i.get("labels")]
        card["platforms"][name] = {
            "candidates": len(items),
            "roles": dict(roles),
            "labels": dict(cats),
            "hits": len(hits),
            "examples": [{"labels": i["labels"], "text": i["text"][:90]} for i in hits[:4]],
        }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(card, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"事件：{card['event']}")
    for name, x in card["platforms"].items():
        print(f"  {name}: 候选 {x['candidates']} | 命中 {x['hits']} | 类别 {x['labels']} | 角色 {x['roles']}")


if __name__ == "__main__":
    main()
