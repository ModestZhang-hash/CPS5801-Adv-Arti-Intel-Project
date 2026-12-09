"""N_locked=30 descriptive checkpoint, retaining failed clusters and pending labels."""
import csv, hashlib, json, shutil, sys, sqlite3
from collections import Counter
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;PROJECT=HERE.parents[2]
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_batch_21_30/r001'))
import batch as b
REPORT=b.OUT/'blocked27_report'

def save(name,value):
    p=REPORT/name;p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

assert b.read(b.BATCH/'BATCH_INTERRUPTION.json')
assert not (b.BATCH/'clusters/q028').exists()
b.protect_check();REPORT.mkdir(exist_ok=False)
roots=b.previous_roots(27)+[b.root(27)]
rows=[];labels=[];queue=[];sources=[];all_attempts=[];packages=[];failures=[];support_runs=[]
for n,ex in enumerate(roots,1):
    q=b.read(ex/'QUESTION_RECORD_PUBLIC.json');st=b.read(ex/'EXECUTION_STATUS.json');cost=b.read(ex/'COST_RECONCILIATION.json')
    aa=[b.read(p) for p in sorted((ex/'attempts').glob('*.json'))]
    assert sum(Decimal(a['charged_cost_usd']) for a in aa)==Decimal(cost['charged_cost_usd'])
    all_attempts.extend([{'ordinal':n,**a} for a in aa])
    row={'ordinal':n,'question_id':q['question_id'],'question_text':q['question_text'],'execution_complete':st['formal_cluster_execution_complete'],'status':st['terminal_status'],'majority':'NOT_PRODUCED','correctness':'NOT_PRODUCED_EXECUTION_FAILURE','false_consensus':None,'fc_display':'UNAVAILABLE_EXECUTION_FAILURE','unsupported_agreement':None,'provider_attempts':len(aa),'retry_attempts':sum(a['attempt_no']>1 for a in aa),'api_cost_usd':cost['charged_cost_usd'],'valid_generator_runs':sum(a['role']=='generator' and a['parsed_output'] is not None for a in aa),'passage_overlap':None,'document_overlap':None,'source_overlap':None,'manual_review_status':'NOT_ELIGIBLE_EXECUTION_FAILURE'}
    for a in aa:
        if a['role']=='evidence_support' and a['parsed_output'] is not None:support_runs.append({'ordinal':n,'run_id':a['logical_call_id'],'label':a['parsed_output']['label'],'cluster_complete':st['formal_cluster_execution_complete']})
    if st['formal_cluster_execution_complete']:
        lab=b.read(ex/'MEASUREMENT_LABELS.json');mc=b.read(ex/'MAJORITY_AND_CORRECTNESS.json');review=b.read(ex/'MANUAL_REVIEW_ROUTE.json');ov=b.read(ex/'EVIDENCE_OVERLAP.json');labels.append(lab)
        row.update({'majority':mc['majority']['majority_status'],'correctness':mc['correctness']['status'],'false_consensus':lab['false_consensus'],'fc_display':'UNRESOLVED' if lab['false_consensus'] is None else str(lab['false_consensus']),'unsupported_agreement':lab['unsupported_agreement'],'manual_review_status':review['manual_review_status'],**{k+'_overlap':ov[k]['mean_pairwise_jaccard'] for k in ['passage','document','source']}})
        if review['manual_review_required']:queue.append({'ordinal':n,'question_id':q['question_id'],'question':q['question_text'],'majority':mc['majority'],'reference':b.read(ex/'restricted/REFERENCE_RECORD.json')['gold_reference'],'reasons':review['reasons'],'status':'PENDING','adjudicator_id':None,'human_seconds':None,'human_correctness':None,'human_false_consensus':None})
    else:
        failure=b.read(ex/'EXECUTION_FAILURE.json');assert (n==27 and failure['detail']=='non_retryable_provider_error') or b.similar_output_failure(failure,aa) or b.retained_q016_failure(n,failure,b.read((b.OUT if n>=21 else b.PRIOR_OUT)/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')['archive_sha256'])
        failures.append({'ordinal':n,'question_id':q['question_id'],'failure':failure,'cost_usd':cost['charged_cost_usd'],'attempts':[{'attempt_id':a['attempt_id'],'role':a['role'],'error':b.read(ex/'errors'/f"{a['attempt_id']}.json"),'response_sha256':a['response_sha256']} for a in aa if a['parsed_output'] is None],'retained_without_replacement':True})
    if 3<=n<27:b.terminal_verified(n)
    if n==27:assert b.read(b.OUT/'clusters/q027/CLUSTER_CROSSCHECK.json')['passed']
    rows.append(row);packages.extend(b.read(ex/f'evidence_packages/run_{i}.json')['package_id'] for i in range(1,4))
    sources.append({'ordinal':n,'execution_root':str(ex),'file_hashes':{p.relative_to(ex).as_posix():b.digest(p) for p in ex.rglob('*') if p.is_file() and p.suffix.lower() in ['.json','.jsonl']}})
assert len(set(packages))==81 and len({r['question_id'] for r in rows})==27
prefix=(b.BATCH/'LEDGER_PRE_BATCH.jsonl').read_bytes();ledger=b.LEDGER.read_bytes();assert ledger.startswith(prefix)
tail=[json.loads(line) for line in ledger[len(prefix):].splitlines()];settled=[e for e in tail if e['event']=='ATTEMPT_SETTLED']
batch_cost=sum(Decimal(r['api_cost_usd']) for r in rows[20:]);experiment_cost=sum(Decimal(r['api_cost_usd']) for r in rows)
assert batch_cost==sum(Decimal(e['amount_usd']) for e in settled)
assert len(settled)==sum(r['provider_attempts'] for r in rows[20:]) and tail[-1]['outstanding_reserved_upper_bound_usd']=='0'
complete=sum(r['execution_complete'] for r in rows);fc=b.label_counts(labels)
def numeric_stats(key):
    vals=[Decimal(str(r[key])) for r in rows if r[key] is not None]
    return {'n':len(vals),'min':str(min(vals)),'max':str(max(vals)),'mean':str(sum(vals)/len(vals)),'distinct_values':len(set(vals))} if vals else {'n':0}
summary={'status':'BLOCKED_AT_Q027_EXTERNAL_IN_FLIGHT_BUDGET','timestamp_utc':b.now(),'authorized_target':30,'N_locked':27,'N_started':27,'N_execution_complete':complete,'N_execution_failed':27-complete,'failed_ordinals':[f['ordinal'] for f in failures],'new_batch_ordinals_started':[21,27],'new_batch_complete':sum(r['execution_complete'] for r in rows[20:]),'new_batch_failed':sum(not r['execution_complete'] for r in rows[20:]),'question_28_selected':False,'batch_target_complete':False,'provider_attempts_all27':len(all_attempts),'provider_attempts_batch':len(settled),'retry_attempts_all27':sum(r['retry_attempts'] for r in rows),'manual_pending_complete_clusters':len(queue),'manual_seconds':None,'IAA':None,'valid_generator_runs':sum(r['valid_generator_runs'] for r in rows),'support_labels_valid_outputs':dict(Counter(x['label'] for x in support_runs)),'cost_batch_booked_usd':str(batch_cost),'cost_all27_experimental_booked_usd':str(experiment_cost),'confirmed_billed_all27_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']=='CONFIRMED_BILLED')),'conservative_unverified_booked_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']!='CONFIRMED_BILLED')),'unverified_attempt_count':sum(a['billing_status']!='CONFIRMED_BILLED' for a in all_attempts),'closing_cumulative_booked_usd':b.read(b.root(27)/'COST_RECONCILIATION.json')['closing_cumulative_usd'],'outstanding_reservations_usd':'0','all_provider_billing_confirmed':False,'prepilot_inference':'EXPLORATORY_ONLY','scope_amendment_at_N20':'Fixed target 30, deferred unified review; N25 progress-only; current target not reached.'}
def counts(field):
    rr=[r for r in rows if r['execution_complete']]
    return {'positive':sum(r[field] is True for r in rr),'negative':sum(r[field] is False for r in rr),'unresolved':sum(r[field] is None and r['majority']!='NO_MAJORITY' for r in rr),'not_applicable_no_majority':sum(r[field] is None and r['majority']=='NO_MAJORITY' for r in rr),'failed_unavailable':27-complete,'determinate_denominator':sum(r[field] is not None for r in rr)}
