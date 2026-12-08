"""统一配置入口。

所有密钥、Cookie、代理、模型名只从这里读，不要在别的文件里再写一份读取逻辑。

配置来源与优先级（从高到低）：
  1. 项目根目录的 .env          —— 唯一需要你手工维护的文件
  2. supabase_config.json       —— 只放 Supabase 的 URL 与 Key（已存在，保持不动）
  3. 进程已有的环境变量          —— 仅作兜底

为什么 .env 优先级最高：以前踩过坑，系统里残留的旧环境变量（或 set_cookies.bat）
会把新填的值盖掉，改了文件却不生效。这里让 .env 覆盖，避免“改了没生效”。

用法：
    import config
    key = config.get_glm_key()
    url, key = config.get_supabase()
"""

import os
import json
import socket
import urllib.parse

_ROOT = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_ROOT, ".env")
_SUPABASE_JSON = os.path.join(_ROOT, "supabase_config.json")

_loaded = False
_env_values = {}

# 官方免费名单（2026-12 价格页）：只有这两个模型输入/输出/缓存全免费
FREE_MODELS = {"glm-4.7-flash", "glm-4.6v-flash"}


def assert_free_model(name):
    """非白名单模型直接拒绝，避免误用付费接口。"""
    if name not in FREE_MODELS:
        raise RuntimeError(
            "拒绝调用非免费模型：%s（免费白名单：%s）" % (name, ", ".join(sorted(FREE_MODELS)))
        )


DEFAULTS = {
    "GLM_BASE_URL": "https://open.bigmodel.cn/api/paas/v4",
    "GLM_MODEL_TEXT": "glm-4.7-flash",
    "GLM_MODEL_VISION": "glm-4.6v-flash",
}


