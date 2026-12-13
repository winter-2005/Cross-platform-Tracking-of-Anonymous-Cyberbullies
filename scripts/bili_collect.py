"""B 站评论采集（公开 API，免登录）。

热门榜 → 取若干视频 → 拉评论（含楼中楼一级）。
输出：.workbuddy/m01/bili_raw.json
"""

import json
import os
import time

import requests

H = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/",
}
OUT = ".workbuddy/m01/bili_raw.json"
VIDEOS = 10
PAGES = 10
PS = 20


def get(url, **kw):
    return requests.get(url, headers=H, timeout=20, proxies={"http": None, "https": None}, **kw)


def popular():
    r = get("https://api.bilibili.com/x/web-interface/popular", params={"ps": VIDEOS, "pn": 1})
    d = r.json()
    return d.get("data", {}).get("list", []) if d.get("code") == 0 else []


def replies(aid):
    rows = []
    for pn in range(1, PAGES + 1):
        try:
            r = get("https://api.bilibili.com/x/v2/reply",
                    params={"type": 1, "oid": aid, "pn": pn, "ps": PS, "sort": 2})
            d = r.json()
        except Exception:
            break
        if d.get("code") != 0:
            break
        reps = d.get("data", {}).get("replies") or []
        if not reps:
            break
        for x in reps:
            msg = (x.get("content") or {}).get("message") or ""
            if len(msg) < 5:
                continue
            m = x.get("member") or {}
            rows.append({
                "native_id": f"{aid}-{x.get('rpid')}",
                "platform": "bilibili",
                "aid": aid,
                "text": msg,
                "author_uid": str(m.get("mid") or ""),
                "author_name": m.get("uname") or "",
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(x.get("ctime") or 0)),
                "like": x.get("like") or 0,
                "sub_replies": x.get("rcount") or 0,
            })
        time.sleep(0.35)
    return rows


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    vs = popular()
    print(f"热门视频 {len(vs)} 个", flush=True)
    all_rows = []
    for v in vs:
        aid = v["aid"]
        rows = replies(aid)
        print(f"  {aid} {v['title'][:24]} -> {len(rows)} 条", flush=True)
        all_rows.extend(rows)
        time.sleep(0.5)

    seen, uniq = set(), []
    for r in all_rows:
        if r["native_id"] in seen:
            continue
        seen.add(r["native_id"])
        uniq.append(r)

    json.dump(uniq, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"总计 {len(uniq)} 条 | 有 uid {sum(1 for r in uniq if r['author_uid'])}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
