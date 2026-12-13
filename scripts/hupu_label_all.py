"""给虎扑候选（hupu_recall.json 里 candidate=true）跑两阶段判定，CSV 增量落盘。"""

import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask

IN = ".workbuddy/m01/hupu_recall.json"
OUT = ".workbuddy/m01/hupu_labels_all.csv"
FIELDS = ["native_id", "board", "author_uid", "created_at", "ip_location", "text",
          "qg_safety", "qg", "role", "labels", "intensity", "evidence", "confidence"]


def load_done():
    if not os.path.exists(OUT):
        return set()
    with open(OUT, encoding="utf-8-sig") as f:
        return {r["native_id"] for r in csv.DictReader(f)}


def main():
    rows = [r for r in json.load(open(IN, encoding="utf-8")) if r.get("candidate")]
    done = load_done()
    todo = [r for r in rows if r["native_id"] not in done]
    print(f"候选 {len(rows)}，已完成 {len(done)}，待标 {len(todo)}", flush=True)

    new_file = not os.path.exists(OUT)
    with open(OUT, "a", encoding="utf-8-sig" if new_file else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()

        for i, r in enumerate(todo, 1):
            role_obj, m1, e1 = ask(ROLE_SYSTEM, r["text"][:1500])
            role = (role_obj or {}).get("role", "")
            result = {"labels": [], "intensity": 0, "evidence": "", "confidence": 0.0}
            if role == "A":
                got, m2, e2 = ask(LABEL_SYSTEM, r["text"][:1500])
                if got:
                    result = got
            w.writerow({
                "native_id": r["native_id"], "board": r["board"],
                "author_uid": r.get("author_uid", ""), "created_at": r.get("created_at", ""),
                "ip_location": r.get("ip_location", ""), "text": r["text"][:400],
                "qg_safety": r.get("qg_safety", ""), "qg": "/".join(r.get("qg_categories") or []),
                "role": role, "labels": "/".join(result.get("labels") or []),
                "intensity": result.get("intensity", 0),
                "evidence": (result.get("evidence") or "").replace("\n", " ")[:200],
                "confidence": result.get("confidence", 0),
            })
            f.flush()
            print(f"  {i}/{len(todo)} role={role} labels={result.get('labels')}", flush=True)

    print("完成", flush=True)


if __name__ == "__main__":
    main()
