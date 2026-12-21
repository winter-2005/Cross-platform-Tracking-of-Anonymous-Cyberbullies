"""微博采集（M2）：用已登录的浏览器会话，按热搜/关键词搜公开微博，可抓热评。

要点：
  - Cookie 取 `.workbuddy/browser_state.json`（browser_session_auto.py 生成）里的微博域；
    不要用 .env 里旧的 WEIBO_COOKIE —— 实测会返回 HTML 登录墙（requests 拿不到 JSON）。
  - 热搜榜：m.weibo.cn 的实时热搜 containerid，拿到关键词后可直接作为搜索词。
  - 评论：m.weibo.cn/comments/hotflow 按 max_id 翻页，抓每条微博前 K 条热评存 hot_comments。
  - 结果按 native_id 与已有 weibo_raw.json 合并，不丢下游管线写回的 qg_* 标签字段。

用法：
    python weibo_collect.py --hot 10 --pages 1 --comments 10
    python weibo_collect.py --queries 库里复出,韦德儿子 --pages 2
输出：.workbuddy/m01/weibo_raw.json（热搜存 .workbuddy/m01/weibo_hot.json）
"""

import argparse
import html
import json
import os
import re
import sys
import time

import requests

import config

STATE = ".workbuddy/browser_state.json"
OUT = ".workbuddy/m01/weibo_raw.json"
HOT_OUT = ".workbuddy/m01/weibo_hot.json"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")
NO_PROXY = {"http": None, "https": None}
DEFAULT_QUERIES = "库里复出,76人三连败,曼城切尔西,韦德儿子"


def cookies():
    ck = {}
    if os.path.exists(STATE):
        try:
            st = json.load(open(STATE, encoding="utf-8"))
            ck = {c["name"]: c["value"] for c in st.get("cookies", [])
                  if "weibo" in c.get("domain", "") and c.get("name")}
        except Exception:
            ck = {}
    if ck:
        return "; ".join(f"{k}={v}" for k, v in ck.items())
    return config.get("WEIBO_COOKIE") or ""


def strip_html(t):
    t = re.sub(r"<[^>]+>", " ", t or "")
    return html.unescape(re.sub(r"\s+", " ", t)).strip()


def get_json(url, ck, timeout=20):
    r = requests.get(url, headers={"User-Agent": UA, "Cookie": ck, "Referer": "https://m.weibo.cn/"},
                     timeout=timeout, proxies=NO_PROXY)
    ctype = r.headers.get("content-type", "")
    if "json" not in ctype:
        raise ValueError(f"非 JSON 响应（{r.status_code}，可能是登录墙/Cookie 失效）")
    return r.json()


def check_login(ck):
    """用 m.weibo.cn/api/config 检查登录态；Cookie 失效时会返回 login=false。"""
    try:
        d = get_json("https://m.weibo.cn/api/config", ck)
        return bool((d.get("data") or {}).get("login"))
    except Exception:
        return False


def hot_search(ck, limit=10):
    """实时热搜：返回 [{rank, keyword, heat}]。"""
    cid = "106003type=25&t=3&disable_hot=1&filter_type=realtimehot"
    url = "https://m.weibo.cn/api/container/getIndex?containerid=" + requests.utils.quote(cid, safe="")
    try:
        d = get_json(url, ck)
    except Exception as e:
        print("  [warn] 热搜拉取失败:", type(e).__name__, str(e)[:60])
        return []
    out, seen = [], set()
    for card in d.get("data", {}).get("cards", []):
        for it in card.get("card_group", []) or []:
            kw = (it.get("desc") or "").strip()
            if not kw or kw in seen:
                continue
            scheme = it.get("scheme") or ""
            if "search" not in scheme:
                continue
            heat = it.get("desc_extr") or ""
            try:
                heat = int(heat)
            except Exception:
                heat = 0
            seen.add(kw)
            out.append({"rank": len(out) + 1, "keyword": kw, "heat": heat})
            if len(out) >= limit:
                return out
    return out


def search(kw, pages=2, session_cookie=None):
    rows, seen = [], set()
    for pn in range(1, pages + 1):
        cid = f"100103type=1&q={kw}"
        url = ("https://m.weibo.cn/api/container/getIndex"
               f"?containerid={requests.utils.quote(cid, safe='')}&page_type=searchall&page={pn}")
        try:
            d = get_json(url, session_cookie)
        except Exception as e:
            print(f"  [{kw}] p{pn} 异常 {type(e).__name__}: {str(e)[:60]}")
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


