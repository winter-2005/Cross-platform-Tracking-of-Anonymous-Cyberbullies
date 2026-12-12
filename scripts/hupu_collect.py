"""虎扑采集（M1 探测）：板块列表 → 帖子 → 主帖与回复文本。

只收文本、tid、板块、URL；作者解析先留空（页面把用户卡片和正文分开渲染，后续再补）。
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
BOARDS = [("bxj", "步行街主干道"), ("yingshi", "影视区")]
THREADS_PER_BOARD = 6
OUT = ".workbuddy/m01/hupu_raw.json"


def get(url):
    return requests.get(url, headers=UA, timeout=20, proxies={"http": None, "https": None})


def list_threads(board):
    r = get(f"https://bbs.hupu.com/{board}")
    if r.status_code != 200:
        return []
    tids = []
    seen = set()
    for m in re.finditer(r'href="/(\d{9,})\.html"', r.text):
        tid = m.group(1)
        if tid not in seen:
            seen.add(tid)
            tids.append(tid)
    return tids[:THREADS_PER_BOARD]


def get_thread(tid, board):
    r = get(f"https://bbs.hupu.com/{tid}.html")
    if r.status_code != 200:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""
    rows = []
    for i, b in enumerate(soup.select(".thread-content-detail")):
        text = b.get_text(" ", strip=True)
        if not text or len(text) < 5:
            continue
        rows.append({
            "native_id": f"{tid}-{i}",
            "tid": tid,
            "floor": i,
            "board": board,
            "title": title,
            "url": f"https://bbs.hupu.com/{tid}.html",
            "text": text,
            "author_uid": "",
            "created_at": "",
        })
    return rows


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    all_rows = []
    for board, name in BOARDS:
        tids = list_threads(board)
        print(f"{name}({board}) 帖子 {len(tids)} 个", flush=True)
        for tid in tids:
            rows = get_thread(tid, board)
            print(f"  {tid}: {len(rows)} 条", flush=True)
            all_rows.extend(rows)
            time.sleep(1.5)

    # 去重
    seen, uniq = set(), []
    for r in all_rows:
        key = r["text"][:200]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)

    json.dump(uniq, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"总计 {len(uniq)} 条，输出 {OUT}")


if __name__ == "__main__":
    main()
