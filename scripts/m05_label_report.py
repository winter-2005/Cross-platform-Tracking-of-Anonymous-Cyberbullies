"""汇总 content_labels：角色/类别分布、平台分布、样例导出。"""

import collections
import csv
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

OUT = ".workbuddy/m05/labels_final.csv"


def sb():
    return config.get_supabase()


def fetch_labels():
    url, key = sb()
    r = requests.get(
        f"{url}/rest/v1/content_labels?select=content_id,role,labels,intensity,target,evidence,confidence,model&limit=2000",
        headers={"apikey": key}, timeout=30,
    )
    r.raise_for_status()
    return r.json()


def fetch_texts(ids):
    url, key = sb()
    out = {}
    for i in range(0, len(ids), 50):
        chunk = ",".join(str(x) for x in ids[i:i + 50])
        r = requests.get(
            f"{url}/rest/v1/model_outputs?select=id,platform,text&id=in.({chunk})",
            headers={"apikey": key}, timeout=30,
        )
        r.raise_for_status()
        for x in r.json():
            out[x["id"]] = x
    return out


def main():
    labels = fetch_labels()
    texts = fetch_texts([x["content_id"] for x in labels])
    print("已标注:", len(labels))

    roles = collections.Counter(x.get("role") or "?" for x in labels)
    cats = collections.Counter(c for x in labels for c in (x.get("labels") or []))
    print("角色:", dict(roles))
    print("类别:", dict(sorted(cats.items())))
    print("判出 R1–R5:", sum(1 for x in labels if x.get("labels")))

    by_plat = collections.defaultdict(lambda: [0, 0])
    for x in labels:
        p = (texts.get(x["content_id"]) or {}).get("platform", "?")
        by_plat[p][0] += 1
        by_plat[p][1] += 1 if x.get("labels") else 0
    print("平台: 标注数 / 有标签数")
    for p, (n, v) in sorted(by_plat.items(), key=lambda kv: -kv[1][0]):
        print(f"  {p:<12} {n:<4} {v}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["content_id", "平台", "角色", "类别", "强度", "对象", "证据", "置信度", "模型", "文本"])
        for x in labels:
            t = texts.get(x["content_id"]) or {}
            w.writerow([
                x["content_id"], t.get("platform", ""), x.get("role", ""),
                "/".join(x.get("labels") or []), x.get("intensity", ""), x.get("target", ""),
                (x.get("evidence") or "").replace("\n", " "), x.get("confidence", ""),
                x.get("model", ""), (t.get("text") or "").replace("\n", " ")[:300],
            ])
    print("导出:", OUT)


if __name__ == "__main__":
    main()
