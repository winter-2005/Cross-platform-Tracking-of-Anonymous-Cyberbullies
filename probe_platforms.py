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
    # 贴吧对 requests/curl 的 TLS 指纹有风控，优先用浏览器会话验证真实可达性
    import os
    if os.path.exists(".workbuddy/browser_state.json"):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                b = p.chromium.launch(headless=True)
                ctx = b.new_context(storage_state=".workbuddy/browser_state.json", locale="zh-CN")
                pg = ctx.new_page()
                pg.goto("https://tieba.baidu.com/f?kw=%E7%94%B5%E5%BD%B1",
                        wait_until="domcontentloaded", timeout=30000)
                pg.wait_for_timeout(1500)
                n = pg.eval_on_selector_all("a[href*='/p/']", "e=>e.length")
                title = pg.title()
                b.close()
            if n >= 5:
                return True, f"浏览器会话可达，{n} 个帖子链接，标题「{title[:20]}」"
            return False, f"浏览器打开但无帖子链接（{title[:20]}）"
        except Exception as e:
            return False, f"浏览器验证失败 {type(e).__name__}"
    ck = state_cookie("tieba") or config.get("TIEBA_COOKIE") or ""
    if not ck:
        return False, "未配置 TIEBA_COOKIE"
    h = {**UA, "Cookie": ck, "Referer": "https://tieba.baidu.com/"}
    try:
        r = requests.get("https://tieba.baidu.com/f?kw=%E7%94%B5%E5%BD%B1",
                         headers=h, timeout=20, proxies={"http": None, "https": None})
        body, url, code = r.text, r.url, r.status_code
    except Exception:
        # 本机 requests 对百度域名的 TLS 握手不稳定，退回 curl（同一网络路径）
        import subprocess
        out = subprocess.run(
            ["curl", "-sS", "--noproxy", "*", "-m", "20", "-A", UA["User-Agent"],
             "-H", "Cookie: " + ck, "-H", "Referer: https://tieba.baidu.com/",
             "-w", "\n__HTTP__%{http_code}__%{url_effective}", 
             "https://tieba.baidu.com/f?kw=%E7%94%B5%E5%BD%B1"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore",
        )
        body = out.stdout
        m = re.search(r"__HTTP__(\d+)__(.*)$", body, re.S)
        code = int(m.group(1)) if m else 0
        url = m.group(2).strip() if m else ""
        body = body[:m.start()] if m else body
    if code != 200:
        return False, f"HTTP {code}（{url[:50]}）"
    title = re.search(r"<title>([^<]*)", body)
    title = title.group(1).strip() if title else ""
    tids = re.findall(r"/p/(\d{6,})", body)
    if "passport" in url:
        return False, f"被重定向到登录页（{url[:60]}）"
    if not tids:
        return False, f"无帖子链接：返回 {len(body)} 字节，标题「{title}」，未登录或被风控"
    return True, f"列表正常，{len(tids)} 个帖子链接，标题「{title}」"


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
