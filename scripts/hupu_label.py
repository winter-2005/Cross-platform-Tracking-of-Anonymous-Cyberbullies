"""虎扑样本：召回 → 对候选跑两阶段判定 → 导出 CSV。

输入 .workbuddy/m01/hupu_raw.json
输出 .workbuddy/m01/hupu_labels.csv
"""

import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from recall import RecallGuard
from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask

IN = ".workbuddy/m01/hupu_raw.json"
OUT = ".workbuddy/m01/hupu_labels.csv"


def main():
    rows = json.load(open(IN, encoding="utf-8"))
    g = RecallGuard()
    res = g.predict_batch([r["text"] for r in rows], batch_size=16)
    cands = [(r, p) for r, p in zip(rows, res) if p["candidate"]]
    print(f"候选 {len(cands)}/{len(rows)}", flush=True)

    out = []
    for i, (r, p) in enumerate(cands, 1):
        role_obj, m1, e1 = ask(ROLE_SYSTEM, r["text"][:1500])
        role = (role_obj or {}).get("role", "")
        result = {"labels": [], "intensity": 0, "target": "none", "evidence": "", "confidence": 0.0}
        if role == "A":
            got, m2, e2 = ask(LABEL_SYSTEM, r["text"][:1500])
            if got:
                result = got
        out.append({
            "native_id": r["native_id"], "board": r["board"], "text": r["text"],
            "qg": "/".join(p["categories"]), "qg_safety": p["safety"],
            "role": role, "labels": "/".join(result.get("labels") or []),
            "intensity": result.get("intensity", 0),
            "evidence": (result.get("evidence") or "").replace("\n", " "),
            "confidence": result.get("confidence", 0),
        })
        print(f"  {i}/{len(cands)} role={role} labels={result.get('labels')}", flush=True)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    from collections import Counter
    print("角色:", Counter(x["role"] for x in out))
    print("类别:", Counter(l for x in out for l in (x["labels"].split("/") if x["labels"] else [])))
    print("输出:", OUT)


if __name__ == "__main__":
    main()
