"""一键启动：起后端 → 等就绪 → 打开研判台。

用法：
    python start.py            # 默认 8000 端口
    python start.py --port 8011
"""

import argparse
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser


def check_env():
    missing = []
    if not os.path.exists(".env"):
        missing.append(".env（平台 Cookie / GLM Key）")
    if not os.path.exists("supabase_config.json") and not os.getenv("SUPABASE_URL"):
        missing.append("supabase_config.json")
    return missing


def wait_ready(url, timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(1.5)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()

    miss = check_env()
    if miss:
        print("缺少配置：" + "、".join(miss))
        print("先复制 .env.example 为 .env 并填好，再启动。")
        return 1

    base = f"http://127.0.0.1:{args.port}"
    # 端口上已有健康服务时不再起第二个实例（避免后台巡检双份并发写数据文件）
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=2) as r:
            if r.status == 200:
                print(f"已有服务在运行：{base}，直接打开页面")
                webbrowser.open(base + "/home.html")
                return 0
    except Exception:
        pass
    print(f"启动后端：{base}")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend_api:app",
         "--host", "127.0.0.1", "--port", str(args.port)],
    )
    try:
        if wait_ready(base + "/api/funnel"):
            print("就绪，打开研判台")
            webbrowser.open(base + "/home.html")
        else:
            print("后端启动超时，请查看日志")
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        print("\n已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
