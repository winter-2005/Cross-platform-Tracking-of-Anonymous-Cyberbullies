"""一次性人工过验证：起一个可见浏览器，登录/过验证后保存会话。

用法：
    python browser_session.py            # 打开贴吧与微博，按提示操作
    python browser_session.py --only tieba

完成后生成 .workbuddy/browser_state.json，采集脚本复用它，不再依赖手工复制 Cookie。
"""

import argparse
import os

from playwright.sync_api import sync_playwright

STATE = ".workbuddy/browser_state.json"
URLS = {
    "tieba": "https://tieba.baidu.com/f?kw=%E7%94%B5%E5%BD%B1",
    "weibo": "https://m.weibo.cn/",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=list(URLS), help="只处理某个站点")
    args = ap.parse_args()
    targets = [args.only] if args.only else list(URLS)

    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(locale="zh-CN")
        pg = ctx.new_page()
        for site in targets:
            pg.goto(URLS[site], wait_until="domcontentloaded")
            print(f"\n[{site}] 已打开：{URLS[site]}")
            print("  请在浏览器里完成登录/滑块验证，确认能看到正常内容（帖子列表、微博首页）。")
            input("  完成后回到这里按回车继续…")
        ctx.storage_state(path=STATE)
        print(f"\n会话已保存：{STATE}")
        browser.close()


if __name__ == "__main__":
    main()
