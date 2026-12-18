"""Fictional Loom Bay Apparel. No merchant or customer data. Run from this directory."""
from pathlib import Path
import duckdb,sys,json,random,hashlib
scale=sys.argv[1] if len(sys.argv)>1 else 'mini'
n={'mini':10000,'full':5000000}[scale]
p=Path(scale); p.mkdir(exist_ok=True)
db=duckdb.connect()
db.execute("SET threads=2; SET memory_limit='1GB'")
def table(name,q):
    f=p/(name+'.parquet')
    db.execute(f"COPY ({q}) TO '{f}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)")
    db.execute(f"CREATE VIEW {name} AS SELECT * FROM '{f}'")
    print(name,db.execute('select count(*) from '+name).fetchone(),flush=True)
# Modular permutations keep synthetic order generation deterministic across machines.
table('variants',"""select i::int sku, (i//15)::int style_id, ['M','L','XL','XXL','3XL'][1+i//3%5] size_code,
 ['black','navy','grey'][1+i%3] color,
 ['brief','boxer','trunk','undershirt'][1+i//15%4] category from range(15015) t(i)""")
table('components',"""select sku offer_id,sku,1 units from variants
union all select (20000+sku//3)::int,sku,1 from variants
union all select (30000+sku)::int,sku,3 from variants""")
# Hero uses sku 0,1,2 only. Live commitments across web, dealer and marketplace.
table('orders',f"""select i::int order_id, date '2026-12-18' - (({n}-i)*730//{n})::int placed_on,
['web','marketplace','dealer','store'][1+(i*7919%101)%4] channel,
(1+(i*1123%997)%4)::int hub,if(i>{n*98//100},'open','shipped') status from range(1,{n+1}) t(i)
union all values (-1,date '2026-12-17','dealer',1,'open'),(-2,date '2026-12-18','web',1,'open'),(-3,date '2026-12-18','marketplace',1,'open'),(-4,date '2026-12-18','dealer',2,'open')""")
table('lines',f"""with b as (select i,1+i//2 oid, (i*7919+31*(i//113)+i//7)%100 k, 15+((i*15485863+7919*(i//19)+i//73)%15000) s from range({2*n}) t(i))
select (i+1)::int line_id,oid::int order_id,(case when k<59 then s when k<89 then 20000+s//3 else 30000+s end)::int offer_id,
(case when (oid*7919%101)%4=2 then 6+((i*137)%43) else 1+((i*151%103)%3) end)::int qty from b
union all values (-1,-1,0,60),(-2,-2,20000,25),(-3,-3,30000,5),(-4,-4,20000,10)""")
table('reservations',"""select l.line_id,o.hub,c.sku,(l.qty*c.units)::int reserved from orders o join lines l using(order_id) join components c using(offer_id) where o.status='open'""")
table('stock',"""with b as (select hub::int hub,sku,coalesce(r,0)::int r,((sku*31+hub*17)%13)::int held,((sku*739+hub*101)%219)::int free from variants cross join range(1,5) h(hub) left join (select hub,sku,sum(reserved) r from reservations group by all) using(hub,sku))
select hub,sku,case when sku<3 then (case when hub=1 then [180,175,160][sku+1] when hub=2 then [60,85,75][sku+1] else 0 end) else r+held+free end as on_hand,
case when sku<3 then if(hub=1,10,0) else held end as qc_hold,1 revision from b""")
# Generate independent what-if requests from snapshot. Targets vary by style, size and permission.
rng=random.Random(191226)
cases=[]; truth=[]
def add(cid,split,offer,primary,alt,q,allowed,lang,kind):
    style,size=divmod(offer-20000,5)
    sz=['M','L','XL','XXL','3XL'][size]
    ref=f'LB-{style:04d}'
    if kind=='missing': sz='?'
    noun='bộ 3 phối màu' if lang=='vi' else 'mixed 3-packs'
    if kind=='units': noun='cái' if lang=='vi' else 'pieces'
    if lang=='vi':
        msg=rng.choice([f'Giữ giúp chị {q} {noun} mã {ref}, size {sz}.',f'Mã {ref} cỡ {sz}, cần {q} {noun}. Kho mình đủ không?',f'Chốt đơn {ref} / {sz} / {q} {noun} nhé.'])
        msg+=f' Ưu tiên kho {primary}. '+(f'Thiếu thì tách phần còn lại qua kho {alt}.' if allowed else 'Không tách kho.')
    else:
        msg=rng.choice([f'Can you reserve {q} {noun} of {ref} in {sz}?',f'Need {ref}, size {sz}, {q} {noun}.',f'Please hold {q} {noun}, {ref} / {sz}.'])
        msg+=f' Use hub {primary}. '+(f'Split any remainder to hub {alt}.' if allowed else 'No split shipments.')
    cases.append((cid,split,lang,msg,primary,alt,allowed))
    a,b=cap[offer,primary],cap[offer,alt]
    act='clarify' if kind!='clean' else 'single' if q<=a else 'split' if allowed and a>0 and q<=a+b else 'defer'
    truth.append((cid,offer if kind!='missing' else None,q if kind!='units' else None,a if kind!='missing' else None,b if kind!='missing' else None,act))
# Independently count outstanding components by expanding order lines without using reservations.
avail={(h,s):a-q for h,s,a,q in db.execute('select hub,sku,on_hand,qc_hold from stock').fetchall()}
for h,o,q in db.execute("select hub,offer_id,qty from orders join lines using(order_id) where status='open'").fetchall():
    for s in ([o] if o<20000 else range((o-20000)*3,(o-20000)*3+3) if o<30000 else [o-30000]*3):
        avail[h,s]-=q
assert min(avail.values())>=0
cap={(o,h):min(avail[h,(o-20000)*3+c] for c in range(3)) for o in range(20000,25005) for h in range(1,5)}
for j in range(1200):
    split='dev' if j<400 else 'test'
    style=rng.randint(1,300) if j<400 else rng.randint(301,1000)
    off=20000+5*style+rng.randrange(5)
    h,k=rng.sample(range(1,5),2)
    a,b=cap[off,h],cap[off,k]
    q=rng.choice([max(1,a),a+1,a+b+1,max(1,a+b),rng.randint(1,100)])
    add(f'R{j:04}',split,off,h,k,q,rng.choice([True,False]),rng.choice(['vi','en']),rng.choice(['clean']*8+['missing','units']))
add('DEMO','demo',20000,1,2,120,True,'vi','clean')
add('TWIN','demo',20000,1,2,120,False,'vi','clean')
import csv
for name,header,data in [('requests','case_id split language message primary_hub backup_hub split_authorized',cases),('grader_only','case_id offer_id packs primary_cap backup_cap decision',truth)]:
    with (p/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(header.split());w.writerows(data)
assert truth[-2][2:]==(120,70,50,'split') and truth[-1][-1]=='defer'
manifest={}
for f in sorted(p.glob('*.parquet'))+sorted(p.glob('*.csv')):
    rows=db.execute(f"select count(*) from '{f}'").fetchone()[0]
    manifest[f.name]=dict(rows=rows,sha256=hashlib.sha256(f.read_bytes()).hexdigest())
(p/'manifest.json').write_text(json.dumps(manifest,indent=2))
print(sum(v['rows'] for v in manifest.values()),'rows incl grader')
