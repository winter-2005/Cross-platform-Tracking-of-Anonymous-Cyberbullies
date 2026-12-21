"""贴吧采集：热榜话题 / 指定吧 → 帖子正文 + 回复（评论），全部真实页面解析。

为什么用 Playwright 浏览器会话 + 注入 Cookie：
  - 贴吧 PC 页是 JS 渲染的（老版 .d_post_content 等选择器已失效），requests/Scrapling 拿不到渲染后的楼层；
  - 本机 requests 直连 tieba.baidu.com 超时（TLS/HTTP2 被风控），但 curl 与浏览器网络栈正常；
  - 未登录时楼层/回复受限；把 .env 的 TIEBA_COOKIE（BDUSS/STOKEN 等）注入 Playwright 上下文后可见完整正文与回复。

用法：
    python tieba_collect.py --hot-topics 2 --threads-per 2 --max-replies 15
    python tieba_collect.py --bars 电影,抗压背锅 --threads-per 3 --max-replies 20
输出（与 hupu_raw / weibo_raw 对齐，追加去重）：
    .workbuddy/m01/tieba_raw.json
"""

import argparse
import json
import os
import re
import time
import urllib.parse
from datetime import datetime

from playwright.sync_api import sync_playwright

import config

OUT = ".workbuddy/m01/tieba_raw.json"
STATE = ".workbuddy/browser_state.json"
HOT_API = "https://tieba.baidu.com/hottopic/browse/topicList"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

PROVINCES = {
    "北京", "上海", "天津", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江", "江苏", "浙江",
    "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东", "海南", "四川", "贵州",
    "云南", "陕西", "甘肃", "青海", "台湾", "内蒙古", "广西", "西藏", "宁夏", "新疆", "香港", "澳门",
    "海外", "其他", "中国台湾", "中国香港", "中国澳门",
}
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2})")
ID_RE = re.compile(r"[?&]id=([^&]+)")
FLOOR_RE = re.compile(r"第(\d+)楼")


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def cookie_pairs():
    """解析 .env 的 TIEBA_COOKIE（k=v; k=v），不打印内容。"""
    raw = config.get("TIEBA_COOKIE") or ""
    out = []
    for part in raw.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            k, v = k.strip(), v.strip()
            if k:
                out.append((k, v))
    return out


def new_context(browser):
    kw = {"locale": "zh-CN", "user_agent": UA}
    if os.path.exists(STATE):
        kw["storage_state"] = STATE
    ctx = browser.new_context(**kw)
    pairs = cookie_pairs()
    if pairs:
        # 同一份 Cookie 同时挂到 tieba.baidu.com 与 .baidu.com，覆盖列表/帖子/热榜接口
        ck = [{"name": k, "value": v, "domain": "tieba.baidu.com", "path": "/"} for k, v in pairs]
        ck += [{"name": k, "value": v, "domain": ".baidu.com", "path": "/"} for k, v in pairs]
        try:
            ctx.add_cookies(ck)
        except Exception as e:
            print("  [warn] 注入 Cookie 失败:", e)
    return ctx


def pick_ip(tokens):
    for t in tokens:
        t = (t or "").strip()
        if t in PROVINCES:
            return t
    return ""


def parse_date_ip(desc_text, fallback_span):
    """拆出日期（只到天）与 IP 属地。

    贴吧页面日期规则：近 1 年内显示 "2023-10-17" 或 "MM-DD"（如 04-08，不带年），
    更近的显示 "HH:MM" 或相对时间。这里把能解析的都归一到 YYYY-MM-DD。
    """
    date = ""
    tokens = [t.strip() for t in re.split(r"\s+", (desc_text or "").strip()) if t.strip()]
    now = datetime.now()
    for t in tokens:
        m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", t)
        if m:
            date = t
            break
        m = re.match(r"^(\d{1,2})-(\d{1,2})$", t)
        if m:
            mo, dy = int(m.group(1)), int(m.group(2))
            if 1 <= mo <= 12 and 1 <= dy <= 31:
                year = now.year if mo <= now.month else now.year - 1
                date = f"{year}-{mo:02d}-{dy:02d}"
                break
        if t in ("今天", "昨天", "前天"):
            off = {"今天": 0, "昨天": 1, "前天": 2}[t]
            dt = datetime.fromtimestamp(now.timestamp() - off * 86400)
            date = dt.strftime("%Y-%m-%d")
            break
        m = re.match(r"^(\d+)\s*(分钟|小时)前$", t)
        if m:
            n = int(m.group(1))
            dt = datetime.fromtimestamp(now.timestamp() - n * (60 if m.group(2) == "分钟" else 3600))
            date = dt.strftime("%Y-%m-%d")
            break
        if re.match(r"^\d{1,2}:\d{2}$", t):
            date = now.strftime("%Y-%m-%d")
            break
    ip = pick_ip(tokens) or pick_ip(fallback_span or [])
    return date, ip


