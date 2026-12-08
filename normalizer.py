"""记录归一化：把各平台适配器的原始 dict 统一成入库所需的字段。

M0 的三条硬规则：
1. post_id 必须由 (platform, native_id) 决定，跨进程稳定，禁用 hash()；
2. 时间用平台原生时间，缺失就留空并标记，不用入库时刻伪造；
3. 作者解析不出来就留空并标记，不编造 tieba_user 这类常量。
"""

import hashlib
import re
import time
from datetime import datetime, timezone

# 历史上出现过的假作者常量：一律视为"未解析"
FAKE_AUTHORS = {
    "",
    "tieba_user",
    "tieba_http_user",
    "tieba_mobile_user",
    "tieba_user_unknown",
    "v2ex_user",
    "anon",
    "unknown",
    "未知用户",
    "None",
    "null",
}


def make_post_id(platform, native_id):
    """稳定 ID：同一平台同一条内容，任何进程算出来都一样。"""
    key = f"{platform}:{native_id}".encode("utf-8")
    return hashlib.sha1(key).hexdigest()[:16]


def text_fallback_id(platform, text):
    """实在拿不到原生 ID 时的兜底：正文哈希。可复现，但一改正文就变。"""
    key = f"{platform}:text:{text}".encode("utf-8")
    return hashlib.sha1(key).hexdigest()[:16]


def normalize_time(value):
    """把各种时间写法转成秒级 epoch。返回 (ts, source)。

    source: native / missing
    """
    if value is None or value == "":
        return 0, "missing"

    # 数字：秒或毫秒
    if isinstance(value, (int, float)):
        v = float(value)
        if v <= 0:
            return 0, "missing"
        if v > 1e12:          # 毫秒
            v = v / 1000.0
        return int(v), "native"

    s = str(value).strip()
    if not s:
        return 0, "missing"

    # 纯数字字符串
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return normalize_time(float(s))

    # ISO 8601：2026-12-08T10:00:00Z / +08:00 / 空格分隔
    t = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(t)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp()), "native"
    except ValueError:
        pass

    # 常见格式：2026-12-08 10:00:00
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            return int(dt.timestamp()), "native"
        except ValueError:
            continue

    return 0, "missing"


def normalize(rec, platform=None, board=None, url=None, image_urls=None):
    """把一条原始记录补全成统一结构，返回新的 dict（不改原对象）。"""
    r = dict(rec)
    plat = (platform or r.get("platform") or "").strip().lower()
    r["platform"] = plat

    native_id = str(r.get("native_id") or r.get("id") or "").strip()
    stable = True
    if not native_id:
        native_id = "text:" + text_fallback_id(plat, r.get("text", ""))
        stable = False
    r["native_id"] = native_id
    r["post_id"] = make_post_id(plat, native_id)
    r["is_stable_id"] = stable

    # 作者：只认真实 uid，假常量一律清空
    author_uid = str(r.get("author_uid") or r.get("author_id") or "").strip()
    author_name = str(r.get("author_name") or "").strip()
    if author_uid in FAKE_AUTHORS or author_uid.lower() in {a.lower() for a in FAKE_AUTHORS}:
        author_uid = ""
    # 微博早期把昵称塞进 author_id，没有数字 uid 时无法用于关联
    if author_uid and not re.fullmatch(r"[\w\-.:]{1,64}", author_uid):
        author_uid = ""
    r["author_uid"] = author_uid
    r["author_id"] = author_uid          # 兼容旧字段名
    r["author_name"] = author_name
    r["author_resolved"] = bool(author_uid)

    # 时间：原生优先，绝不用当前时刻冒充
    ts, src = normalize_time(r.get("created_at") or r.get("timestamp"))
    r["created_at"] = ts
    r["time_source"] = src
    r.pop("timestamp", None)

    r.setdefault("parent_id", None)
    r.setdefault("interactions", {})
    r["board"] = board or r.get("board") or ""
    r["url"] = url or r.get("url") or ""
    r["image_urls"] = image_urls if image_urls is not None else (r.get("image_urls") or [])
    r["media_count"] = len(r["image_urls"])
    return r


def normalize_all(rows, **kwargs):
    return [normalize(r, **kwargs) for r in rows]


def quality_report(rows):
    """M0 验收用：统计字段完整率。"""
    total = len(rows) or 1
    return {
        "total": len(rows),
        "id_stable": sum(1 for r in rows if r.get("is_stable_id")) / total,
        "author_resolved": sum(1 for r in rows if r.get("author_resolved")) / total,
        "time_native": sum(1 for r in rows if r.get("time_source") == "native") / total,
        "post_id_unique": len({r.get("post_id") for r in rows}) / total,
    }


__all__ = [
    "make_post_id",
    "text_fallback_id",
    "normalize_time",
    "normalize",
    "normalize_all",
    "quality_report",
]
