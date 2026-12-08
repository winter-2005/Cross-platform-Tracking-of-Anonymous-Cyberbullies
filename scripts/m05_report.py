"""汇总 100 条试标结果，并导出人工复核表（CSV，Excel 可直接打开）。

用法：
    python scripts/m05_report.py [labels100.jsonl] [review.csv]
"""

import collections
import csv
import json
import os
import sys


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else ".workbuddy/m05/labels100.jsonl"
    out = sys.argv[2] if len(sys.argv) > 2 else ".workbuddy/m05/review100.csv"

    rows = [json.loads(l) for l in open(src, encoding="utf-8") if l.strip()]
    # 合并取样时的元信息（来源、命中关键词、BERT 判定）
    meta_path = os.path.join(os.path.dirname(src), "samples100.json")
    meta = {}
    if os.path.exists(meta_path):
        meta = {m["id"]: m for m in json.load(open(meta_path, encoding="utf-8"))}
    for r in rows:
        m = meta.get(r.get("id"), {})
        r.setdefault("source", m.get("source", ""))
        r["hit_keywords"] = m.get("hit_keywords", [])
        r["bert_pred"] = m.get("bert_pred", "")
    ok = [r for r in rows if r.get("result") is not None]
    print("总 %d | 成功 %d | 失败 %d" % (len(rows), len(ok), len(rows) - len(ok)))

    by_source = collections.defaultdict(list)
    for r in rows:
        by_source[r.get("source", "?")].append(r)

    for s, rs in by_source.items():
        roles = collections.Counter(r.get("role") or "ERR" for r in rs)
        pos = sum(1 for r in rs if (r.get("result") or {}).get("labels"))
        print(f"\n[{s}] n={len(rs)} 阳性={pos} ({pos/len(rs):.0%})")
        print("  角色:", dict(roles))
        c = collections.Counter()
        for r in rs:
            for x in ((r.get("result") or {}).get("labels") or []):
                c[x] += 1
        print("  标签:", dict(c))

    # 人工复核时先看 role=A 与失败的，其余按来源排
    order = {"A": 0, "ERR": 1}
    rows.sort(key=lambda r: (order.get(r.get("role") or "ERR", 2), r.get("source", ""), r.get("id") or 0))

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "id", "来源", "平台", "文本", "命中关键词", "BERT判定",
            "LLM角色", "LLM标签", "强度", "对象", "证据", "置信度",
            "建议复核", "人工角色", "人工标签", "备注",
        ])
        for r in rows:
            res = r.get("result") or {}
            w.writerow([
                r.get("id"), r.get("source", ""), r.get("platform", ""),
                (r.get("text") or "").replace("\n", " "),
                "/".join(r.get("hit_keywords") or []),
                r.get("bert_pred", ""),
                r.get("role", ""),
                "/".join(res.get("labels") or []),
                res.get("intensity", ""),
                res.get("target", ""),
                res.get("evidence", ""),
                res.get("confidence", ""),
                "是" if (r.get("role") in ("A", None, "") or not r.get("result")) else "",
                "", "", "",
            ])
    print("\n人工复核表:", out)


if __name__ == "__main__":
    main()
