"""多事件标注：同一事件在两平台的候选，两阶段判定，增量写入。

配置在 EVENTS；已标过的条目按 id 跳过，可反复重跑。
输出：.workbuddy/m07/events/<slug>.json
"""

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask

HUPU = ".workbuddy/m01/hupu_recall.json"
WEIBO = ".workbuddy/m01/weibo_raw.json"
OUT_DIR = ".workbuddy/m07/events"
CAP = 8

EVENTS = [
    {"name": "詹姆斯肘击", "slug": "lebron", "hupu_kw": "詹姆斯", "weibo_q": "詹姆斯 肘击"},
    {"name": "曼城球迷", "slug": "mancity", "hupu_kw": "曼城", "weibo_q": "曼城 球迷"},
]


def candidates(ev):
    h = [r for r in json.load(open(HUPU, encoding="utf-8"))
         if r.get("candidate") and ev["hupu_kw"] in (r.get("title") or "")]
    w = [r for r in json.load(open(WEIBO, encoding="utf-8"))
         if r.get("candidate") and r.get("query") == ev["weibo_q"]]
    return h[:CAP], w[:CAP]


def label(text):
    for _ in range(4):
        role_obj, _, err = ask(ROLE_SYSTEM, text[:1500])
        if role_obj is not None:
            role = role_obj.get("role", "")
            res = {"labels": [], "intensity": 0, "evidence": ""}
            if role == "A":
                got, _, _ = ask(LABEL_SYSTEM, text[:1500])
                if got:
                    res = got
            return role, res
        if "1305" in str(err) or "1302" in str(err):
            time.sleep(45)
        else:
            break
    return "", {"labels": [], "intensity": 0, "evidence": ""}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    for ev in EVENTS:
        path = os.path.join(OUT_DIR, ev["slug"] + ".json")
        data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {
            "event": ev["name"], "platforms": {"hupu": [], "weibo": []}}
        done = {x["id"] for side in data["platforms"].values() for x in side}

        h, w = candidates(ev)
        print(f"\n{ev['name']}：虎扑 {len(h)} / 微博 {len(w)}", flush=True)
        for side, rows in (("hupu", h), ("weibo", w)):
            for r in rows:
                rid = r.get("native_id")
                if rid in done:
                    continue
                role, res = label(r["text"])
                data["platforms"][side].append({
                    "id": rid, "author": r.get("author_name") or "",
                    "text": r["text"][:160], "qg": r.get("qg_categories", []),
                    "role": role, "labels": res.get("labels") or [],
                    "intensity": res.get("intensity") or 0,
                    "evidence": res.get("evidence") or "",
                })
                print(f"  {side} {role} {res.get('labels')} | {r['text'][:26]}", flush=True)
                json.dump(data, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
