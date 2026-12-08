"""Separate no-majority/not-applicable from pending labels without relabeling clusters."""
import csv,json,sqlite3
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]/'output/natural_rgb_batch_03_20/r001/checkpoint20_report'
def read(name):return json.loads((ROOT/name).read_text(encoding='utf-8'))
def write(name,value):(ROOT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
rows=read('CLUSTER_METRICS.json');summary=read('SUMMARY.json');artifact=read('artifact.json')
complete=[r for r in rows if r['execution_complete']]
no_majority=[r for r in complete if r['majority']=='NO_MAJORITY']
assert len(no_majority)==1 and no_majority[0]['ordinal']==20
for r in no_majority:
    assert r['false_consensus'] is None and r['manual_review_status']=='NOT_REQUIRED'
    r['fc_display']='NOT_APPLICABLE_NO_MAJORITY'
def counts(field):
    return {'positive':sum(r[field] is True for r in complete),'negative':sum(r[field] is False for r in complete),'unresolved':sum(r[field] is None and r['majority']!='NO_MAJORITY' for r in complete),'not_applicable_no_majority':sum(r[field] is None and r['majority']=='NO_MAJORITY' for r in complete),'null_total':sum(r[field] is None for r in complete),'determinate_denominator':sum(r[field] is not None for r in complete),'total':len(complete)}
summary['false_consensus_completed_clusters']=counts('false_consensus')
summary['unsupported_agreement_completed_clusters']=counts('unsupported_agreement')
summary['null_interpretation']='Frozen null retained: unresolved/pending and no-majority not-applicable are reported separately; failed clusters are separately unavailable.'
write('SUMMARY.json',summary);write('CLUSTER_METRICS.json',rows)
with (ROOT/'CLUSTER_METRICS.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
db=sqlite3.connect(ROOT/'ANALYSIS.sqlite3');db.row_factory=sqlite3.Row
db.execute("UPDATE cluster_metrics SET fc_display='NOT_APPLICABLE_NO_MAJORITY' WHERE ordinal=20")
db.commit();artifact['snapshot']['datasets']['questions']=[dict(r) for r in db.execute(read('REPORT_QUERIES.json')['questions'])];db.close()
body=(ROOT/'README_START_HERE.md').read_text(encoding='utf-8')
body=body.replace('阳性0、阴性0、未决15；失败题另有5题标签不可用。','阳性0、阴性0、未决14；另1题按冻结评价结果未形成多数答案，标签不适用；5道失败题标签不可用。')
body=body.replace('完成题中阳性1、阴性11、未决3。','完成题中阳性1、阴性11、未决2、无多数答案不适用1。')
body+='\n第20题的NO_MAJORITY来自冻结的equivalence评价结果，不代表人工复核已完成或FC阴性。原始equivalence判断和所有回答都保存在封包中，供checkpoint审查。\n'
(ROOT/'README_START_HERE.md').write_text(body,encoding='utf-8')
blocks=[{'id':'section-'+str(i),'type':'markdown','body':p,'sourceId':'metrics'} for i,p in enumerate(body.strip().split('\n\n'))]
blocks.extend([b for b in artifact['manifest']['blocks'] if b['type']!='markdown'])
artifact['manifest']['blocks']=blocks;write('artifact.json',artifact)
validation=read('VALIDATION.json');validation.update({'nulls_partitioned_by_majority_applicability':True,'unresolved_FC':14,'not_applicable_FC':1,'failed_FC_unavailable':5});write('VALIDATION.json',validation)
print(json.dumps({'false_consensus':summary['false_consensus_completed_clusters'],'unsupported_agreement':summary['unsupported_agreement_completed_clusters']}))
