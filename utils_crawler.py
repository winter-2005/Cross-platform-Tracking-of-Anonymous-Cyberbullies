import time
import random
import requests
import os

# 常用浏览器 User-Agent 池
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.114 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.101 Safari/537.36"
]

def get_random_header():
    """生成随机 Header，模拟不同用户"""
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
    }

def random_sleep(min_seconds=1.0, max_seconds=3.0):
    """随机等待，模拟人类行为，防止触发频率限制"""
    sleep_time = random.uniform(min_seconds, max_seconds)
    time.sleep(sleep_time)

def parse_cookies_str(cookie_str):
    """
    将浏览器 Cookie 字符串 (key=value; key2=value2) 解析为字典
    """
    cookies = {}
    if not cookie_str:
        return cookies
    
    for item in cookie_str.split(';'):
        item = item.strip()
        if not item: continue
        if '=' in item:
            k, v = item.split('=', 1)
            cookies[k.strip()] = v.strip()
            
    return cookies

def fetch_with_retry(url, headers=None, cookies=None, retries=3, timeout=15):
    """带重试机制的请求函数"""
    if headers is None:
        headers = get_random_header()
    
    for i in range(retries):
        try:
            random_sleep(1, 2)
            resp = requests.get(url, headers=headers, cookies=cookies, timeout=timeout)
            if resp.status_code == 200:
                return resp
            elif resp.status_code in [403, 404]:
                print(f"[Warn] 请求被拒绝或未找到 ({resp.status_code}): {url}")
                return None
            else:
                print(f"[Warn] 请求返回状态码 {resp.status_code}，正在重试 ({i+1}/{retries})...")
        except requests.exceptions.ReadTimeout:
            print(f"[Error] 请求超时 (Timeout={timeout}s)，正在重试 ({i+1}/{retries})...")
        except Exception as e:
            print(f"[Error] 请求发生异常: {type(e).__name__}: {e}")
            
        random_sleep(2, 5)
        
    return None
