"""Offline synthetic scenario authoring. Never import into the application."""
import json,hashlib
from pathlib import Path
profiles={'A':('LB-0000','M',70,50),'B':('LB-0023','L',30,49),'C':('LB-0032','XL',40,59),'D':('LB-0096','L',30,49)}
roles=dict(B='buyer',S='sales',P='signed_po',W='warehouse',N='other_order')
cases=[];labels=[];threads=[]
def save(path,rows):
    Path(path).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows),encoding='utf8')
for line in Path('eval/authoring.txt').read_text(encoding='utf8').splitlines():
    if line.startswith('#'):continue
    profile,q,rule,gate,raw,note=line.split('|')
    q=None if q=='-' else int(q)
    style,size,a,b=profiles[profile]
    ix=len(threads)+1
    split='demo' if ix<=2 else 'dev' if profile in 'AB' else 'test'
    turns=[]
    for j,x in enumerate(raw.split('~')):
        role,txt=x.split(' ',1)
        turns.append(dict(id=f'm{j+1}',role=roles[role],text=txt))
    tid=f'T{ix:02d}'
    threads.append(dict(thread=tid,split=split,style=style,size=size,turns=turns))
    for route,h in [('confirmed',0),('closed',0),('pending',0),('closed',20)]:
        cid=hashlib.sha256(f'loom-v3-{tid}-{route}-{h}'.encode()).hexdigest()[:12]
        cases.append(dict(case_id=cid,**threads[-1],transfer=route,additional_hold_each_color_hub2=h))
        # Independent policy table for authoring only. Engine must recompute from parquet.
        if gate!='ok': act={'cancel':'cancel','unit':'ask_unit','check':'quote','conflict':'review_po'}[gate]
        elif q<=a:act='primary'
        elif rule=='primary' or q>a+b-h:act='defer'
        elif rule=='many':act='two_drops'
        elif route=='confirmed':act='consolidate'
        elif route=='pending':act='verify_transfer'
        elif rule=='one':act='defer'
        else:act='ask_delivery'
        labels.append(dict(case_id=cid,packs=q,receipt=rule,gate=gate,decision=act,why=note))
save('cases/threads.jsonl',threads)
for s in ['demo','dev','test']:
    save('cases/'+s+'.jsonl',[x for x in cases if x['split']==s])
save('eval/gold.jsonl',labels)
print(len(threads),len(cases))
