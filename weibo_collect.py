"""微博采集（M2）：用已登录的浏览器会话，按关键词搜公开微博。

会话来自 `.workbuddy/browser_state.json`（browser_session_auto.py 生成）。
输出：.workbuddy/m01/weibo_raw.json
"""

import argparse
import html
import json
import os
import re
import time

import requests

STATE = ".workbuddy/browser_state.json"
OUT = ".workbuddy/m01/weibo_raw.json"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")


def cookies():
    st = json.load(open(STATE, encoding="utf-8"))
    ck = {c["name"]: c["value"] for c in st.get("cookies", []) if "weibo" in c["domain"]}
    return "; ".join(f"{k}={v}" for k, v in ck.items())


def strip_html(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


def search(kw, pages=2, session_cookie=None):
    rows, seen = [], set()
    for pn in range(1, pages + 1):
        cid = f"100103type=1&q={kw}"
        url = ("https://m.weibo.cn/api/container/getIndex"
               f"?containerid={requests.utils.quote(cid, safe='')}&page_type=searchall&page={pn}")
        try:
            r = requests.get(url, headers={"User-Agent": UA, "Cookie": session_cookie,
                                           "Referer": "https://m.weibo.cn/"}, timeout=20,
                             proxies={"http": None, "https": None})
            d = r.json()
        except Exception as e:
            print(f"  [{kw}] p{pn} 异常 {type(e).__name__}")
            break
        if d.get("ok") != 1:
            print(f"  [{kw}] p{pn} 返回 ok={d.get('ok')}")
            break
        for card in d.get("data", {}).get("cards", []):
            for mb in ([card.get("mblog")] if card.get("mblog") else
                       [g.get("mblog") for g in card.get("card_group", []) if g.get("mblog")]):
                if not mb or mb.get("id") in seen:
                    continue
                seen.add(mb["id"])
                u = mb.get("user") or {}
                text = strip_html(mb.get("text"))
                if len(text) < 5:
                    continue
                rows.append({
                    "native_id": mb["id"], "platform": "weibo",
                    "author_uid": str(u.get("id") or ""), "author_name": u.get("screen_name") or "",
                    "created_at": mb.get("created_at") or "",
                    "text": text,
                    "likes": mb.get("attitudes_count") or 0,
                    "comments": mb.get("comments_count") or 0,
                    "reposts": mb.get("reposts_count") or 0,
                    "query": kw,
                })
        print(f"  [{kw}] p{pn}: 累计 {len(rows)}", flush=True)
        time.sleep(0.8)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default="库里复出,76人三连败,曼城切尔西,韦德儿子")
    ap.add_argument("--pages", type=int, default=2)
    args = ap.parse_args()

    ck = cookies()
    if not ck:
        print("缺少会话：先跑 browser_session_auto.py")
        return

    all_rows, seen = [], set()
    for kw in [q.strip() for q in args.queries.split(",") if q.strip()]:
        print(f"搜索：{kw}")
        for r in search(kw, args.pages, ck):
            if r["native_id"] in seen:
                continue
            seen.add(r["native_id"])
            all_rows.append(r)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(all_rows, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    authors = len({r["author_uid"] for r in all_rows if r["author_uid"]})
    print(f"\n总计 {len(all_rows)} 条微博 | 作者 {authors} | 输出 {OUT}")
    for r in all_rows[:3]:
        print(f"  {r['author_name']}: {r['text'][:40]}")


if __name__ == "__main__":
    main()
