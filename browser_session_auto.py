"""人工过验证（自动检测版）：弹出真实浏览器，登录/过滑块后自动保存会话。

不需要在终端按回车：脚本每 5 秒检查一次页面状态，两个站点都正常后自动保存并关闭。
用法：python browser_session_auto.py
"""

import time

from playwright.sync_api import sync_playwright

PROFILE = ".workbuddy/browser_profile"
STATE = ".workbuddy/browser_state.json"
TIEBA = "https://tieba.baidu.com/f?kw=%E7%94%B5%E5%BD%B1"
WEIBO = "https://m.weibo.cn/"
LIMIT = 15 * 60


def main():
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            PROFILE, headless=False, locale="zh-CN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
        )
        weibo = ctx.pages[0]
        try:
            weibo.goto(WEIBO, wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            print("[weibo] 打开失败", type(e).__name__)
        tieba = ctx.new_page()
        try:
            tieba.goto(TIEBA, wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            print("[tieba] 打开失败", type(e).__name__)

        print("浏览器已打开：请在窗口里登录微博、通过贴吧验证（最多等 15 分钟）", flush=True)
        t0 = time.time()
        w_ok = t_ok = False
        while time.time() - t0 < LIMIT:
            try:
                w_ok = bool(weibo.evaluate(
                    "() => fetch('/api/config',{credentials:'include'})"
                    ".then(r=>r.json()).then(d=>!!(d&&d.data&&d.data.login)).catch(()=>false)"
                ))
            except Exception:
                w_ok = False
            try:
                t_ok = tieba.evaluate(
                    "() => document.querySelectorAll(\"a[href*='/p/']\").length >= 10 "
                    "&& document.title.includes('吧')"
                )
            except Exception:
                t_ok = False
            print(f"  微博登录={w_ok} 贴吧列表={t_ok}（已等 {int(time.time()-t0)}s）", flush=True)
            if w_ok and t_ok:
                break
            time.sleep(5)

        ctx.storage_state(path=STATE)
        print(f"会话保存：{STATE} | 微博={w_ok} 贴吧={t_ok}", flush=True)
        ctx.close()


if __name__ == "__main__":
    main()
