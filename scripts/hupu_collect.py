"""虎扑采集（M1）：板块列表 → 帖子 → 主帖 + 回复，含作者/uid/时间/属地。

输出：.workbuddy/m01/hupu_raw.json
"""

import json
import os
import re
import time

import requests
from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
BOARDS = [
    ("bxj", "步行街主干道"),
    ("yingshi", "影视区"),
    ("all-nba", "篮球场"),
    ("all-soccer", "足球场"),
    ("all-ent", "娱乐圈"),
    ("all-digital", "数码区"),
    ("all-gg", "步行街·甘果"),
    ("all-gear", "装备区"),
]
THREADS_PER_BOARD = 8
MAX_REPLIES = 120
OUT = ".workbuddy/m01/hupu_raw.json"


def get(url):
    return requests.get(url, headers=UA, timeout=20, proxies={"http": None, "https": None})


def list_threads(board):
    r = get(f"https://bbs.hupu.com/{board}")
    if r.status_code != 200:
        return []
    seen, tids = set(), []
    for m in re.finditer(r'href="/(\d{9,})\.html"', r.text):
        tid = m.group(1)
        if tid not in seen:
            seen.add(tid)
            tids.append(tid)
    return tids[:THREADS_PER_BOARD]


def parse_thread(tid, board):
    r = get(f"https://bbs.hupu.com/{tid}.html")
    if r.status_code != 200:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""
    url = f"https://bbs.hupu.com/{tid}.html"
    rows = []

    # 主帖
    main = soup.select_one(".post-user_post-user-comp__3azJ2")
    if main:
        txt = main.get_text(" ", strip=True)
        m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", txt)
        rows.append({
            "native_id": f"{tid}-0", "tid": tid, "floor": 0, "board": board,
            "title": title, "url": url, "text": txt[:2000],
            "author_uid": "", "author_name": "楼主",
            "created_at": m.group(1) if m else "", "ip_location": "",
            "type": "post",
        })

    # 回复
    for i, box in enumerate(soup.select(".post-reply-list-container")):
        if i >= MAX_REPLIES:
            break
        info = box.select_one(".post-reply-list-user-info-top")
        head = info.get_text(" ", strip=True) if info else ""
        a = box.select_one('a[href*="my.hupu.com/"]')
        name = a.get_text(strip=True) if a else ""
        uid = ""
        if a:
            mm = re.search(r"my\.hupu\.com/(\d+)", a.get("href", ""))
            uid = mm.group(1) if mm else ""
        tm = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", head)
        if tm and not name:
            name = head.split(tm.group(1))[0].strip()
        ip = re.search(r"发布于\s*(\S+)", head)

        content = box.select_one(".thread-content-detail")
        if not content:
            continue
        text = content.get_text(" ", strip=True)
        if not text or len(text) < 5:
            continue
        rows.append({
            "native_id": f"{tid}-{i+1}", "tid": tid, "floor": i + 1, "board": board,
            "title": title, "url": url, "text": text[:2000],
            "author_uid": uid, "author_name": name,
            "created_at": tm.group(1) if tm else "",
            "ip_location": ip.group(1) if ip else "",
            "type": "reply",
        })
    return rows


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    all_rows = []
    for board, name in BOARDS:
        tids = list_threads(board)
        print(f"{name}({board}) 帖子 {len(tids)} 个", flush=True)
        for tid in tids:
            rows = parse_thread(tid, board)
            print(f"  {tid}: {len(rows)} 条", flush=True)
            all_rows.extend(rows)
            time.sleep(1.2)

    seen, uniq = set(), []
    for r in all_rows:
        key = (r["native_id"], r["text"][:150])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)

    json.dump(uniq, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    have_uid = sum(1 for r in uniq if r["author_uid"])
    have_time = sum(1 for r in uniq if r["created_at"])
    print(f"总计 {len(uniq)} 条 | 有 uid {have_uid}（{have_uid/len(uniq):.0%}）| 有时间 {have_time}（{have_time/len(uniq):.0%}）")
    print("输出:", OUT)


if __name__ == "__main__":
    main()
