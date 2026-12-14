"""M9 语言变体：从账号文本里提取用语习惯，补足画像维度。

只做可解释的统计，不做地域判定：
    繁简倾向、方言/口语标记、表情使用、拉丁字符比例、句长与标点习惯。
输出：.workbuddy/m09/language.json
"""

import collections
import json
import os
import re

RAW = ".workbuddy/m01/hupu_raw.json"
OUT = ".workbuddy/m09/language.json"
MIN_POSTS = 2

TRAD = set("裡這說麼們來對時會開關還個為與從沒發現實問題")  # 只收繁体字形
DIALECT = {
    "东北": ["俺", "咋", "啥", "老铁", "整", "嘎哈", "贼", "埋汰"],
    "吴语": ["侬", "阿拉", "伐", "伊拉", "勿"],
    "粤语": ["咩", "係", "唔", "嘅", "咁", "乜"],
    "川渝": ["巴适", "咋个", "瓜娃子", "晓得", "安逸"],
    "网络": ["yyds", "绝了", "破防", "栓Q", "xswl", "u1s1", "乐", "绷"],
}
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
LATIN = re.compile(r"[A-Za-z]")


def features(texts):
    s = "\n".join(texts)
    n = max(1, len(s))
    sents = [x for x in re.split(r"[。！？!?…]+", s) if x.strip()]
    avg_sent = round(sum(len(x) for x in sents) / max(1, len(sents)), 1)
    hits = {k: sum(s.count(w) for w in ws) for k, ws in DIALECT.items()}
    top_dialect = max(hits, key=hits.get) if any(hits.values()) else ""
    trad_ratio = round(sum(1 for ch in s if ch in TRAD) / n * 100, 2)
    return {
        "posts": len(texts),
        "chars": n,
        "trad_ratio": trad_ratio,
        "latin_ratio": round(len(LATIN.findall(s)) / n * 100, 2),
        "emoji_per_post": round(len(EMOJI.findall(s)) / len(texts), 2),
        "avg_sentence_len": avg_sent,
        "question_rate": round(s.count("？") / len(texts), 2),
        "dialect": {k: v for k, v in hits.items() if v},
        "top_dialect": top_dialect,
        "tags": ([f"{top_dialect}口语"] if top_dialect else [])
                + (["偏繁体"] if trad_ratio >= 5 else [])
                + (["常用表情"] if len(EMOJI.findall(s)) / len(texts) >= 1 else [])
                + (["中英混写"] if len(LATIN.findall(s)) / n >= 8 else []),
    }


def main():
    rows = json.load(open(RAW, encoding="utf-8"))
    docs = collections.defaultdict(list)
    names = {}
    for r in rows:
        uid = r.get("author_uid")
        if uid and r.get("text"):
            docs[uid].append(r["text"])
            names[uid] = r.get("author_name") or ("用户" + uid[-4:])

    out = []
    for uid, ts in docs.items():
        if len(ts) < MIN_POSTS:
            continue
        f = features(ts)
        out.append({"uid": uid, "name": names[uid], **f})

    out.sort(key=lambda x: -x["posts"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"authors": out, "note": "统计特征，不用于地域或身份判定"},
              open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    dist = collections.Counter(t for a in out for t in a["tags"])
    print(f"账号 {len(out)} 个 | 标签分布: {dict(dist)}")
    print("偏繁体账号:", [a["name"] for a in out if "偏繁体" in a["tags"]][:5])
    print("方言标记 Top:", [(a["name"], a["top_dialect"]) for a in out if a["top_dialect"]][:5])
    print("输出:", OUT)


if __name__ == "__main__":
    main()
