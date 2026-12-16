"""图片理解（M4）：表情包/长截图 → 文字 + 描述 + 有害线索。

视觉模型：glm-4.6v-flash（免费）。晚高峰 1305 时限流，脚本会退避重试。
用法：
    python image_understand.py 图片路径
    python image_understand.py --batch 目录
"""

import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config

PROMPT = """你在做网络暴力内容的图片研判。请完成三件事：
1) 逐行提取图中所有中文文字（看不清就写[不清]），保留原顺序；
2) 用一句话描述这张图是什么（截图/表情包/聊天记录/海报等）；
3) 判断是否含以下线索。只列图中**确实出现**的，并且必须能引用原文片段；
   没有就返回空数组，宁缺勿滥，最多 3 项：
   - 人身攻击 / 威胁 / 隐私泄露 / 群体贬损
只输出 JSON：
{"text":"...","desc":"...","cues":[{"type":"威胁","quote":"原文片段"}],"confidence":0.0}"""


def _b64(path, max_side=900):
    """大图先缩到 900px、转 JPEG，既省 token 也避免模型返回空。"""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        w, h = im.size
        if max(w, h) > max_side:
            scale = max_side / max(w, h)
            im = im.resize((int(w * scale), int(h * scale)))
        import io
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        mime = mimetypes.guess_type(path)[0] or "image/png"
        return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()



CUE_TO_LABEL = {
    "隐私": "R1", "隐私泄露": "R1", "人身攻击": "R1", "威胁": "R2",
    "煽动": "R2", "群体贬损": "R4", "歧视": "R4", "造谣": "R3",
}


def fuse(parsed):
    """图文融合（L3 简化）：把图片线索确定性映射到 R1–R5，不额外调模型。
    只有通过原文校验的线索才进来（上限 3 条）；无客观线索时返回空，宁缺勿滥。"""
    cues = parsed.get("cues") or []
    labels, ev = set(), []
    for c in cues:
        if isinstance(c, dict):
            t = c.get("type") or ""
            q = c.get("quote") or ""
        else:
            t, q = str(c), ""
        lb = CUE_TO_LABEL.get(t)
        if lb:
            labels.add(lb)
        ev.append({"type": t, "quote": q, "label": lb or ""})
    return {
        "labels": sorted(labels),
        "intensity": 3 if "R2" in labels else (2 if labels else 0),
        "evidence": ev,
        "note": "由图片线索确定性映射到 R1–R5；OCR 可能有错字，仅作辅助证据",
    }

def analyze(path, retries=8, wait=45):
    url = config.get_glm_base_url() + "/chat/completions"
    body = {
        "model": "glm-4.6v-flash",
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": _b64(path)}},
            {"type": "text", "text": PROMPT},
        ]}],
        "max_tokens": 1200,
        "temperature": 0.1,
        "thinking": {"type": "disabled"},   # 视觉模型默认会思考，关掉避免返回空 content
    }
    last = ""
    for i in range(retries):
        try:
            r = requests.post(url, headers={"Authorization": "Bearer " + config.get_glm_key(),
                                            "Content-Type": "application/json"}, json=body, timeout=120)
        except Exception as e:
            last = f"{type(e).__name__}"
            time.sleep(wait)
            continue
        if r.status_code == 200:
            content = r.json()["choices"][0]["message"].get("content", "")
            m = re.search(r"\{.*\}", content, re.S)
            if not m:
                return {"ok": True, "raw": content, "parsed": None, "path": path}
            try:
                parsed = json.loads(m.group(0))
                # 校验：线索必须能在 OCR 文本里找到对应片段，否则丢弃
                text = re.sub(r"\s+", "", parsed.get("text") or "")
                kept = []
                for c in parsed.get("cues") or []:
                    q = re.sub(r"\s+", "", (c.get("quote") if isinstance(c, dict) else "") or "")
                    if len(q) >= 4 and q in text:
                        kept.append(c)
                parsed["cues"] = kept
                parsed["fused"] = fuse(parsed)
                return {"ok": True, "parsed": parsed, "path": path}
            except json.JSONDecodeError:
                return {"ok": True, "raw": content, "parsed": None, "path": path}
        last = r.text[:120]
        if "1305" in last or "1302" in last:
            time.sleep(wait)
            continue
        break
    return {"ok": False, "error": last, "path": path}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?")
    ap.add_argument("--batch")
    ap.add_argument("--out", default=".workbuddy/m04/image_results.json")
    args = ap.parse_args()

    files = []
    if args.batch:
        for f in sorted(os.listdir(args.batch)):
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                files.append(os.path.join(args.batch, f))
    elif args.image:
        files = [args.image]
    else:
        ap.print_help()
        return

    results = []
    for f in files:
        t = time.time()
        r = analyze(f)
        r["seconds"] = round(time.time() - t, 1)
        results.append(r)
        status = "ok" if r.get("ok") else "fail"
        print(f"{status} {os.path.basename(f)} {r['seconds']}s "
              f"{(r.get('parsed') or {}).get('desc', r.get('error',''))[:40]}", flush=True)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump(results, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("输出:", args.out)


if __name__ == "__main__":
    main()
