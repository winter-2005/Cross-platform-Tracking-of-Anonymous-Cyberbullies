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
from datetime import datetime

STORE = ".workbuddy/m04/media_assets.json"
EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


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
        p = (asset.get("result") or {}).get("parsed") or {}
        print(f"[{i}/{len(todo)}] {asset['status']:<7} {round(time.time() - t0, 1)}s "
              f"{os.path.basename(asset['path'])[:28]} | {(p.get('desc') or asset['error'])[:40]}", flush=True)

    from collections import Counter
    c = Counter(v.get("status") for v in data.values())
    print("完成 |", dict(c), "| 存储:", STORE)


if __name__ == "__main__":
    main()
