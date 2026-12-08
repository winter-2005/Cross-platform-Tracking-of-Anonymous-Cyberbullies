"""配置自检：打印各项是否已填（不打印完整密钥）。

用法：
    python check_config.py          只看配置状态
    python check_config.py --ping   额外发一次最小请求，验证智谱 Key 能不能用
"""

import sys
import config


def print_table():
    rows = config.status()
    print("=" * 66)
    print("配置自检（只显示前缀，不显示完整值）")
    print("=" * 66)
    for r in rows:
        mark = "OK  " if r["ok"] else "缺失"
        print(f"[{mark}] {r['name']:<20} {r['value']:<24} {r['desc']}")
    print("-" * 66)
    return rows


def ping_glm():
    key = config.get_glm_key()
    if not key:
        print("[ping] 跳过：GLM_API_KEY 未填写")
        return
    try:
        import time
        import requests
    except ImportError as e:
        print("[ping] 跳过：缺少依赖", e)
        return

    url = config.get_glm_base_url() + "/chat/completions"
    payload = {
        "model": config.get_glm_model("text"),
        "messages": [{"role": "user", "content": "只回复两个字：可用"}],
        "max_tokens": 8,
        "temperature": 0.1,
    }
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    t0 = time.time()
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=30)
        cost = time.time() - t0
        if r.status_code == 200:
            data = r.json()
            text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            model = data.get("model", payload["model"])
            print(f"[ping] 成功：{model} 返回「{text.strip()[:20]}」，耗时 {cost:.1f}s")
        else:
            print(f"[ping] 失败：HTTP {r.status_code} {r.text[:200]}")
            if "1302" in r.text:
                print("       1302 = 并发/频率限制，说明 Key 有效，只是被限流")
            elif r.status_code == 401:
                print("       401 = Key 无效或没复制完整")
    except Exception as e:
        print(f"[ping] 异常：{type(e).__name__} {str(e)[:160]}")


def main():
    rows = print_table()

    required = {"SUPABASE_URL", "SUPABASE_KEY"}
    missing_required = [r["name"] for r in rows if r["name"] in required and not r["ok"]]
    missing_later = [
        r["name"] for r in rows
        if r["name"] not in required
        and r["name"] not in ("GLM_MODEL_TEXT", "GLM_MODEL_VISION")
        and not r["ok"]
    ]

    if missing_required:
        print("必需项缺失：" + ", ".join(missing_required))
        print("→ 检查 supabase_config.json 或 .env")
        return 1

    if missing_later:
        print("后续才用到的项（不影响现在开工）：" + ", ".join(missing_later))
        print("→ 按 .env 里的注释填写即可，M0 不需要它们")
    else:
        print("全部已配置。")

    if "--ping" in sys.argv:
        print("-" * 66)
        ping_glm()

    print("提示：.env 改完立即生效；但已经开着的进程要重开才会重新读。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
