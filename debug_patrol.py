import config  # 统一读取 .env，勿删
import os
import sys
import subprocess

def run_task(platform, env_vars={}):
    print(f"\n{'='*20} Testing {platform} {'='*20}")
    env = os.environ.copy()
    env["PLATFORM"] = platform
    env.update(env_vars)
    
    # 强制显示所有输出
    cmd = [sys.executable, "ingestion_demo.py"]
    
    try:
        result = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        print("STDOUT:", result.stdout)
        print("STDERR:", result.stderr)
    except Exception as e:
        print(f"Execution failed: {e}")

if __name__ == "__main__":
    # 1. Test Reddit
    run_task("reddit", {"SUBREDDIT": "China_irl", "REDDIT_PUBLIC": "1"})

    # 2. Test Weibo
    run_task("weibo", {"KEYWORD": "网络暴力"})

    # 3. Test Tieba
    cookie = os.environ.get("TIEBA_COOKIE", "")
    run_task("tieba", {"TIEBA_NAME": "python", "TIEBA_COOKIE": cookie})
