"""事件级标注：同一事件在两平台的候选，跑两阶段判定并对照。

默认事件：韦德儿子被逮捕（虎扑 14 条候选 + 微博 3 条）。
输出：.workbuddy/m07/event_wade.json
"""

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask

OUT = ".workbuddy/m07/event_wade.json"


def load():
    hupu = [r for r in json.load(open(".workbuddy/m01/hupu_recall.json", encoding="utf-8"))
            if r.get("candidate") and "韦德" in (r.get("title") or "")]
    weibo = [r for r in json.load(open(".workbuddy/m01/weibo_raw.json", encoding="utf-8"))
             if r.get("candidate") and r.get("query") == "韦德儿子"]
    return hupu, weibo


def label(text, tries=6):
    for i in range(tries):
        role_obj, m, err = ask(ROLE_SYSTEM, text[:1500])
        if role_obj is not None:
            role = role_obj.get("role", "")
            res = {"labels": [], "intensity": 0, "evidence": "", "confidence": 0.0}
            if role == "A":
                got, _, _ = ask(LABEL_SYSTEM, text[:1500])
                if got:
                    res = got
            return role, res
        if "1305" in str(err) or "1302" in str(err):
            time.sleep(45)
            continue
        break
    return "", {}


def main():
    hupu, weibo = load()
    print(f"虎扑候选 {len(hupu)} | 微博候选 {len(weibo)}", flush=True)
    out = {"event": "韦德儿子被逮捕", "platforms": {}}
    for name, rows in (("hupu", hupu), ("weibo", weibo)):
        items = []
        for i, r in enumerate(rows, 1):
            role, res = label(r["text"])
            items.append({
                "id": r.get("native_id"), "author": r.get("author_name") or "",
                "text": r["text"][:160], "qg": r.get("qg_categories", []),
                "role": role, "labels": res.get("labels") or [],
                "intensity": res.get("intensity") or 0,
                "evidence": res.get("evidence") or "",
            })
            print(f"  {name} {i}/{len(rows)} role={role} labels={res.get('labels')}", flush=True)
        out["platforms"][name] = items
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("输出:", OUT)


if __name__ == "__main__":
    main()
