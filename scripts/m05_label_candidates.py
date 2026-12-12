"""对召回候选跑两阶段 LLM 判定，结果写 content_labels。

流程：读 recall_labels 里 is_candidate=true 的内容 → 角色判定 → 仅 A 判 R1–R5 → 入库。
可断点续跑：已入库的 content_id 自动跳过。
"""

import argparse
import json
import os
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import config
from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask

BATCH = 20


def sb():
    return config.get_supabase()


def fetch_candidates():
    url, key = sb()
    h = {"apikey": key}
    r = requests.get(
        f"{url}/rest/v1/recall_labels?select=content_id,platform&is_candidate=eq.true&limit=1000",
        headers=h, timeout=30,
    )
    r.raise_for_status()
    cands = r.json()

    ids = [str(x["content_id"]) for x in cands]
    rows = {}
    for i in range(0, len(ids), 50):
        chunk = ",".join(ids[i:i + 50])
        r = requests.get(
            f"{url}/rest/v1/model_outputs?select=id,platform,text&id=in.({chunk})",
            headers=h, timeout=30,
        )
        r.raise_for_status()
        for x in r.json():
            rows[x["id"]] = x
    return [rows[x["content_id"]] for x in cands if x["content_id"] in rows]


def fetch_done():
    url, key = sb()
    r = requests.get(f"{url}/rest/v1/content_labels?select=content_id&limit=1000",
                     headers={"apikey": key}, timeout=30)
    r.raise_for_status()
    return {x["content_id"] for x in r.json()}


def upload(recs):
    url, key = sb()
    r = requests.post(
        f"{url}/rest/v1/content_labels?on_conflict=content_id",
        headers={"apikey": key, "Content-Type": "application/json",
                 "Prefer": "resolution=merge-duplicates,return=minimal"},
        json=recs, timeout=120,
    )
    if r.status_code not in (200, 201, 204):
        raise RuntimeError(f"{r.status_code} {r.text[:200]}")


def wait_model(max_minutes=90, interval=120):
    """智谱免费模型晚高峰会 1305，等到能用再开始。"""
    key = config.get_glm_key()
    base = config.get_glm_base_url()
    t0 = time.time()
    while (time.time() - t0) / 60 < max_minutes:
        ok = False
        codes = []
        try:
            for model in ("glm-4.7-flash", "glm-4.6v-flash"):
                r = requests.post(
                    base + "/chat/completions",
                    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                    json={"model": model, "messages": [{"role": "user", "content": "ok"}],
                          "max_tokens": 16, "temperature": 0},
                    timeout=30,
                )
                codes.append(f"{model}:{r.status_code}")
                if r.status_code == 200:
                    ok = True
                    break
            if ok:
                print("[wait] 模型可用，开始", flush=True)
                return True
            print(f"[wait] 两个免费模型都不可用（{','.join(codes)}），{interval}s 后重试", flush=True)
        except Exception as e:
            print(f"[wait] 网络异常 {type(e).__name__}", flush=True)
        time.sleep(interval)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    if not wait_model():
        print("模型长时间不可用，退出")
        return
    rows = fetch_candidates()
    done = fetch_done()
    todo = [r for r in rows if r["id"] not in done]
    if args.limit:
        todo = todo[:args.limit]
    print(f"候选 {len(rows)} 条，已完成 {len(done)}，待标 {len(todo)}", flush=True)

    buf, t0 = [], time.time()
    for i, r in enumerate(todo, 1):
        text = (r.get("text") or "")[:1500]
        role_obj, m1, e1 = ask(ROLE_SYSTEM, text)
        tries = 0
        while role_obj is None and ("1305" in str(e1) or "1302" in str(e1)) and tries < 6:
            tries += 1
            time.sleep(60)
            role_obj, m1, e1 = ask(ROLE_SYSTEM, text)
        role_code = (role_obj or {}).get("role", "")

        result = None
        e2 = ""
        if role_code == "A":
            result, m2, e2 = ask(LABEL_SYSTEM, text)
        elif role_code:
            result = {"labels": [], "intensity": 0, "target": "none",
                      "evidence": "", "confidence": 0.0}

        if result is None:
            print(f"  [fail] id={r['id']} {e1 or e2}", flush=True)
            continue

        buf.append({
            "content_id": r["id"],
            "role": role_code,
            "labels": result.get("labels") or [],
            "intensity": int(result.get("intensity") or 0),
            "target": result.get("target") or "none",
            "evidence": (result.get("evidence") or "")[:500],
            "confidence": float(result.get("confidence") or 0),
            "model": m1 or "",
        })
        print(f"  {i}/{len(todo)} id={r['id']} role={role_code} labels={result.get('labels')}", flush=True)

        if len(buf) >= BATCH:
            upload(buf)
            buf = []

    if buf:
        upload(buf)

    cost = time.time() - t0
    print(f"完成：{len(todo)} 条，{cost/60:.1f} 分钟", flush=True)


if __name__ == "__main__":
    main()
