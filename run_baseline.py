import duckdb,sys,json
from pathlib import Path
scale=sys.argv[1] if len(sys.argv)>1 else 'mini'
assert scale in ('mini','full')
db=duckdb.connect()
db.execute("create temp table inputs as from read_json_auto(['cases/demo.jsonl','cases/dev.jsonl','cases/test.jsonl'],format='newline_delimited')")
for f in ['capacity','conversation_baseline','route']:
    db.execute(Path(f+'.sql').read_text().replace('@scale',scale))
# Freeze predictions before loading labels.
db.execute('create temp table frozen as select * from predicted')
db.execute("create temp table gold as from read_json_auto('eval/gold.jsonl')")
assert db.execute('select count(*),count(distinct case_id) from frozen join gold using(case_id)').fetchone()==(208,208)
for row in db.execute("""select split,count(*),sum((p.decision=g.decision)::int),
sum((p.packs is not distinct from g.packs)::int),
sum((p.decision in ('primary','two_drops','consolidate') and (p.decision!=g.decision or p.packs is distinct from g.packs))::int)
from inputs join frozen p using(case_id) join gold g using(case_id) group by split order by split""").fetchall():
    print('%s: %s cases, %s matching actions, %s matching quantities, %s mismatched actionable plans'%row)
db.execute("create or replace temp view extracted as select case_id,packs,receipt,gate from gold")
db.execute(Path('route.sql').read_text())
assert db.execute("select count(*) from predicted p join gold g using(case_id) where p.decision is distinct from g.decision or least(a,b)<0").fetchone()[0]==0
print('Policy consistency with oracle inputs passed. No model results.')
