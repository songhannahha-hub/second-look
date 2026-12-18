"""Offline data integrity checks. This script has grader access. Never expose as an agent tool."""
import duckdb,sys,csv,hashlib,json
from pathlib import Path
p=Path(sys.argv[1] if len(sys.argv)>1 else 'mini')
db=duckdb.connect()
db.execute("set threads=2; set memory_limit='1GB'")
for file,entry in json.loads((p/'manifest.json').read_text()).items():
    f=p/file
    assert hashlib.sha256(f.read_bytes()).hexdigest()==entry['sha256']
    if file.endswith('.parquet'):
        db.execute(f"create view {f.stem} as select * from '{f}'")
        assert db.execute('select count(*) from '+f.stem).fetchone()[0]==entry['rows']
db.execute("""create temp table expected as select line_id,hub,sku,qty*units reserved from
 orders join lines using(order_id) join components using(offer_id) where status='open'""")
assert not db.execute("""(select * from expected except all select * from reservations)
union all (select * from reservations except all select * from expected) limit 1""").fetchall()
assert db.execute('select count(*) from lines anti join orders using(order_id)').fetchone()[0]==0
assert db.execute('select count(*) from lines anti join components using(offer_id)').fetchone()[0]==0
db.execute("""create temp table free as select hub,sku,on_hand,qc_hold,coalesce(r,0) committed,
on_hand-qc_hold-coalesce(r,0) available from stock left join
(select hub,sku,sum(reserved) r from reservations group by all) using(hub,sku)""")
assert db.execute("select min(available) from free").fetchone()[0]>=0
caps={(o,h):c for o,h,c in db.execute("""select offer_id,hub,min(available//units) from free join components using(sku) group by all""").fetchall()}
for row in db.execute('select * from free where sku<3 and hub<=2 order by hub,sku').fetchall(): print(row)
def rows(name):
    with (p/(name+'.csv')).open(encoding='utf8') as f:return {r['case_id']:r for r in csv.DictReader(f)}
cases,grader=rows('requests'),rows('grader_only')
assert cases.keys()==grader.keys() and len(cases)==1202
from collections import Counter
counts=Counter()
for key,t in grader.items():
    case=cases[key]
    if not t['offer_id'] or not t['packs']: action='clarify'
    else:
        o=int(t['offer_id']);a,b=[caps[o,int(case[k])] for k in ('primary_hub','backup_hub')]
        assert (a,b)==(int(t['primary_cap']),int(t['backup_cap']))
        left=int(t['packs'])-a
        action='single' if left<=0 else 'defer' if (a==0 or left>b or case['split_authorized']=='False') else 'split'
    assert action==t['decision']
    counts[action]+=1
assert grader['DEMO']['decision']=='split' and grader['TWIN']['decision']=='defer'
assert caps[20000,1]==70 and caps[20000,2]==50
print('PASS: hashes, line joins, reservation reconciliation, stock bounds and label consistency.',counts)
print('No language model evaluated. Text interpretation not validated.')
