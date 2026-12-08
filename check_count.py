import config  # 统一读取 .env，勿删
import os
import json
import requests

def count_rows():
    print("正在连接 Supabase 查询当前数据总量...")
    
    # 1. 加载配置
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY"))
    
    if not url or not key:
        cfg_path = os.path.join(os.getcwd(), "supabase_config.json")
        if os.path.isfile(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                url = (cfg.get("SUPABASE_URL", "") or "").rstrip("/")
                key = (cfg.get("SUPABASE_SECRET_KEY") or cfg.get("SUPABASE_SERVICE_ROLE_KEY") or cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("SUPABASE_ANON_KEY"))
    
    if not url or not key:
        print("错误: 未找到 Supabase 配置 (环境变量或配置文件)")
        return

    # 2. 查询总数 (使用 HEAD 请求和 Range header)
    table = "model_outputs"
    api = f"{url}/rest/v1/{table}"
    
    headers = {
        "apikey": key,
        "Range-Unit": "items",
        "Prefer": "count=exact" # 请求精确计数
    }
    
    try:
        # 使用 GET 请求配合 count=exact 和 limit=0 只获取总数
        resp = requests.get(f"{api}?select=*", headers=headers, params={"limit": 1, "select": "id"})
        
        # Supabase (PostgREST) 在 Content-Range 响应头中返回总数
        # 格式: 0-0/123 (其中 123 是总数)
        content_range = resp.headers.get("Content-Range")
        
        if content_range:
            total = content_range.split("/")[-1]
            print(f"\n✅ 查询成功！")
            print(f"📊 数据库表 '{table}' 当前总行数: 【 {total} 】")
            if total == "*":
                 print("   (无法获取精确计数，可能是权限原因或表为空)")
            elif int(total) > 100:
                 print("\n💡 提示: 如果你在 Supabase 网页控制台只能看到 100 条，")
                 print("   那是因为网页底部默认每页只显示 100 条。")
                 print("   请在网页底部寻找 'Rows per page' 下拉框修改显示数量，或者点击下一页。")
        else:
            print("查询响应中未包含计数信息，请检查表权限。")
            print("Status Code:", resp.status_code)
            print("Response:", resp.text)
            
    except Exception as e:
        print(f"查询出错: {e}")

if __name__ == "__main__":
    count_rows()
