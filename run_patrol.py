import config  # 统一读取 .env，勿删
import time
import subprocess
import os
import sys
from datetime import datetime

def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}")

def run_ingestion(platform, subreddit=None):
    env = os.environ.copy()
    env["PLATFORM"] = platform
    if subreddit:
        env["SUBREDDIT"] = subreddit
    # 强制开启 Reddit 真实抓取
    if platform == "reddit":
        env["REDDIT_PUBLIC"] = "1"
        
    # 为贴吧爬虫配置 Cookie (从环境变量或硬编码)
    if platform == "tieba":
        # 用户提供的 Cookie
        env["TIEBA_COOKIE"] = os.environ.get("TIEBA_COOKIE", "")
        env["TIEBA_NAME"] = "python" # 默认抓取 Python 吧
        
    log(f"🚀 开始执行抓取任务: {platform} " + (f"(r/{subreddit})" if subreddit else ""))
    
    try:
        # 调用 ingestion_demo.py
        result = subprocess.run(
            [sys.executable, "ingestion_demo.py"],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        
        if result.returncode == 0:
            output = result.stdout
            
            # 只有在发现错误信息时才打印详细输出
            if "[Warn]" in output or "[Error]" in output:
                print(output)
            
            if "written_to_supabase" in output:
                lines = output.strip().split("\n")
                last_line = lines[-1]
                try:
                    import json
                    res = json.loads(last_line)
                    count = res.get("count", 0)
                    log(f"✅ 任务完成: 成功处理 {count} 条数据")
                    
                    # 统计网暴数量
                    cyberbully_count = sum(1 for r in res.get("results", []) if r.get("prediction") == "网暴")
                    if cyberbully_count > 0:
                        log(f"⚠️  警告: 发现 {cyberbully_count} 条疑似网暴言论！")
                    else:
                        log(f"🛡️  暂未发现网暴言论")
                        
                except Exception as json_err:
                    log(f"✅ 任务完成 (但 JSON 解析失败: {json_err})")
            else:
                log(f"✅ 任务完成 (无结构化输出)")
                
            # 检查是否有跳过重复数据的日志
            if "[Info] 已跳过" in output:
                for line in output.split("\n"):
                    if "[Info] 已跳过" in line:
                        log(f"ℹ️  {line.strip()}")
        else:
            log(f"❌ 任务失败: return code {result.returncode}")
            log(f"--- 标准输出 ---\n{result.stdout}")
            log(f"--- 错误输出 ---\n{result.stderr}")
            
    except Exception as e:
        log(f"❌ 执行异常: {e}")
        import traceback
        traceback.print_exc()

def main():
    # 配置
    INTERVAL_SECONDS = 600  # 每 10 分钟运行一次
    
    log("=== 🛡️  网暴追踪自动巡逻系统启动 ===")
    log(f"巡逻间隔: {INTERVAL_SECONDS} 秒")
    
    while True:
        # 1. 抓取 V2EX (高质量中文对照组)
        run_ingestion("v2ex")
        
        time.sleep(10)
        
        # 2. 抓取 Reddit (China_irl)
        run_ingestion("reddit", "China_irl")
        
        time.sleep(10)
        
        # 3. 抓取微博 (网络暴力关键词)
        run_ingestion("weibo")
        
        time.sleep(10)
        
        # 4. 抓取贴吧 (Python吧) - 注意：这里硬编码了贴吧名，实际可能需要动态配置
        # Cookie 已在环境变量中配置，或在 run_ingestion 内部处理
        run_ingestion("tieba")
        
        # 5. 自动运行图分析引擎以计算 risk_score 和 spread_score
        log("🔄 正在运行图分析引擎 (计算风险与传播力)...")
        try:
            subprocess.run([sys.executable, "graph_engine.py"], capture_output=True)
            log("✅ 图分析引擎执行完毕")
        except Exception as e:
            log(f"❌ 图分析引擎执行失败: {e}")

        log(f"😴 休眠 {INTERVAL_SECONDS} 秒...")
        time.sleep(INTERVAL_SECONDS)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("\n🛑 巡逻系统已停止")