def fetch_comments(mid, ck, limit=10, max_pages=1):
    """抓一条微博的热评（hotflow 接口），最多 limit 条。"""
    out = []
    max_id = None
    for pg in range(max_pages):
        url = f"https://m.weibo.cn/comments/hotflow?id={mid}&mid={mid}&max_id_type=0"
        if max_id:
            url += f"&max_id={max_id}"
        try:
            d = get_json(url, ck)
        except Exception as e:
            print(f"    [comment {mid}] 异常 {type(e).__name__}")
            break
        if d.get("ok") != 1:
            break
        data = (d.get("data") or {})
        items = data.get("data") or []
        for it in items:
            txt = strip_html(it.get("text"))
            if len(txt) < 2:
                continue
            u = it.get("user") or {}
            out.append({
                "comment_id": str(it.get("id") or ""),
                "author_name": u.get("screen_name") or "",
                "author_uid": str(u.get("id") or ""),
                "text": txt,
                "likes": it.get("like_count") or 0,
                "created_at": it.get("created_at") or "",
            })
            if len(out) >= limit:
                return out
        max_id = data.get("max_id")
        if not max_id or not items:
            break
        time.sleep(0.5)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default="", help="关键词，逗号分隔（留空且未给 --hot 时用默认 4 个）")
    ap.add_argument("--hot", type=int, default=0, help="先拉实时热搜前 N 条，并以其为搜索关键词")
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--comments", type=int, default=0, help="每条微博抓前 K 条热评（0=不抓）")
    ap.add_argument("--max-comment-posts", type=int, default=20, help="本次最多给多少条微博抓热评")
    args = ap.parse_args()

    ck = cookies()
    if not ck:
        print("缺少会话：先跑 browser_session.py / browser_session_auto.py 生成 browser_state.json")
        return

    if not check_login(ck):
        print("微博 Cookie 登录态已失效（login=false / 返回登录墙）。")
        print("请先运行 python browser_session_auto.py 重新扫码登录微博，再回来采集。")
        sys.exit(2)

    queries = [q.strip() for q in args.queries.split(",") if q.strip()]
    hot_items = []
    if args.hot > 0:
        hot_items = hot_search(ck, args.hot)
        if hot_items:
            os.makedirs(os.path.dirname(HOT_OUT), exist_ok=True)
            json.dump({"fetched_at": time.strftime("%Y-%m-%d %H:%M:%S"), "items": hot_items},
                      open(HOT_OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("热搜:", " / ".join(x["keyword"] for x in hot_items[:6]),
                  f"... 共 {len(hot_items)} 条")
            for x in hot_items:
                if x["keyword"] not in queries:
                    queries.append(x["keyword"])
    if not queries:
        queries = [q.strip() for q in DEFAULT_QUERIES.split(",") if q.strip()]

    all_rows, seen = [], set()
    for kw in queries:
        print(f"搜索：{kw}")
        for r in search(kw, args.pages, ck):
            if r["native_id"] in seen:
                continue
            seen.add(r["native_id"])
            all_rows.append(r)

    if not all_rows:
        print("本次没有采到微博（关键词无结果或接口风控）。")
        sys.exit(2)

    if args.comments > 0 and all_rows:
        todo = all_rows[:args.max_comment_posts]
        print(f"抓热评：{len(todo)} 条微博 × 前 {args.comments} 条")
        got = 0
        for i, r in enumerate(todo, 1):
            cs = fetch_comments(r["native_id"], ck, args.comments)
            if cs:
                r["hot_comments"] = cs
                got += len(cs)
            if i % 5 == 0:
                print(f"  热评进度 {i}/{len(todo)}，累计 {got} 条", flush=True)
            time.sleep(0.5)

    # 与已有数据合并：保留旧行与下游写回的 qg_* 字段
    old = []
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8"))
        except Exception:
            old = []
    by_id = {r.get("native_id"): r for r in old if r.get("native_id")}
    added = 0
    for r in all_rows:
        if r["native_id"] not in by_id:
            added += 1
            by_id[r["native_id"]] = r
        else:
            merged = dict(by_id[r["native_id"]])
            merged.update(r)
            by_id[r["native_id"]] = merged
    merged_rows = list(by_id.values())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(merged_rows, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    authors = len({r["author_uid"] for r in merged_rows if r["author_uid"]})
    with_comments = sum(1 for r in merged_rows if r.get("hot_comments"))
    print(f"\n本次搜到 {len(all_rows)} 条（新增 {added}）| 累计 {len(merged_rows)} 条微博 | 作者 {authors} "
          f"| 带热评 {with_comments} 条 | 输出 {OUT}")
    for r in all_rows[:3]:
        print(f"  {r['author_name']}: {r['text'][:40]}")


if __name__ == "__main__":
    main()
