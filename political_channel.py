"""涉政频道数据汇总：涉政与违法分开统计，不混入 R 标签。

输入：
  .workbuddy/m01/hupu_recall.json      虎扑 1846 条（含 qg_political）
  .workbuddy/m01/weibo_raw.json        微博 243 条（含 qg_political）
  .workbuddy/m08/_db_recall_labels.json 旧库 3014 条 recall 结果
  .workbuddy/m08/political_review.json  涉政抽样两阶段复核
输出：
  .workbuddy/m08/political.json
"""

import json
import os
import time
from collections import Counter

OUT = ".workbuddy/m08/political.json"
VIOLATION_LABELS = {"R2", "R3", "R5"}


def load(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default if default is not None else []


def build():
    hupu = load(".workbuddy/m01/hupu_recall.json")
    weibo = load(".workbuddy/m01/weibo_raw.json")
    legacy = load(".workbuddy/m08/_db_recall_labels.json")
    legacy_labels = load(".workbuddy/m08/_db_content_labels.json")
    review = load(".workbuddy/m08/political_review.json", {})

    risk = load("大创网页/data/risk.json")
    hits = [r for r in risk if r.get("labels")]
    verified = sum(1 for r in hits if r.get("verified"))

    sources = {}
    for name, rows, platform_key in (
        ("hupu", hupu, "hupu"),
        ("weibo", weibo, "weibo"),
    ):
        pol = [r for r in rows if r.get("qg_political")]
        cand = [r for r in rows if r.get("candidate")]
        overlap = [r for r in pol if r.get("candidate")]
        reviewed = [review[k] for k in review
                    if review[k].get("platform") == platform_key and review[k].get("role")]
        viol = [v for v in reviewed if v.get("violation")]
        sources[name] = {
            "total": len(rows), "political": len(pol),
            "political_rate": round(len(pol) / max(1, len(rows)), 4),
            "candidate": len(cand),
            "political_and_candidate": len(overlap),
            "reviewed": len(reviewed), "violation": len(viol),
            "reviewed_rate": round(len(reviewed) / max(1, len(pol)), 4),
        }

    # 旧库
    lp = [r for r in legacy if r.get("qg_political")]
    lh = [r for r in legacy_labels if r.get("labels")]
    lp_ids = {r["content_id"] for r in lp}
    sources["legacy"] = {
        "total": len(legacy), "political": len(lp),
        "political_rate": round(len(lp) / max(1, len(legacy)), 4),
        "candidate": sum(1 for r in legacy if r.get("is_candidate")),
        "political_and_candidate": sum(1 for r in legacy if r.get("is_candidate") and r.get("qg_political")),
        "labels_hits": len(lh),
        "political_hits": sum(1 for r in lh if r["content_id"] in lp_ids),
        "reviewed": 0, "violation": 0,
    }

    # 频道内容
    viol = [v for v in review.values() if v.get("violation")]
    viol.sort(key=lambda x: (-(x.get("intensity") or 0), x.get("platform", "")))

    reviewed_all = [v for v in review.values() if v.get("role") or v.get("manual")]
    reviewed_all.sort(key=lambda x: (x.get("reviewed_at") or "", x.get("native_id") or ""), reverse=True)
    reviewed_ids = {v["native_id"] for v in reviewed_all}
    reviewed_non_viol = [v for v in reviewed_all if not v.get("violation")]

    recent_reviews = [{
        "native_id": v.get("native_id"), "platform": v.get("platform"),
        "board": v.get("board", ""), "text": (v.get("text") or "")[:160],
        "role": v.get("role", ""), "labels": v.get("labels") or [],
        "intensity": v.get("intensity") or 0, "evidence": v.get("evidence", ""),
        "violation": bool(v.get("violation")), "manual": bool(v.get("manual")),
        "reviewed_at": v.get("reviewed_at", ""),
    } for v in reviewed_all[:20]]

    def watch_list(limit=30):
        """涉政-观察：最近复核的（含不构成违法与人工改判）+ 尚未复核的涉政样本。

        说明：这个模块就是「涉政频道里抽到的样本与复核结果」列表；
        复核完成/改判后会排在最前面，可直接看到复核结论与人工操作按钮。
        """
        out, seen = [], set()
        for v in reviewed_all[:18]:
            out.append({"id": v["native_id"], "platform": v["platform"],
                        "text": (v.get("text") or "")[:160], "board": v.get("board", ""),
                        "role": v.get("role", ""), "labels": v.get("labels") or [],
                        "intensity": v.get("intensity") or 0,
                        "evidence": v.get("evidence", ""), "violation": bool(v.get("violation")),
                        "reviewed": True, "reviewed_at": v.get("reviewed_at", ""),
                        "manual": bool(v.get("manual"))})
            seen.add(v["native_id"])
        for platform, rows, key in (("hupu", hupu, "board"), ("weibo", weibo, "query")):
            for r in rows:
                if len(out) >= limit:
                    break
                if not r.get("qg_political") or r["native_id"] in seen:
                    continue
                out.append({"id": r["native_id"], "platform": platform,
                            "text": (r.get("text") or "")[:160], "board": r.get(key, ""),
                            "role": "", "labels": [], "intensity": 0, "evidence": "",
                            "violation": False, "reviewed": False, "reviewed_at": "", "manual": False})
                seen.add(r["native_id"])
        return out

    watch = watch_list()

    total_reviewed = sum(1 for v in review.values() if v.get("role"))
    total_viol = len(viol)

    out = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "note": "涉政内容单独成频道：不直接当违规、也不丢弃；抽样复核中判出 R2/R3/R5 的才进涉政-违法。",
        "rules": {
            "channel": "qg_political = true → 涉政频道",
            "violation": "涉政内容经 LLM 判定含 R2/R3/R5 → 涉政-违法；其余 → 涉政-观察",
            "metric_split": "涉政统计与违规统计分开报，不合并",
        },
        "sources": sources,
        "metrics": {
            "sample_reviewed": total_reviewed,
            "sample_violation": total_viol,
            "sample_violation_rate": round(total_viol / total_reviewed, 4) if total_reviewed else None,
            "violation_hit_rate": round(verified / len(hits), 4) if hits else None,
            "violation_hit_note": f"虎扑模型命中 {len(hits)} 条，人工确认 {verified} 条",
            "political_recall": None,
            "political_recall_note": "需人工按“是否涉政”标注金标后计算，未标前不出数",
            "political_false_positive": None,
            "political_false_positive_note": "0.6B 政治类目偏宽（含历史讨论、谴责网暴等），需人工复标后出误报率",
        },
        "violation": viol,
        "recent_reviews": recent_reviews,
        "watch": watch,
        "manual_count": sum(1 for v in review.values() if v.get("manual")),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("political.json ok")
    for k, v in sources.items():
        print(f"  {k:<7} 总 {v['total']:>4} | 涉政 {v['political']:>3} ({v['political_rate']*100:.1f}%)"
              f" | 复核 {v.get('reviewed', 0):>2} | 涉政违法 {v.get('violation', 0)}")
    return out


if __name__ == "__main__":
    build()
