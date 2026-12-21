"""一键话题采集：按关键词到所有支持平台采集并入库（虎扑 / 微博 / 贴吧）。

- 虎扑：Playwright 打开 bbs.hupu.com/search?q= → 帖子链接 → scripts/hupu_collect.parse_thread
        → 合并进 .workbuddy/m01/hupu_raw.json（按 native_id 去重）
- 微博：调用 weibo_collect.py --queries <q>（Cookie 失效会明确失败，不影响其它平台）
- 贴吧：调用 tieba_collect.py --query <q>（搜索页 → 帖子正文 + 回复）

输出：各平台 raw 文件（合并入库）+ .workbuddy/m01/topic_collect_last.json（本次回显摘要）
用法：python topic_collect.py --query "库里" --threads 2 --replies 10 --pages 1
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
HUPU = ".workbuddy/m01/hupu_raw.json"
WEIBO = ".workbuddy/m01/weibo_raw.json"
TIEBA = ".workbuddy/m01/tieba_raw.json"
OUT = ".workbuddy/m01/topic_collect_last.json"
STATE = ".workbuddy/browser_state.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def count_rows(path):
    try:
        return len(json.load(open(path, encoding="utf-8")))
    except Exception:
        return 0


def tail_line(text, n=3, maxlen=260):
    lines = [x.strip() for x in (text or "").splitlines() if x.strip()]
    return " | ".join(lines[-n:])[-maxlen:]


def run_child(args, timeout=420):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, "-u"] + args, cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="ignore", timeout=timeout)
        return p.returncode, (p.stdout or ""), (p.stderr or ""), round(time.time() - t0, 1)
    except subprocess.TimeoutExpired:
        return -9, "", "timeout", round(time.time() - t0, 1)
    except Exception as e:
        return -1, "", f"{type(e).__name__}: {e}", round(time.time() - t0, 1)


def merge_rows(path, rows, key="native_id"):
    old = []
    if os.path.exists(path):
        try:
            old = json.load(open(path, encoding="utf-8"))
        except Exception:
            old = []
    by = {r.get(key): r for r in old if r.get(key)}
    new = 0
    for r in rows:
        k = r.get(key)
        if not k:
            continue
        if k not in by:
            new += 1
            by[k] = r
    merged = list(by.values())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(merged, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return new, len(merged)


def collect_hupu(query, threads, sleep=0.8):
    try:
        from playwright.sync_api import sync_playwright
        if os.path.join(ROOT, "scripts") not in sys.path:
            sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from hupu_collect import parse_thread
    except Exception as e:
        return {"platform": "虎扑", "key": "hupu", "ok": False, "new": 0,
                "detail": f"依赖不可用：{type(e).__name__}: {e}"}
    tids = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            kw = {"locale": "zh-CN", "user_agent": UA}
            if os.path.exists(STATE):
                kw["storage_state"] = STATE
            ctx = b.new_context(**kw)
            pg = ctx.new_page()
            url = "https://bbs.hupu.com/search?q=" + urllib.parse.quote(query)
            pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(2200)
            hrefs = pg.eval_on_selector_all(
                "a[href*='bbs.hupu.com/']", "els => els.map(e => e.getAttribute('href') || '')")
            for h in hrefs:
                m = re.search(r"(?:bbs\.hupu\.com/|^/)(\d{9,})\.html", h or "")
                if m and m.group(1) not in tids:
                    tids.append(m.group(1))
                if len(tids) >= threads:
                    break
            b.close()
    except Exception as e:
        return {"platform": "虎扑", "key": "hupu", "ok": False, "new": 0,
                "detail": f"搜索页打开失败：{type(e).__name__}: {str(e)[:80]}"}
    if not tids:
        return {"platform": "虎扑", "key": "hupu", "ok": True, "new": 0,
                "detail": "搜索页未取到帖子链接（可能无结果）；未新增"}
    rows = []
    ok_threads = 0
    for i, tid in enumerate(tids):
        try:
            rs = parse_thread(tid, "搜索:" + query[:10])
            if rs:
                ok_threads += 1
                rows.extend(rs)
        except Exception as e:
            print(f"  [hupu] {tid} 解析失败 {type(e).__name__}", flush=True)
        if i < len(tids) - 1:
            time.sleep(sleep)
    new, total = merge_rows(HUPU, rows)
    print(f"  [虎扑] 搜索「{query}」取 {len(tids)} 帖，抓到 {len(rows)} 条，新增 {new}（累计 {total}）", flush=True)
    return {"platform": "虎扑", "key": "hupu", "ok": True, "new": new,
            "detail": f"搜索取 {len(tids)} 帖 / 抓到 {len(rows)} 条 / 新增 {new}（累计 {total}）"}


def collect_weibo(query, pages, replies, comments, sleep=0.8):
    before = count_rows(WEIBO)
    args = [os.path.join(ROOT, "weibo_collect.py"), "--queries", query, "--pages", str(pages)]
    if comments > 0:
        args += ["--comments", str(comments), "--max-comment-posts", str(max(1, replies))]
    rc, out, err, sec = run_child(args)
    after = count_rows(WEIBO)
    new = max(0, after - before)
    if rc != 0:
        detail = tail_line(out + "\n" + err, 3, 220) or f"退出码 {rc}"
        print(f"  [微博] 失败：{detail}", flush=True)
        return {"platform": "微博", "key": "weibo", "ok": False, "new": new, "detail": detail}
    detail = f"新增 {new} 条（累计 {after} 条），{sec}s"
    print(f"  [微博] {detail}", flush=True)
    return {"platform": "微博", "key": "weibo", "ok": True, "new": new, "detail": detail}


def collect_tieba(query, threads, replies, sleep=0.8):
    before = count_rows(TIEBA)
    args = [os.path.join(ROOT, "tieba_collect.py"), "--query", query,
            "--threads-per", str(threads), "--max-replies", str(replies), "--sleep", str(sleep)]
    rc, out, err, sec = run_child(args, timeout=480)
    after = count_rows(TIEBA)
    new = max(0, after - before)
    if rc != 0:
        detail = tail_line(out + "\n" + err, 3, 220) or f"退出码 {rc}"
        print(f"  [贴吧] 失败：{detail}", flush=True)
        return {"platform": "贴吧", "key": "tieba", "ok": False, "new": new, "detail": detail}
    detail = f"搜索「{query}」新增 {new} 条（累计 {after} 条），{sec}s"
    print(f"  [贴吧] {detail}", flush=True)
    return {"platform": "贴吧", "key": "tieba", "ok": True, "new": new, "detail": detail}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", required=True, help="话题关键词")
    ap.add_argument("--platforms", default="hupu,weibo,tieba")
    ap.add_argument("--threads", type=int, default=2, help="虎扑/贴吧最多取几个帖子")
    ap.add_argument("--replies", type=int, default=10, help="贴吧每帖回复上限")
    ap.add_argument("--pages", type=int, default=1, help="微博搜索页数")
    ap.add_argument("--comments", type=int, default=2, help="每条微博抓前 K 条热评（0=不抓）")
    ap.add_argument("--sleep", type=float, default=0.8)
    args = ap.parse_args()
    q = args.query.strip()
    plats = [x.strip().lower() for x in args.platforms.split(",") if x.strip()]
    print(f"[topic] 一键话题采集：{q} | 平台 {plats} | 每平台帖数 {args.threads}", flush=True)

    results = []
    for pf in plats:
        try:
            if pf in ("hupu", "虎扑"):
                results.append(collect_hupu(q, args.threads, args.sleep))
            elif pf in ("weibo", "微博"):
                results.append(collect_weibo(q, args.pages, args.threads, args.comments, args.sleep))
            elif pf in ("tieba", "贴吧"):
                results.append(collect_tieba(q, args.threads, args.replies, args.sleep))
        except Exception as e:
            results.append({"platform": pf, "key": pf, "ok": False, "new": 0,
                            "detail": f"{type(e).__name__}: {e}"})
            print(f"  [{pf}] 异常 {type(e).__name__}: {e}", flush=True)

    total_new = sum(r.get("new", 0) for r in results)
    ok_cnt = sum(1 for r in results if r.get("ok"))
    summary = {
        "query": q, "generated_at": now_str(), "platforms": plats,
        "total_new": total_new, "ok_count": ok_cnt, "results": results,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(summary, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[topic] 汇总：成功 {ok_cnt}/{len(results)} 个平台，合计新增 {total_new} 条；"
          f"后续将自动进入话题/热度/预测/风险流水。", flush=True)


if __name__ == "__main__":
    main()
