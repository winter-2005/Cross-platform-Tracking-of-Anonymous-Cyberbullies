"""M4 图片资产队列：目录扫描 → media_assets 落盘 → 视觉分析 → 断点续跑。

规划要求（§6 / M4）：
    - 图片资产有记录（asset_id、路径、状态、OCR/描述/线索、模型、时间）；
    - 队列可断点续跑：每处理一张立即落盘，重跑跳过已完成，失败可 --retry-failed；
    - 单张失败不影响其他图片。

用法：
    python image_queue.py --dir 某图片目录
    python image_queue.py --dir 某图片目录 --retry-failed --limit 5
    python image_queue.py --list
"""

import argparse
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime

STORE = ".workbuddy/m04/media_assets.json"
EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


SCHEMA_STATUS = {"pending": "pending", "done": "vlm_done", "failed": "failed"}


def to_row(asset):
    """本地资产 → Supabase media_assets 表行（规划 §3.3 schema）。"""
    parsed = (asset.get("result") or {}).get("parsed") or {}
    fused = parsed.get("fused") or {}
    status = asset.get("status") or "pending"
    db_status = "labeled" if (status == "done" and fused.get("labels")) else SCHEMA_STATUS.get(status, status)
    return {
        "media_id": asset.get("asset_id") or "",
        "post_id": asset.get("post_id"),
        "url": asset.get("url") or "",
        "storage_path": asset.get("path") or "",
        "status": db_status,
        "ocr_text": parsed.get("text") or "",
        "ocr_conf": None,
        "vlm_json": {
            "parsed": parsed,
            "fused": fused or None,
            "seconds": (asset.get("result") or {}).get("seconds"),
            "attempts": asset.get("attempts", 0),
            "local_status": status,
            "added_at": asset.get("added_at"),
        },
        "err": asset.get("error") or "",
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def sync_supabase(data=None, timeout=20):
    """本地 media_assets → Supabase 表 upsert。尽力而为，失败只返回信息不抛错。"""
    data = load() if data is None else data
    rows = [to_row(v) for v in data.values() if (v.get("asset_id") or v.get("path"))]
    if not rows:
        return {"status": "empty", "synced": 0, "detail": "本地没有媒体资产"}
    try:
        import config
        url, key = config.get_supabase()
    except Exception as e:
        return {"status": "error", "synced": 0, "detail": f"config: {e}"}
    if not url or not key:
        return {"status": "skipped", "synced": 0, "detail": "missing_supabase_config"}
    req = urllib.request.Request(
        f"{url}/rest/v1/media_assets?on_conflict=media_id",
        data=json.dumps(rows, ensure_ascii=False).encode("utf-8"),
        headers={"apikey": key, "Authorization": "Bearer " + key,
                 "Content-Type": "application/json",
                 "Prefer": "resolution=merge-duplicates,return=minimal"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ok = r.status in (200, 201, 204)
            return {"status": "ok" if ok else "error", "synced": len(rows) if ok else 0,
                    "detail": f"HTTP {r.status}"}
    except urllib.error.HTTPError as e:
        return {"status": "error", "synced": 0,
                "detail": f"HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:160]}"}
    except Exception as e:
        return {"status": "error", "synced": 0, "detail": f"{type(e).__name__}: {e}"}


def load():
    if os.path.exists(STORE):
        try:
            return json.load(open(STORE, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save(data):
    os.makedirs(os.path.dirname(STORE), exist_ok=True)
    json.dump(data, open(STORE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def scan(directory):
    out = []
    for root, _, files in os.walk(directory):
        for fn in sorted(files):
            if os.path.splitext(fn)[1].lower() in EXTS:
                out.append(os.path.join(root, fn))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", help="图片目录")
    ap.add_argument("--retry-failed", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--sync", action="store_true", help="只把本地资产同步到 Supabase media_assets 表")
    ap.add_argument("--no-sync", action="store_true", help="只落本地，不推 Supabase")
    args = ap.parse_args()

    data = load()
    if args.list:
        from collections import Counter
        c = Counter(v.get("status") for v in data.values())
        print(f"media_assets 共 {len(data)} 条 | {dict(c)}")
        for k, v in list(data.items())[-8:]:
            p = (v.get("result") or {}).get("parsed") or {}
            print(f"  {v.get('status'):<7} {k} {os.path.basename(v.get('path', ''))} | {(p.get('desc') or v.get('error') or '')[:50]}")
        return

    if args.sync and not args.dir:
        print("Supabase media_assets 同步:", sync_supabase(data))
        return

    if not args.dir or not os.path.isdir(args.dir):
        print("需要 --dir 指定存在的图片目录")
        return

    files = scan(args.dir)
    for path in files:
        aid = hashlib.sha1(os.path.abspath(path).encode("utf-8")).hexdigest()[:16]
        if aid not in data:
            data[aid] = {"asset_id": aid, "path": os.path.abspath(path),
                         "status": "pending", "added_at": now(),
                         "attempts": 0, "result": None, "error": ""}
    save(data)

    from image_understand import analyze
    todo = [v for v in data.values()
            if v.get("status") == "pending" or (args.retry_failed and v.get("status") == "failed")]
    if args.limit:
        todo = todo[:args.limit]
    print(f"目录图片 {len(files)} | 队列待处理 {len(todo)}", flush=True)

    for i, asset in enumerate(todo, 1):
        t0 = time.time()
        asset["attempts"] = (asset.get("attempts") or 0) + 1
        asset["updated_at"] = now()
        try:
            res = analyze(asset["path"], retries=1, wait=0)
        except Exception as e:
            res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        if res.get("ok"):
            asset["status"] = "done"
            asset["result"] = {"parsed": res.get("parsed"), "seconds": res.get("seconds")}
            asset["error"] = ""
        else:
            asset["status"] = "failed"
            asset["error"] = str(res.get("error") or "视觉模型不可用")[:200]
        save(data)   # 每张落盘，断点续跑
        if not args.no_sync:
            sy = sync_supabase(data)
            if sy.get("status") != "ok":
                print(f"  [supabase] {sy.get('status')}: {sy.get('detail')}", flush=True)
        p = (asset.get("result") or {}).get("parsed") or {}
        print(f"[{i}/{len(todo)}] {asset['status']:<7} {round(time.time() - t0, 1)}s "
              f"{os.path.basename(asset['path'])[:28]} | {(p.get('desc') or asset['error'])[:40]}", flush=True)

    from collections import Counter
    c = Counter(v.get("status") for v in data.values())
    print("完成 |", dict(c), "| 存储:", STORE)
    if not args.no_sync:
        print("Supabase 同步:", sync_supabase(data))


if __name__ == "__main__":
    main()