def hot_topics(ctx, limit=5, timeout=30000):
    """热榜话题（话题榜 JSON：topic_id / topic_name / discuss_num / abstract）。"""
    try:
        r = ctx.request.get(HOT_API, timeout=timeout)
        d = r.json()
        lst = ((d.get("data") or {}).get("bang_topic") or {}).get("topic_list") or []
    except Exception as e:
        print("  [warn] 拉热榜失败:", type(e).__name__, str(e)[:80])
        return []
    items = []
    for t in lst[:limit]:
        try:
            discuss = int(t.get("discuss_num") or 0)
        except Exception:
            discuss = 0
        items.append({
            "topic_id": str(t.get("topic_id") or ""),
            "topic_name": (t.get("topic_name") or "").strip(),
            "discuss_num": discuss,
            "abstract": (t.get("abstract") or "").strip()[:120],
        })
    return items


def list_thread_links(pg, url, limit=5):
    """从列表/话题页收集 /p/<tid> 链接（按出现顺序去重）。"""
    try:
        pg.goto(url, wait_until="domcontentloaded", timeout=40000)
        pg.wait_for_timeout(1800)
    except Exception as e:
        print("  [warn] 打开失败", url[:70], type(e).__name__)
        return []
    hrefs = pg.eval_on_selector_all("a[href*='/p/']", "els => els.map(e => e.getAttribute('href') || '')")
    tids = []
    for h in hrefs:
        m = re.search(r"/p/(\d{4,})", h or "")
        if m and m.group(1) not in tids:
            tids.append(m.group(1))
        if len(tids) >= limit:
            break
    return tids


EXTRACT_JS = """() => {
  const T = e => (e ? (e.innerText || '') : '').trim();
  const titleEl = document.querySelector('.pb-title');
  const mainWrap = document.querySelector('.image-text .pb-content-wrap') || document.querySelector('.pb-content-wrap');
  const mainA = document.querySelector('.image-text .name-info-link');
  const mainDesc = document.querySelector('.image-text .desc-info');
  const imageText = document.querySelector('.image-text');
  const comments = [...document.querySelectorAll('.pb-comment-item')].map(el => {
    const a = el.querySelector('.name-info-link');
    const contentEl = el.querySelector('.pb-rich-text');
    const dl = [...el.querySelectorAll('.comment-desc-left span')].map(s => T(s));
    const dr = [...el.querySelectorAll('.comment-desc-right span')].map(s => T(s));
    return {
      id: el.getAttribute('data-id') || '',
      name: T(a).split('\\n')[0].trim(),
      href: a ? (a.getAttribute('href') || '') : '',
      content: T(contentEl),
      full: T(el).slice(0, 800),
      dl, dr
    };
  });
  return {
    title: T(titleEl) || (document.title || '').replace('-百度贴吧', ''),
    mainAuthor: T(mainA).split('\\n')[0].trim(),
    mainHref: mainA ? (mainA.getAttribute('href') || '') : '',
    mainDesc: T(mainDesc),
    mainContent: T(mainWrap) || T(imageText),
    comments
  };
}"""


def scroll_more(pg):
    pg.evaluate("""() => {
      for (const e of document.querySelectorAll('.pc-pb-box.styled-scrollbar.deep, .left-content.styled-scrollbar, .pc-pb-reply-list')) {
        e.scrollTop = e.scrollHeight;
      }
      window.scrollTo(0, document.body.scrollHeight);
    }""")


