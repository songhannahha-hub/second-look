"""Read-only SQL preview. No answer keys or model access."""
from pathlib import Path
import duckdb,sys,json
thread=sys.argv[1] if len(sys.argv)>1 else 'T02'
scale=sys.argv[2] if len(sys.argv)>2 else 'mini'
if scale not in ('mini','full'): raise SystemExit('Use mini or full')
db=duckdb.connect()
db.execute("create temp table inputs as select * from read_json_auto(['cases/demo.jsonl','cases/dev.jsonl','cases/test.jsonl'],format='newline_delimited') where thread=?",[thread])
one=db.execute('select style,size,turns from inputs limit 1').fetchone()
if not one: raise SystemExit('Use T01 through T52')
print('Synthetic • SQL only •',thread,*one[:2])
for t in one[2]: print(t['role'],t['text'])
for f in ['capacity','conversation_baseline','route']:
    db.execute(Path(f+'.sql').read_text().replace('@scale',scale))
rows=db.sql("""select transfer,additional_hold_each_color_hub2 as hold_each,a,b,receipt,packs,decision
from predicted join inputs using(case_id) order by hold_each,case transfer when 'confirmed' then 1 when 'pending' then 2 else 3 end""").fetchall()
print('transfer | hold each | hub 1 | hub 2 | receipt | packs | action')
for r in rows: print(' | '.join(map(str,r)))
