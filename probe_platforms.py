"""平台连通自检：Cookie 是否真正生效。

用法：python probe_platforms.py
不打印 Cookie 内容，只给状态与失败原因。
"""
import json
import re
import requests
import config

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}


def state_cookie(site):
    try:
        st = json.load(open(".workbuddy/browser_state.json", encoding="utf-8"))
        ck = {c["name"]: c["value"] for c in st.get("cookies", []) if site in c["domain"]}
        return "; ".join(f"{k}={v}" for k, v in ck.items())
    except Exception:
        return ""


def probe_weibo():
    ck = state_cookie("weibo") or config.get("WEIBO_COOKIE") or ""
    if not ck:
        return False, "未配置 WEIBO_COOKIE"
    h = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
                      "AppleWebKit/605.1.15 Mobile/15E148", "Cookie": ck}
    try:
        r = requests.get("https://m.weibo.cn/api/config", headers=h, timeout=15,
                         proxies={"http": None, "https": None})
        d = r.json().get("data", {})
        if not d.get("login"):
            return False, "接口返回 login=false：Cookie 已失效或缺少 SUB/MLOGIN"
        return True, f"登录 uid={d.get('uid')}"
    except Exception as e:
        return False, f"请求异常 {type(e).__name__}（可能被风控或网络不通）"


def probe_tieba():
    """贴吧连通性：注入 .env Cookie 后用浏览器打开列表页 + 帖子页，确认正文/回复可见。"""
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return False, "未安装 playwright"
    try:
        raw = config.get("TIEBA_COOKIE") or ""
        pairs = [kv.split("=", 1) for kv in raw.split(";") if "=" in kv]
        kw = {"locale": "zh-CN",
              "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
        import os
        if os.path.exists(".workbuddy/browser_state.json"):
            kw["storage_state"] = ".workbuddy/browser_state.json"
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            ctx = b.new_context(**kw)
            if pairs:
                ck = [{"name": k.strip(), "value": v.strip(), "domain": "tieba.baidu.com", "path": "/"} for k, v in pairs]
                ck += [{"name": k.strip(), "value": v.strip(), "domain": ".baidu.com", "path": "/"} for k, v in pairs]
                ctx.add_cookies(ck)
            pg = ctx.new_page()
            pg.goto("https://tieba.baidu.com/f?kw=%E7%94%B5%E5%BD%B1",
                    wait_until="domcontentloaded", timeout=30000)
            pg.wait_for_timeout(1500)
            links = pg.eval_on_selector_all("a[href*='/p/']", "els => els.map(e => e.getAttribute('href') || '')")
            tids = []
            for h in links:
                m = re.search(r"/p/(\d{6,})", h)
                if m and m.group(1) not in tids:
                    tids.append(m.group(1))
            if not tids:
                b.close()
                return False, "列表页无帖子链接（未登录或被风控）"
            pg.goto("https://tieba.baidu.com/p/" + tids[0], wait_until="domcontentloaded", timeout=40000)
            pg.wait_for_timeout(2200)
            body = pg.inner_text("body")
            title = pg.title()
            has_post = bool(pg.query_selector(".pb-title")) and bool(pg.query_selector(".pb-content-wrap"))
            n_reply = pg.locator(".pb-comment-item").count()
            logged = "登录探索更多内容" not in body and "登录" not in body[:400]
            b.close()
        if has_post:
            return True, f"列表 {len(tids)} 帖；帖子页正文/回复可读（首屏回复 {n_reply} 条，登录={'是' if logged else '否'}）"
        return False, f"帖子页无正文（标题「{title[:20]}」）"
    except Exception as e:
        return False, f"浏览器验证失败 {type(e).__name__}: {str(e)[:60]}"


def main():
    checks = [("微博", probe_weibo), ("贴吧", probe_tieba)]
    ok_all = True
    for name, fn in checks:
        ok, msg = fn()
        ok_all &= ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {msg}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