def parse_thread(pg, url, max_replies=20, max_scrolls=12):
    """打开帖子页，解析主贴 + 滚动累积回复楼层。"""
    pg.goto(url, wait_until="domcontentloaded", timeout=45000)
    pg.wait_for_timeout(2200)
    seen = {}
    order = []
    last = None
    try:
        first = pg.evaluate(EXTRACT_JS)
    except Exception as e:
        print("  [warn] 解析失败", url[-24:], type(e).__name__)
        return None, []
    main = first
    stale = 0
    for step in range(max_scrolls):
        cur = first if step == 0 else pg.evaluate(EXTRACT_JS)
        new = 0
        for c in cur.get("comments", []):
            key = c.get("id") or (c.get("full") or "")[:40]
            if key and key not in seen:
                seen[key] = c
                order.append(key)
                new += 1
        if len(seen) >= max_replies:
            break
        if step > 0 and new == 0:
            stale += 1
            if stale >= 2:
                break
        else:
            stale = 0
        scroll_more(pg)
        pg.wait_for_timeout(950)
    return main, [seen[k] for k in order][:max_replies]


def rows_from_thread(main, comments, tid, board, source):
    url = f"https://tieba.baidu.com/p/{tid}"
    title = (main.get("title") or "").strip()
    ts = now_str()

    def uid_of(href):
        m = ID_RE.search(href or "")
        return m.group(1) if m else ""

    def clean_fallback(item):
        """无 .pb-rich-text 时，从整段 innerText 去掉作者/头衔/楼层/日期/属地/点赞/回复等噪声。"""
        lines = [l.strip() for l in (item.get("full") or "").split("\n") if l.strip()]
        drop = set()
        if item.get("name"):
            drop.add(item["name"])
        noise = {"赞", "回复", "分享", "收藏", "举报", "展开", "收起"}
        keep = []
        for l in lines[1:]:
            if l in drop or l in noise or FLOOR_RE.fullmatch(l):
                continue
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{1,2}-\d{1,2}|\d{1,2}:\d{2}", l):
                continue
            if l in PROVINCES or l.isdigit():
                continue
            if re.fullmatch(r"(展开|收起)\s*\d*\s*条回复", l):
                continue
            keep.append(l)
        return " ".join(keep).strip()[:300]

    m_date, m_ip = parse_date_ip(main.get("mainDesc") or "", [])
    main_text = (main.get("mainContent") or "").strip()
    if title and main_text.startswith(title):
        main_text = main_text[len(title):].strip()
    rows = [{
        "native_id": f"{tid}-0", "platform": "tieba", "type": "post", "tid": tid, "floor": 0,
        "title": title, "board": board, "url": url, "text": main_text,
        "author_name": main.get("mainAuthor") or "", "author_uid": uid_of(main.get("mainHref")),
        "created_at": m_date, "ip_location": m_ip, "source": source, "collected_at": ts,
    }]
    used_floors = set()
    for c in comments:
        dl = c.get("dl") or []
        floor = None
        for x in dl:
            fm = FLOOR_RE.search(x or "")
            if fm:
                floor = int(fm.group(1))
                break
        tokens = [x for x in dl if x and not FLOOR_RE.search(x)]
        content = (c.get("content") or "").strip()
        # 图片楼/表情楼 content 为空时用清理后的整段文本兜底，避免丢数据
        if not content:
            content = clean_fallback(c)
        if not content and not floor:
            continue
        cid = c.get("id") or f"x{len(used_floors)}"
        key = floor if (floor is not None and floor not in used_floors) else cid
        used_floors.add(key)
        c_date, c_ip = parse_date_ip(" ".join(tokens), tokens)
        rows.append({
            "native_id": f"{tid}-{key}", "platform": "tieba", "type": "reply", "tid": tid,
            "floor": floor, "title": title, "board": board, "url": url, "text": content,
            "author_name": c.get("name") or "", "author_uid": uid_of(c.get("href")),
            "created_at": c_date, "ip_location": c_ip,
            "raw_text": c.get("full") or "", "source": source, "collected_at": ts,
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hot-topics", type=int, default=0, help="采集热榜前 N 个话题下的帖子")
    ap.add_argument("--bars", default="", help="指定吧名，逗号分隔，如 电影,抗压背锅")
    ap.add_argument("--query", default="", help="按关键词搜索帖子（贴吧搜索页 → 帖子 → 正文/回复）")
    ap.add_argument("--threads-per", type=int, default=3, help="每个话题/吧最多取几个帖子")
    ap.add_argument("--max-replies", type=int, default=20, help="每个帖子最多取多少条回复楼层")
    ap.add_argument("--sleep", type=float, default=1.2, help="翻页间隔秒数")
    args = ap.parse_args()

    if not args.hot_topics and not args.bars.strip() and not args.query.strip():
        args.hot_topics = 2
    pairs = cookie_pairs()
    print(f"贴吧采集：注入 Cookie {len(pairs)} 项 | 热榜话题 {args.hot_topics} | 吧 {args.bars or '-'} "
          f"| 搜索 {args.query or '-'} | 每源帖子 {args.threads_per} | 每帖回复上限 {args.max_replies}", flush=True)

    new_rows = []
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = new_context(browser)
        pg = ctx.new_page()
        # 热榜 → 话题页 → 帖子链接
        targets = []      # (tid, board, source)
        if args.hot_topics:
            topics = hot_topics(ctx, args.hot_topics)
            for t in topics:
                print(f"  热榜: {t['topic_name']}（讨论 {t['discuss_num']}）", flush=True)
                u = f"https://tieba.baidu.com/hottopic/browse/hottopic?topic_id={t['topic_id']}"
                tids = list_thread_links(pg, u, args.threads_per)
                for tid in tids:
                    targets.append((tid, t["topic_name"][:12], "hottopic"))
                time.sleep(args.sleep)
        # 关键词搜索 → 搜索页 → 帖子链接
        if args.query.strip():
            q = args.query.strip()
            print(f"  搜索: {q}", flush=True)
            u = "https://tieba.baidu.com/f/search/res?ie=utf-8&qw=" + urllib.parse.quote(q)
            tids = list_thread_links(pg, u, args.threads_per)
            if not tids:
                print("  搜索页未取到帖子链接（可能无结果或触发了验证）", flush=True)
            for tid in tids:
                targets.append((tid, f"搜索:{q[:10]}", "query"))
            time.sleep(args.sleep)

        # 指定吧 → 列表页 → 帖子链接
        for bar in [b.strip() for b in args.bars.split(",") if b.strip()]:
            print(f"  贴吧: {bar}", flush=True)
            u = "https://tieba.baidu.com/f?kw=" + urllib.parse.quote(bar)
            tids = list_thread_links(pg, u, args.threads_per)
            for tid in tids:
                targets.append((tid, bar, "bar"))
            time.sleep(args.sleep)

        # 去重
        dedup, seen_t = [], set()
        for tid, board, src in targets:
            if tid in seen_t:
                continue
            seen_t.add(tid)
            dedup.append((tid, board, src))
        print(f"  待抓帖子 {len(dedup)} 个", flush=True)

        for i, (tid, board, src) in enumerate(dedup, 1):
            url = f"https://tieba.baidu.com/p/{tid}"
            try:
                main, comments = parse_thread(pg, url, args.max_replies)
                if not main:
                    errors.append(tid)
                    continue
                rows = rows_from_thread(main, comments, tid, board, src)
                new_rows.extend(rows)
                title = (main.get("title") or "")[:24]
                print(f"  [{i}/{len(dedup)}] {tid} 主贴1 + 回复{len(rows) - 1} | {title}", flush=True)
            except Exception as e:
                errors.append(tid)
                print(f"  [{i}/{len(dedup)}] {tid} 失败 {type(e).__name__}: {str(e)[:60]}", flush=True)
            time.sleep(args.sleep)
        browser.close()

    # 合并已有数据（按 native_id 去重，新数据覆盖同 id）
    old = []
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding="utf-8"))
        except Exception:
            old = []
    by_id = {r.get("native_id"): r for r in old if r.get("native_id")}
    added = 0
    for r in new_rows:
        if r["native_id"] not in by_id:
            added += 1
        by_id[r["native_id"]] = r
    merged = list(by_id.values())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(merged, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    posts = [r for r in merged if r.get("type") == "post"]
    replies = [r for r in merged if r.get("type") == "reply"]
    authors = {r.get("author_uid") for r in merged if r.get("author_uid")}
    with_ip = sum(1 for r in merged if r.get("ip_location"))
    print(f"\n本次新增 {added} 条 | 累计 {len(merged)} 条（主贴 {len(posts)} / 回复 {len(replies)}）| "
          f"作者 {len(authors)} | 有 IP 属地 {with_ip} | 失败帖子 {len(errors)}")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
