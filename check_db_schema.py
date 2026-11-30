import requests
import os
import json

def get_supabase_config():
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY"))
    if not url or not key:
        cfg_path = os.path.join(os.getcwd(), "supabase_config.json")
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                url = cfg.get("SUPABASE_URL", "").rstrip("/")
                key = (cfg.get("SUPABASE_SECRET_KEY") or cfg.get("SUPABASE_SERVICE_ROLE_KEY") or cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("SUPABASE_ANON_KEY"))
    return url, key

url, key = get_supabase_config()
if not url or not key:
    print("Config missing.")
else:
    api = f"{url}/rest/v1/model_outputs?select=*&limit=1"
    headers = {"apikey": key}
    resp = requests.get(api, headers=headers)
    if resp.status_code == 200:
        data = resp.json()
        if data:
            record = data[0]
            print("最近一条记录的列名:", list(record.keys()))
            if "style_vector" in record:
                print("✅ 找到 style_vector 列!")
                if record["style_vector"]:
                    print(f"✅ 向量已存入 (维度: {len(record['style_vector'])})")
                else:
                    print("⚠️ style_vector 列存在，但内容为空。")
            else:
                print("❌ 未找到 style_vector 列。请运行 add_columns.sql 脚本更新数据库结构。")
        else:
            print("数据库中没有记录。")
    else:
        print(f"Error: {resp.status_code} - {resp.text}")
