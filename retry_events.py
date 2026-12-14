"""重试未完成的事件标注：只处理 role 为空或 A 但缺类别的条目。"""
import glob, json, os, sys, time
ROOT=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,ROOT); sys.path.insert(0,os.path.join(ROOT,'scripts'))
from m05_label import ROLE_SYSTEM, LABEL_SYSTEM, ask

for p in sorted(glob.glob('.workbuddy/m07/events/*.json')) + ['.workbuddy/m07/event_wade.json']:
    if not os.path.exists(p): continue
    d=json.load(open(p,encoding='utf-8'))
    changed=False
    for side,items in d['platforms'].items():
        for i in items:
            need_role = not (i.get('role') or '').strip()
            need_label = (i.get('role')=='A' and not i.get('labels'))
            if not (need_role or need_label): continue
            if need_role:
                for t in range(8):
                    got,_,err=ask(ROLE_SYSTEM,i['text'][:1500])
                    if got is not None:
                        i['role']=got.get('role',''); changed=True
                        print(f"{d['event']} {side} role={i['role']}",flush=True); break
                    time.sleep(60)
            if i.get('role')=='A' and not i.get('labels'):
                for t in range(6):
                    got,_,err=ask(LABEL_SYSTEM,i['text'][:1500])
                    if got is not None:
                        i['labels']=got.get('labels') or []; i['intensity']=got.get('intensity') or 0
                        i['evidence']=(got.get('evidence') or '')[:200]; changed=True
                        print(f"{d['event']} {side} labels={i['labels']}",flush=True); break
                    time.sleep(60)
            if changed:
                json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('重试结束')
