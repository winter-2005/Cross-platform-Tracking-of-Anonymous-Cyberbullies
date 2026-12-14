"""平台连通自检：Cookie 是否真正生效。

用法：python probe_platforms.py
不打印 Cookie 内容，只给状态与失败原因。
"""
import re
import requests
import config

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}


def probe_weibo():
    ck = config.get("WEIBO_COOKIE") or ""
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
    ck = config.get("TIEBA_COOKIE") or ""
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