for r in rows:
    if r['execution_complete'] and r['majority']=='NO_MAJORITY' and r['false_consensus'] is None:r['fc_display']='NOT_APPLICABLE_NO_MAJORITY'
summary['false_consensus']=counts('false_consensus');summary['unsupported_agreement']=counts('unsupported_agreement')
external_path=b.root(27)/'transport_bridge/results/support_run_2_attempt_1.json'
external=b.read(external_path)['error']['sanitized_error_body']['error']
assert external['code']==402 and external['metadata']['reason']=='in_flight_budget_exhausted'
assert complete==19 and summary['unverified_attempt_count']==2
save('SUMMARY.json',summary);save('CLUSTER_METRICS.json',rows);save('FAILURE_REGISTER.json',failures);save('SOURCE_MANIFEST.json',sources);save('restricted/ADJUDICATION_QUEUE.json',queue);save('SUPPORT_RUNS.json',support_runs)
save('EXTERNAL_BLOCK.json',{'http_status':402,'provider_error':external,'source_path':str(external_path),'sha256':b.digest(external_path),'key_total_limit_exceeded':False,'codex_quota_exhaustion':False,'frozen_retry_policy_outcome':'non_retryable_provider_error; q027 sealed, no replay','next_action':'Allow external in-flight requests to settle or restore available credits, then resume from q028 under existing authority.','no_added_key_queries':True})
save('VALIDATION.json',{'passed':True,'scope':'partial N27 report and conservative bookkeeping, not N30 target completion','unique_questions':27,'unique_packages':81,'complete':complete,'failed':27-complete,'booked_costs_match_ledger':True,'unverified_provider_bills':2,'pending_not_negatives':True,'prior_sources_unchanged':True,'q028_not_selected':True})
with (REPORT/'CLUSTER_METRICS.csv').open('x',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
text=f'''# Natural-only RGB：第27题外部在途预算阻断

目标仍为30道锁定题，目前27题已处理：19题执行完成，8题失败封包。第28–30题尚未启动。本次21–27题新增4题完成、3题失败（24、25、27）。当前不是N30完成或批次PASS。

第27题已完成3个generator和第1个support，第2个support收到HTTP402，reason=in_flight_budget_exhausted。平台明确表示当前在途请求占用预算，可等待结算或补充credits。该响应不能证明Key总额度再次用尽，也不能证明账户余额永久耗尽。按现有规则停止、记账并封包，没有改重试规则、增加Key查询或重放请求。

全部27题实验记账${experiment_cost}，已确认${summary['confirmed_billed_all27_usd']}，保守未确认${summary['conservative_unverified_booked_usd']}（第16题与第27题两笔）。本次21–27题记账${batch_cost}，账本累计${summary['closing_cumulative_booked_usd']}。未释放预留为0。

False-consensus：{summary['false_consensus']}。人工队列{len(queue)}题，未决、无多数答案不适用及失败不可用分别保留，未记作阴性。Unsupported-agreement：{summary['unsupported_agreement']}。原始科学标签保持不变。

N=20之后固定扩展至30、25题仅记录进度的负责人修订已保存。前20题封包和原checkpoint记录完整保留。当前没有实验调用运行。待外部在途预算恢复后，从第28题继续；第27题保留失败，不替换或重跑。无需重新逐题授权。
'''
(REPORT/'README_START_HERE.md').write_text(text,encoding='utf-8')
print(json.dumps(summary,ensure_ascii=True))
