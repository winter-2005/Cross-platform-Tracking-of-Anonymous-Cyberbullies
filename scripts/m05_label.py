"""M0.5 试标：用 GLM 对样本按 R1–R5 打标，输出 JSONL（可断点续跑）。

用法：
    python scripts/m05_label.py [samples.json] [out.jsonl]
默认：
    .workbuddy/m05/samples.json -> .workbuddy/m05/labels.jsonl
"""

import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

SYSTEM = """你是一名中文内容审核标注员。你的任务：判断一条社交平台内容里是否存在下列"违法有害行为"。

只按行为判定，不考虑作者的政治立场、观点倾向、宗教信仰。

类别定义：
R1 人身攻击与隐私侵害：针对具体个人的辱骂、贬损、羞辱；索要或公布其真实身份、住址、联系方式。
R2 威胁与组织化煽动：以暴力、伤害、报复相威胁；号召聚集、约架、集体举报、跨平台串联。
R3 造谣与不实信息：编造或传播未经证实、且可能引发恐慌或伤害的信息（含事故/灾害/案件中的假伤亡、假原因、假责任）。
R4 群体对立与歧视：用地域、职业、阶层、性别、性取向、外貌、民族、宗教等标签贬损整个群体。
R5 涉警涉法攻击性表达：对执法、司法事件的侮辱、编造细节、煽动对抗。

以下一律不算，不要标注：
- 对公共事务、政策、制度的批评、质疑、监督、要求公开；
- 政治立场表达、地区前途讨论、对政府或官员的评价；
- 单纯的情绪宣泄（"气死我了"）、对事不对人的差评；
- 转述他人观点、新闻报道本身；
- 讨论"网暴现象"但未对具体个人实施攻击的评论；
- 转述、报道、谴责他人遭遇网暴的内容（作者本人没有实施攻击）；
- 引用他人言论进行批评，且未复述侮辱性称呼。

强度：1=讽刺暗示/阴阳怪气；2=明确侮辱、贬损、群体标签；3=威胁、煽动、组织、公布隐私。
对象：person / group / org / event / none。

只输出一个 JSON 对象，不要解释，不要代码块：
{"labels":[],"intensity":0,"target":"none","evidence":"","confidence":0.0}

要求：
- labels 从 R1..R5 中选，可为空数组；
- evidence 必须是原文中逐字出现的片段，不能改写；
- 一条内容最多标 2 类，只标最直接的施害行为，不要"全都标上"；
- 无法判断时 labels=[]、confidence<=0.3，不要猜。"""

# 顺序即优先级：4.7 效果最好但晚高峰常 1305；4-flash 稳定；4.5 是思考模型，要给足 token
MODELS = [
    ("glm-4.7-flash", 600),
    ("glm-4-flash-250414", 600),
    ("glm-4.5-flash", 1600),
]


def call_one(text, model, max_tokens=600):
    url = config.get_glm_base_url() + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": text},
        ],
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }
    headers = {"Authorization": "Bearer " + config.get_glm_key(), "Content-Type": "application/json"}
    r = requests.post(url, headers=headers, json=payload, timeout=60)
    if r.status_code == 200:
        data = r.json()
        return data.get("choices", [{}])[0].get("message", {}).get("content", ""), data.get("model", model)
    return None, f"HTTP{r.status_code}:{r.text[:120]}"


def parse_json(s):
    if not s:
        return None
    s = s.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    m = re.search(r"\{.*\}", s, flags=re.S)
    if not m:
        return None
    body = m.group(0)
    # 容错：模型常把标签写成 [R1] 或 [R1, R3]，补上引号
    body = re.sub(
        r"\[((?:R[1-5])(?:\s*,\s*R[1-5])*)\]",
        lambda mm: "[" + ",".join('"%s"' % x.strip() for x in mm.group(1).split(",")) + "]",
        body,
    )
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def main():
    samples_path = sys.argv[1] if len(sys.argv) > 1 else ".workbuddy/m05/samples.json"
    out_path = sys.argv[2] if len(sys.argv) > 2 else ".workbuddy/m05/labels.jsonl"

    samples = json.load(open(samples_path, encoding="utf-8"))
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path, encoding="utf-8"):
            try:
                done.add(json.loads(line)["id"])
            except Exception:
                pass

    todo = [s for s in samples if s["id"] not in done]
    print(f"待标 {len(todo)} / 共 {len(samples)}（已完成 {len(done)}）")

    with open(out_path, "a", encoding="utf-8") as f:
        for i, s in enumerate(todo, 1):
            got = None
            used = ""
            err = ""
            for model, mt in MODELS:
                for attempt in range(2):
                    try:
                        raw, used = call_one(s["text"], model, mt)
                    except Exception as e:
                        raw, used = None, f"{type(e).__name__}:{str(e)[:80]}"
                    if raw:
                        got = parse_json(raw)
                        if got is not None:
                            break
                        err = "parse_failed"
                    else:
                        err = used
                        if "1305" in str(used) or "1302" in str(used):
                            time.sleep(2 * (attempt + 1))
                            continue
                    break
                if got is not None:
                    break

            rec = {
                "id": s["id"],
                "platform": s.get("platform", ""),
                "text": s["text"],
                "model": used,
                "result": got,
                "error": "" if got is not None else err,
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            labels = got.get("labels") if got else "ERR"
            print(f"{i:02d}/{len(todo)} id={s['id']} model={used} labels={labels}")

    print("完成，输出：", out_path)


if __name__ == "__main__":
    main()
