"""M12 断网自检：确认页面只依赖本地文件，且断网也能渲染。

检查两件事：
1) HTML 里的 script/link 是否都是本地路径，且文件存在；
2) 用 Playwright 打开 file:// 页面，拦截一切外部请求，看关键数字是否渲染。
"""

import glob
import os
import re
import sys

from playwright.sync_api import sync_playwright

PAGES = ["大创网页/home.html", "大创网页/analysis.html", "大创网页/index.html", "大创网页/legal.html"]
LOCAL = re.compile(r'(?:src|href)="(\./[^"]+)"')


def check_refs():
    ok = True
    for p in PAGES:
        if not os.path.exists(p):
            print(f"  [skip] {p} 不存在")
            continue
        base = os.path.dirname(p)
        for ref in LOCAL.findall(open(p, encoding="utf-8").read()):
            target = os.path.normpath(os.path.join(base, ref))
            if not os.path.exists(target):
                print(f"  [缺失] {p} -> {ref}")
                ok = False
        ext = re.findall(r'<script[^>]+src="(https?://[^"]+)"', open(p, encoding="utf-8").read())
        if ext:
            print(f"  [外链] {p}: {ext[:2]}")
            ok = False
    print("引用检查:", "PASS" if ok else "FAIL")
    return ok


def render_offline():
    import pathlib
    url = pathlib.Path("大创网页/analysis.html").resolve().as_uri()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        ctx = b.new_context()
        blocked = []

        def route(r):
            if r.request.url.startswith(("http://", "https://")):
                blocked.append(r.request.url)
                r.abort()
            else:
                r.continue_()
        ctx.route("**/*", route)
        pg = ctx.new_page()
        pg.goto(url, wait_until="load")
        pg.wait_for_timeout(1500)
        k1 = pg.inner_text("#k1") if pg.query_selector("#k1") else "—"
        rows = pg.eval_on_selector_all("#tbody tr", "e=>e.length")
        b.close()
    print(f"离线渲染: KPI={k1} | 风险表 {rows} 行")
    if blocked:
        print(f"  被拦截的外部请求 {len(blocked)} 个（如 {blocked[0][:60]}）")
    ok = k1 not in ("—", "") and rows > 0
    print("离线渲染:", "PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    a = check_refs()
    b = render_offline()
    sys.exit(0 if (a and b) else 1)
