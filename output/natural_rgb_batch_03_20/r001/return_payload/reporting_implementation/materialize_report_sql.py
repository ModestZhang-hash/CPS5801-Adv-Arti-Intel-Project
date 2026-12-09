"""Materialize the actual report queries required by the portable chart renderer."""
import json
import sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]/'output/natural_rgb_batch_03_20/r001/interruption_report'
artifact=json.loads((ROOT/'artifact.json').read_text(encoding='utf-8'))
rows=json.loads((ROOT/'CLUSTER_METRICS.json').read_text(encoding='utf-8'))
db=sqlite3.connect(ROOT/'ANALYSIS.sqlite3');db.row_factory=sqlite3.Row
db.execute('CREATE TABLE cluster_metrics ('+', '.join('"'+k+'"' for k in rows[0])+')')
db.executemany('INSERT INTO cluster_metrics VALUES ('+','.join('?' for _ in rows[0])+')',[list(r.values()) for r in rows])
db.execute('CREATE TABLE support_runs (ordinal INTEGER, run_id TEXT, label TEXT)')
sources=json.loads((ROOT/'SOURCE_MANIFEST.json').read_text(encoding='utf-8'))
for item in sources:
    p=Path(item['execution_root'])/'EVIDENCE_SUPPORT.json'
    if p.exists():
        for r in json.loads(p.read_text(encoding='utf-8'))['runs']:db.execute('INSERT INTO support_runs VALUES (?,?,?)',(item['ordinal'],r['run_id'],r['label']))
queries={'support':'SELECT label, COUNT(*) AS count FROM support_runs GROUP BY label ORDER BY label',
         'cost':'SELECT ordinal, CAST(api_cost_usd AS REAL) AS cost_usd FROM cluster_metrics ORDER BY ordinal',
         'questions':'SELECT * FROM cluster_metrics ORDER BY ordinal'}
base={'id':'metrics','label':'6道已锁定题的封包汇总','path':'CLUSTER_METRICS.csv','query':{'description':'每题执行状态、未决标签与费用，详见报告口径。'}}
artifact['manifest']['sources']=[base];artifact['sources']=[base]
for item in artifact['manifest']['charts']+artifact['manifest']['tables']:
    dataset=item['dataset'];query=queries[dataset]
    artifact['snapshot']['datasets'][dataset]=[dict(r) for r in db.execute(query)]
    source={'id':dataset+'_sql','label':'实际执行的SQLite报告查询：'+dataset,'path':'ANALYSIS.sqlite3','query':{'sql':query,'language':'sql','engine':'sqlite','tables_used':['support_runs' if dataset=='support' else 'cluster_metrics'],'description':'从已保存的逐题封包派生表查询；不补齐未决标签。'}}
    item['source']=source;item['sourceId']=source['id'];artifact['manifest']['sources'].append(source);artifact['sources'].append(source)
db.commit();db.close()
(ROOT/'artifact.json').write_text(json.dumps(artifact,ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'REPORT_QUERIES.json').write_text(json.dumps(queries,indent=2),encoding='utf-8')
