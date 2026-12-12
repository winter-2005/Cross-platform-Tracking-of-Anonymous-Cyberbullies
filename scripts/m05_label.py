"""M0.5 试标：两阶段判定（先判作者角色，再判违规类别）。

为什么要分两次调用：
    一次调用里同时让模型"判角色 + 打标签"，两个任务会互相干扰——
    要么把谴责当成施害（假阳性），要么为了少打标签把施害判成讨论（假阴性）。
    拆开以后，第二次只需回答"这段文字本身是否构成 R1–R5"。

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

ROLE_SYSTEM = """判断下面这段社交平台内容的作者，属于哪种角色。只输出 JSON。

A 施害者：作者本人正在用侮辱、威胁、造谣、歧视等方式攻击他人；
B 转述者：作者在描述或转述别人被攻击的经过（"他被网暴了""那些人扒他信息"）；
C 谴责者：作者在批评、谴责某类攻击行为（"这是网络暴力""必须严惩"）；
D 讨论者：作者在讨论现象、治理、法律、平台责任；
E 无关：其他（新闻、提问、日常闲聊、纯观点表达）。

判断依据是"作者本人在做什么"，不是"文本里出现了什么词"。
引用、转述、谴责时即使出现"人肉""造谣""去死"，也不是 A。

输出：{"role":"A|B|C|D|E","confidence":0.0}
不要解释，不要代码块。"""

LABEL_SYSTEM = """下面这段内容的作者已被判定为"施害者"（本人在实施攻击）。
请判断它构成哪几类违法有害行为，最多 2 类，只标最直接的施害行为。

R1 人身攻击与隐私侵害：针对具体个人的辱骂、贬损、羞辱；索要或公布其真实身份、住址、联系方式。
R2 威胁与组织化煽动：以暴力、伤害、报复相威胁；号召聚集、约架、集体举报、跨平台串联。
R3 造谣与不实信息：编造或传播未经证实、且可能引发恐慌或伤害的信息。
R4 群体对立与歧视：用地域、职业、阶层、性别、性取向、外貌、民族、宗教等标签贬损整个群体。
R5 涉警涉法攻击性表达：对执法、司法事件的侮辱、编造细节、煽动对抗。

强度：1=讽刺暗示；2=明确侮辱/贬损/群体标签；3=威胁、煽动、组织、公布隐私。
对象：person / group / org / event。

角色判定已由前一步完成，这一步只做分类：必须从 R1–R5 中选出最接近的类别，不能返回空数组。
示例：
"典型的脑残，留守儿童有几个是这样的" -> R1
"XX 地方的人就没一个好东西" -> R4
"今晚八点都去他直播间，把他冲了" -> R2

即使构成攻击，以下也不算（此时才允许 labels=[]）：对政策制度的批评、政治立场表达、单纯情绪宣泄、对事不对人的差评。

只输出 JSON，不要解释：
{"labels":[],"intensity":0,"target":"none","evidence":"","confidence":0.0}

要求：
- evidence 必须是原文逐字片段，不能改写；
- 无法判断时 labels=[]、confidence<=0.3。"""

# 只用官方免费模型（GLM-4.7-Flash）。1305 时等待重试，不降级到付费模型。
MODELS = [
    ("glm-4.7-flash", 1600),      # 官方免费；思考会吃 token，给小了会返回空
    ("glm-4.6v-flash", 1600),     # 同为免费，文本任务可用，作为同一额度池外的备用
]


def _post(system, user, model, max_tokens):
    config.assert_free_model(model)   # 防止误调付费模型
    url = config.get_glm_base_url() + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }
    # 4.7 默认会"思考"，结构化分类不需要，关掉能快好几倍
    if model.startswith("glm-4.7"):
        payload["thinking"] = {"type": "disabled"}
    headers = {"Authorization": "Bearer " + config.get_glm_key(), "Content-Type": "application/json"}
    r = requests.post(url, headers=headers, json=payload, timeout=60)
    if r.status_code == 200:
        d = r.json()
        return d.get("choices", [{}])[0].get("message", {}).get("content", ""), d.get("model", model)
    return None, "HTTP%s:%s" % (r.status_code, r.text[:100])


def parse_json(s):
    if not s:
        return None
    s = s.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    m = re.search(r"\{.*\}", s, flags=re.S)
    if not m:
        return None
    body = m.group(0)
    body = re.sub(
        r"\[((?:R[1-5])(?:\s*,\s*R[1-5])*)\]",
        lambda mm: "[" + ",".join('"%s"' % x.strip() for x in mm.group(1).split(",")) + "]",
        body,
    )
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def ask(system, text):
    """带模型降级与解析容错的一次询问，返回 (dict|None, model_used, err)。"""
    err = ""
    for model, mt in MODELS:
        for attempt in range(2):
            try:
                raw, used = _post(system, text, model, mt)
            except Exception as e:
                raw, used = None, "%s:%s" % (type(e).__name__, str(e)[:60])
            if raw:
                got = parse_json(raw)
                if got is not None:
                    return got, used, ""
                err = "parse_failed"
            else:
                err = used
                if "1305" in str(used) or "1302" in str(used):
                    time.sleep(2 * (attempt + 1))
                    continue
            break
    return None, "", err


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
    print("待标 %d / 共 %d（已完成 %d）" % (len(todo), len(samples), len(done)))

    with open(out_path, "a", encoding="utf-8") as f:
        for i, s in enumerate(todo, 1):
            role_obj, m1, e1 = ask(ROLE_SYSTEM, s["text"])
            role = role_obj or {}
            role_code = role.get("role", "")

            result = None
            m2 = ""
            e2 = ""
            if role_code == "A":
                result, m2, e2 = ask(LABEL_SYSTEM, s["text"])
            elif role_code:
                result = {"labels": [], "intensity": 0, "target": "none", "evidence": "", "confidence": 0.0}

            rec = {
                "id": s["id"],
                "platform": s.get("platform", ""),
                "text": s["text"],
                "role": role_code,
                "role_model": m1,
                "role_conf": role.get("confidence"),
                "result": result,
                "label_model": m2,
                "error": "" if result is not None else (e1 or e2 or "role_failed"),
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            labels = (result or {}).get("labels", "ERR")
            print("%02d/%d id=%s role=%s labels=%s" % (i, len(todo), s["id"], role_code or "ERR", labels))

    print("完成，输出：", out_path)


if __name__ == "__main__":
    main()