def _parse_env(path):
    """极简 .env 解析：KEY=VALUE，支持 # 注释、引号、export 前缀。"""
    data = {}
    if not os.path.exists(path):
        return data
    with open(path, "r", encoding="utf-8-sig", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.lower().startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            # 去掉成对的引号
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                v = v[1:-1]
            if k:
                data[k] = v
    return data


def _proxy_alive(proxy_url, timeout=0.3):
    """快速判断代理端口是否真的在监听。"""
    try:
        u = urllib.parse.urlparse(proxy_url if "://" in proxy_url else "http://" + proxy_url)
        host = u.hostname
        port = u.port or (443 if u.scheme == "https" else 80)
        if not host:
            return False
        s = socket.create_connection((host, port), timeout=timeout)
        s.close()
        return True
    except OSError:
        return False


def drop_dead_proxy():
    """环境里如果注入了一个已失效的代理端口，就把它清掉。

    背景：某些运行环境会临时注入 HTTP_PROXY/HTTPS_PROXY（端口每次不同，进程退出即失效）。
    残留下来会让所有 requests 请求报 ProxyError，而实际上直连是通的。
    这里只在“端口没在监听”时才清，活着的代理（如 Clash 7890）保持不动。
    """
    checked = set()
    for scheme in ("http", "https"):
        for name in (scheme.upper() + "_PROXY", scheme + "_proxy"):
            val = os.environ.get(name)
            if not val or val in checked:
                continue
            checked.add(val)
            if not _proxy_alive(val):
                for k in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
                    os.environ.pop(k, None)
                return True
    return False


def _ensure_no_proxy():
    """把这些域名加进 NO_PROXY：它们要么直连更快，要么必须直连（风控看 IP）。

    代理端口是运行环境临时注入的，会随进程消失；加进 NO_PROXY 后，
    即使代理挂了，这些请求也不会被拖死。
    """
    domains = [
        "supabase.co",
        "bigmodel.cn",
        "weibo.com", "weibo.cn",
        "baidu.com", "hupu.com", "newsmth.net",
    ]
    cur = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
    parts = [p.strip() for p in cur.split(",") if p.strip()]
    lowered = {p.lower() for p in parts}
    for d in domains:
        if d.lower() not in lowered:
            parts.append(d)
    value = ",".join(parts)
    os.environ["NO_PROXY"] = value
    os.environ["no_proxy"] = value


def load(force=False):
    """读取 .env 并写入 os.environ。幂等，可重复调用。"""
    global _loaded, _env_values
    if _loaded and not force:
        return _env_values
    _env_values = _parse_env(_ENV_PATH)
    for k, v in _env_values.items():
        if v != "":
            os.environ[k] = v
    drop_dead_proxy()
    _ensure_no_proxy()
    _loaded = True
    return _env_values


def get(name, default=""):
    load()
    v = os.environ.get(name, "")
    if v == "":
        v = DEFAULTS.get(name, default)
    return v


def get_int(name, default=0):
    try:
        return int(get(name, str(default)))
    except (TypeError, ValueError):
        return default


# ---------- Supabase ----------

def get_supabase():
    """返回 (url, key)。顺序：.env → supabase_config.json → 环境变量。"""
    load()
    url = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
    key = (
        os.environ.get("SUPABASE_SECRET_KEY")
        or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
        or ""
    )
    if (not url or not key) and os.path.exists(_SUPABASE_JSON):
        try:
            with open(_SUPABASE_JSON, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            url = url or (cfg.get("SUPABASE_URL", "") or "").rstrip("/")
            key = key or (
                cfg.get("SUPABASE_SECRET_KEY")
                or cfg.get("SUPABASE_SERVICE_ROLE_KEY")
                or cfg.get("SUPABASE_PUBLISHABLE_KEY")
                or cfg.get("SUPABASE_ANON_KEY")
                or ""
            )
        except Exception:
            pass
    return url, key


# ---------- 平台 Cookie / 代理 ----------

def get_weibo_cookie():
    return get("WEIBO_COOKIE")


def get_tieba_cookie():
    return get("TIEBA_COOKIE")


def get_reddit_proxy():
    return get("REDDIT_PROXY")


# ---------- 大模型 ----------

def get_glm_key():
    return get("GLM_API_KEY")


def get_glm_base_url():
    return get("GLM_BASE_URL").rstrip("/")


def get_glm_model(kind="text"):
    """kind: text | vision"""
    if kind == "vision":
        return get("GLM_MODEL_VISION")
    return get("GLM_MODEL_TEXT")


# ---------- 自检 ----------

def mask(value, keep=6):
    """日志里打印用，不泄露完整值。"""
    if not value:
        return "(未设置)"
    if len(value) <= keep * 2:
        return "*" * len(value)
    return value[:keep] + "..." + value[-4:]


def status():
    """返回各项配置的状态，供 check_config.py 打印。"""
    url, sb_key = get_supabase()
    items = [
        ("SUPABASE_URL", url, "Supabase 项目地址"),
        ("SUPABASE_KEY", sb_key, "Supabase 密钥（secret/service_role）"),
        ("WEIBO_COOKIE", get_weibo_cookie(), "微博 Cookie（M1 采集用）"),
        ("TIEBA_COOKIE", get_tieba_cookie(), "贴吧 Cookie（M1 采集用）"),
        ("GLM_API_KEY", get_glm_key(), "智谱 API Key（M3 起用）"),
        ("GLM_MODEL_TEXT", get_glm_model("text"), "文本模型名"),
        ("GLM_MODEL_VISION", get_glm_model("vision"), "视觉模型名"),
        ("REDDIT_PROXY", get_reddit_proxy(), "Reddit 代理（可选）"),
    ]
    out = []
    for name, value, desc in items:
        if name.startswith("GLM_MODEL"):
            ok = bool(value)
            shown = value
        else:
            ok = bool(value)
            shown = mask(value)
        out.append({"name": name, "ok": ok, "value": shown, "desc": desc})
    return out


load()
