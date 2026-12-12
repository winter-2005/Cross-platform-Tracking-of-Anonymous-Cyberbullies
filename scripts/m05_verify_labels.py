"""对已判出 R1–R5 的条目做二次复核，剔掉"引用/转述/评论/玩梗/受害者自述"。

只处理 labels 非空的条目；不通过就把 labels 清空，避免污染风险排序。
"""

import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import config
from m05_label import ask

VERIFY = """下面这条内容被初判为"施害"。请复核：作者本人是否正在实施该行为？

不算施害（应返回 keep=false）：
- 引用、转述、报道别人的攻击行为；
- 评论、谴责某种现象（"这是网暴""必须严惩"）；
- 受害者自述遭遇（"我被他们骂了"）；
- 玩梗、反讽、政治口号、对政策/体制的批评；
- 讨论法律案例、新闻事件。

只输出 JSON：{"keep":true/false,"reason":"不超过20字"}"""


def sb():
    return config.get_supabase()


def main():
    url, key = sb()
    h = {"apikey": key}
    r = requests.get(
        f"{url}/rest/v1/content_labels?select=content_id,role,labels,intensity&labels=not.is.null&limit=100",
        headers=h, timeout=30,
    )
    rows = [x for x in r.json() if x.get("labels")]
    print("待复核:", len(rows))

    texts = {}
    ids = [str(x["content_id"]) for x in rows]
    for i in range(0, len(ids), 50):
        chunk = ",".join(ids[i:i + 50])
        rr = requests.get(f"{url}/rest/v1/model_outputs?select=id,text&id=in.({chunk})", headers=h, timeout=30)
        for x in rr.json():
            texts[x["id"]] = x["text"]

    keep, drop = [], []
    for x in rows:
        got, model, err = ask(VERIFY, (texts.get(x["content_id"]) or "")[:1200])
        ok = bool(got and got.get("keep"))
        (keep if ok else drop).append(x["content_id"])
        print(f"  id={x['content_id']} labels={x['labels']} keep={ok} {'' if ok else (got or {}).get('reason','')}")

    for cid in drop:
        requests.patch(
            f"{url}/rest/v1/content_labels?content_id=eq.{cid}",
            headers={**h, "Content-Type": "application/json", "Prefer": "return=minimal"},
            json={"labels": [], "intensity": 0, "evidence": ""}, timeout=30,
        )

    print(f"\n保留 {len(keep)} 条，剔除 {len(drop)} 条")
    print("剔除 id:", drop)


if __name__ == "__main__":
    main()
