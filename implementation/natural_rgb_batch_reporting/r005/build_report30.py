"""N_locked=30 descriptive checkpoint, retaining failed clusters and pending labels."""
import csv, hashlib, json, shutil, sys, sqlite3
from collections import Counter
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;PROJECT=HERE.parents[2]
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_batch_21_30/r001'))
import batch as b
REPORT=b.OUT/'final30_report'

def save(name,value):
    p=REPORT/name;p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)

state=b.read(b.BATCH/'BATCH_EXECUTION_STATUS.json')
assert state['authorized_batch_processing_complete'] and state['N_locked']==30
assert not (b.BATCH/'clusters/q031').exists()
b.protect_check();REPORT.mkdir(exist_ok=False)
roots=b.previous_roots(30)+[b.root(30)]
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
        failure=b.read(ex/'EXECUTION_FAILURE.json');assert b.similar_output_failure(failure,aa) or b.retained_q016_failure(n,failure,b.read((b.OUT if n>=21 else b.PRIOR_OUT)/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')['archive_sha256'])
        failures.append({'ordinal':n,'question_id':q['question_id'],'failure':failure,'cost_usd':cost['charged_cost_usd'],'attempts':[{'attempt_id':a['attempt_id'],'role':a['role'],'error':b.read(ex/'errors'/f"{a['attempt_id']}.json"),'response_sha256':a['response_sha256']} for a in aa if a['parsed_output'] is None],'retained_without_replacement':True})
    if n>=3:b.terminal_verified(n)
    rows.append(row);packages.extend(b.read(ex/f'evidence_packages/run_{i}.json')['package_id'] for i in range(1,4))
    sources.append({'ordinal':n,'execution_root':str(ex),'file_hashes':{p.relative_to(ex).as_posix():b.digest(p) for p in ex.rglob('*') if p.is_file() and p.suffix.lower() in ['.json','.jsonl']}})
assert len(set(packages))==90 and len({r['question_id'] for r in rows})==30
prefix=(b.BATCH/'LEDGER_PRE_BATCH.jsonl').read_bytes();ledger=b.LEDGER.read_bytes();assert ledger.startswith(prefix)
tail=[json.loads(line) for line in ledger[len(prefix):].splitlines()];settled=[e for e in tail if e['event']=='ATTEMPT_SETTLED']
batch_cost=sum(Decimal(r['api_cost_usd']) for r in rows[20:]);experiment_cost=sum(Decimal(r['api_cost_usd']) for r in rows)
assert batch_cost==sum(Decimal(e['amount_usd']) for e in settled)
assert len(settled)==sum(r['provider_attempts'] for r in rows[20:]) and tail[-1]['outstanding_reserved_upper_bound_usd']=='0'
complete=sum(r['execution_complete'] for r in rows);fc=b.label_counts(labels)
def numeric_stats(key):
    vals=[Decimal(str(r[key])) for r in rows if r[key] is not None]
    return {'n':len(vals),'min':str(min(vals)),'max':str(max(vals)),'mean':str(sum(vals)/len(vals)),'distinct_values':len(set(vals))} if vals else {'n':0}
summary={'status':'AUTHORIZED_BATCH_PROCESSING_COMPLETE_N30_HARD_STOP','timestamp_utc':b.now(),'N_locked':30,'N_started':30,'N_execution_complete':complete,'N_execution_failed':30-complete,'failed_ordinals':[f['ordinal'] for f in failures],'minimum_20_locked_questions_reached':True,'30_successful_clusters_reached':complete==30,'question_31_selected':False,'automatic_extension_authorized':False,'checkpoint_decision':'MANDATORY_STOP_AT_30_REVIEW_REQUIRED','batch_progression_and_sealing_pass':True,'all_30_clusters_execution_success':complete==30,'scientific_label_completion_pass':len(queue)==0 and fc['unresolved']==0,'false_consensus_completed_clusters':fc,'failed_cluster_FC_unavailable':30-complete,'manual_pending_complete_clusters':len(queue),'manual_seconds':None,'IAA':None,'support_labels_valid_outputs':dict(Counter(x['label'] for x in support_runs)),'support_outputs_from_failed_clusters':sum(not x['cluster_complete'] for x in support_runs),'valid_generator_runs':sum(r['valid_generator_runs'] for r in rows),'provider_attempts_all30':len(all_attempts),'provider_attempts_batch':len(settled),'retry_attempts_all30':sum(r['retry_attempts'] for r in rows),'cost_batch_usd':str(batch_cost),'cost_all30_experimental_usd':str(experiment_cost),'closing_cumulative_usd':b.read(b.root(30)/'COST_RECONCILIATION.json')['closing_cumulative_usd'],'cost_stats_all_locked_questions':numeric_stats('api_cost_usd'),'feature_stats_completed_clusters':{k:numeric_stats(k+'_overlap') for k in ['passage','document','source']},'all_billing_confirmed':all(a['billing_status']=='CONFIRMED_BILLED' for a in all_attempts),'outstanding_reservations_usd':'0','prepilot_inference':'EXPLORATORY_ONLY','manual_labels_inferred_from_chat_pass':False}
summary.update({'cost_definition':'Conservatively booked USD; includes one unverified Q16 HTTP403 charge at the frozen attempt upper bound.','confirmed_billed_all30_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']=='CONFIRMED_BILLED')),'conservative_unverified_booked_usd':str(sum(Decimal(a['charged_cost_usd']) for a in all_attempts if a['billing_status']!='CONFIRMED_BILLED')),'unverified_attempt_count':sum(a['billing_status']!='CONFIRMED_BILLED' for a in all_attempts),'unsupported_agreement_completed_clusters':b.label_counts([{'false_consensus':x['unsupported_agreement']} for x in labels]),'majority_status_counts_completed':dict(Counter(r['majority'] for r in rows if r['execution_complete']))})
assert complete==state['N_execution_complete'] and summary['unverified_attempt_count']==1

def applicable_counts(field):
    rr=[r for r in rows if r['execution_complete']]
    return {'positive':sum(r[field] is True for r in rr),'negative':sum(r[field] is False for r in rr),'unresolved':sum(r[field] is None and r['majority']!='NO_MAJORITY' for r in rr),'not_applicable_no_majority':sum(r[field] is None and r['majority']=='NO_MAJORITY' for r in rr),'null_total':sum(r[field] is None for r in rr),'determinate_denominator':sum(r[field] is not None for r in rr),'total':len(rr)}
for row in rows:
    if row['execution_complete'] and row['majority']=='NO_MAJORITY' and row['false_consensus'] is None:row['fc_display']='NOT_APPLICABLE_NO_MAJORITY'
summary['false_consensus_completed_clusters']=applicable_counts('false_consensus')
summary['unsupported_agreement_completed_clusters']=applicable_counts('unsupported_agreement')
summary['new_batch_ordinals']=[21,30]
summary['new_batch_complete']=sum(r['execution_complete'] for r in rows[20:])
summary['new_batch_failed']=sum(not r['execution_complete'] for r in rows[20:])
summary['scope_amendment_at_N20']='Owner fixed final N_locked=30 and deferred review; N25 progress-only, prior N20 pause preserved.'
summary['null_interpretation']='Pending/unresolved, no-majority/not-applicable and execution-failure/unavailable are separate; frozen labels unchanged.'
fc=summary['false_consensus_completed_clusters'];ua=summary['unsupported_agreement_completed_clusters']
save('SUMMARY.json',summary);save('CLUSTER_METRICS.json',rows);save('FAILURE_REGISTER.json',failures);save('SOURCE_MANIFEST.json',sources);save('restricted/ADJUDICATION_QUEUE.json',queue);save('SUPPORT_RUNS.json',support_runs)
with (REPORT/'CLUSTER_METRICS.csv').open('x',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
save('CHECKPOINT_DECISION.json',{'decision':'MANDATORY_STOP_AT_30_REVIEW_REQUIRED','N_locked':30,'basis':['Repeated schema output failures retained as feasibility observations.','Pending manual correctness and false-consensus labels prevent finalized prevalence assessment.','Human annotation time and inter-annotator reliability remain unmeasured.'],'permitted_after_review':['REVIEW_AND_CLOSE_PREPILOT','DESIGN_SEPARATE_NEXT_PHASE'],'extension_currently_authorized':False,'decision_maker':'project owner after Chat review'})
save('VALIDATION.json',{'passed':True,'N_locked':30,'complete':complete,'failed':30-complete,'unique_packages':90,'all_booked_costs_match_ledger':True,'one_provider_bill_unverified':True,'nulls_not_negatives':True,'protected_sources_unchanged':True,'no_question_31':True})
title='Natural-only RGB：30题最终执行汇总'
body=f'''# {title}

已到达30道独立锁定题的硬上限：{complete}题执行完成，{30-complete}题失败并保留封包。本次追加21–30题，其中{summary['new_batch_complete']}题完成、{summary['new_batch_failed']}题失败。第31题未选择，实验调用已停止。

这表示授权批次推进和封包完成，不表示所有题执行成功或人工科学标注完成。失败序号：{summary['failed_ordinals']}。第16题为已保留的外部Key总额度错误，其余失败为冻结次数内的输出校验失败；没有替换题目或追加超限重试。全部30题各自使用101/202/303重新检索，共90份独立package。

False-consensus：完成题中阳性{fc['positive']}、阴性{fc['negative']}、未决{fc['unresolved']}、无多数答案不适用{fc['not_applicable_no_majority']}；失败题另有{30-complete}题标签不可用。人工待判定{len(queue)}题。未决、不适用和失败不能记作阴性，不能据此宣称总体0%发生率。

Unsupported-agreement：完成题中阳性{ua['positive']}、阴性{ua['negative']}、未决{ua['unresolved']}、无多数答案不适用{ua['not_applicable_no_majority']}。它与false-consensus不同，不能替代正确性判定。有效support输出统计含失败簇已经产生的有效输出，详见SUPPORT_RUNS.json。

本次21–30题账本记账${batch_cost}；全部30题实验账本记账${experiment_cost}。其中已确认账单${summary['confirmed_billed_all30_usd']}，第16题HTTP403请求仍保守暂记${summary['conservative_unverified_booked_usd']}、实际账单未确认。含此前其他调用的账本累计${summary['closing_cumulative_usd']}，未释放预留为0。

最终N=30是在看到前20题之后由负责人明确决定。该修订将25题节点改为进度记录，并将审查和部分人工判定延后至30题；原20题checkpoint暂停记录及交付包完整保留。不能将本阶段描述为从研究开始即预注册的固定N=30设计，也不能声称执行了原先的20/25题适应性审查规则。

本阶段仅提供探索性pre-pilot证据。失败率、评价器可靠性、特征变化、标注负担和成本需要一起审查。人工耗时与IAA尚未测量。第20题原equivalence评价出现完整答案句与姓名被判为DIFFERENT的现象，已作为审查事项保留，未静默修改。

沿用冻结selector、模型、r004路由、prompt、parser、标签算法和每逻辑调用最多2次attempt；未增加Key额度查询或compatibility smoke。新批次仅调整隔离命名空间、序号范围和累计统计。当前执行决定：MANDATORY_STOP_AT_30_REVIEW_REQUIRED。后续先完成统一审查和明确的人工判定；本授权不允许再扩大题数。
'''
(REPORT/'README_START_HERE.md').write_text(body,encoding='utf-8')
db=sqlite3.connect(REPORT/'ANALYSIS.sqlite3');db.row_factory=sqlite3.Row
db.execute('CREATE TABLE cluster_metrics ('+', '.join('"'+k+'"' for k in rows[0])+')')
db.executemany('INSERT INTO cluster_metrics VALUES ('+','.join('?' for _ in rows[0])+')',[list(r.values()) for r in rows])
db.execute('CREATE TABLE support_runs (ordinal, run_id, label, cluster_complete)');db.executemany('INSERT INTO support_runs VALUES (?,?,?,?)',[list(r.values()) for r in support_runs])
queries={'support':'SELECT label, COUNT(*) AS count FROM support_runs GROUP BY label ORDER BY label','cost':'SELECT ordinal, CAST(api_cost_usd AS REAL) AS cost_usd FROM cluster_metrics ORDER BY ordinal','questions':'SELECT * FROM cluster_metrics ORDER BY ordinal'}
src={'id':'metrics','label':'30道已锁定题的封包与账本汇总','path':'CLUSTER_METRICS.csv','query':{'description':'失败保留；未决标签不转换为阴性。'}}
sources_art=[src];datasets={};charts=[];tables=[]
for key,sql in queries.items():
    datasets[key]=[dict(x) for x in db.execute(sql)]
    source={'id':key+'_sql','label':'SQLite实际查询：'+key,'path':'ANALYSIS.sqlite3','query':{'sql':sql,'language':'sql','engine':'sqlite','tables_used':['support_runs' if key=='support' else 'cluster_metrics'],'description':'逐题封包派生数据；保持缺失值。'}};sources_art.append(source)
    if key=='questions':tables.append({'id':key,'title':'30题状态与费用','dataset':key,'sourceId':source['id'],'source':source,'columns':[{'field':k,'label':v} for k,v in [('ordinal','序号'),('question_id','Question ID'),('status','状态'),('fc_display','FC标签'),('api_cost_usd','USD'),('provider_attempts','Attempts')]]})
    else:charts.append({'id':key,'title':'有效support输出标签（含失败簇已产生的有效输出）' if key=='support' else '逐题账本金额（含一笔保守暂记费用）','type':'bar','dataset':key,'sourceId':source['id'],'source':source,'encodings':{'x':{'field':'label' if key=='support' else 'ordinal','type':'nominal' if key=='support' else 'ordinal'},'y':{'field':'count' if key=='support' else 'cost_usd','type':'quantitative'}}})
db.commit();db.close();save('REPORT_QUERIES.json',queries)
tables[0]['defaultSort']={'field':'ordinal','direction':'asc'}
paragraphs=body.strip().split('\n\n')
blocks=[{'id':'section-'+str(i),'type':'markdown','body':text,'sourceId':'metrics'} for i,text in enumerate(paragraphs)]
blocks.extend([{'id':'support-chart','type':'chart','chartId':'support'},{'id':'cost-chart','type':'chart','chartId':'cost'},{'id':'question-table','type':'table','tableId':'questions'}])
save('artifact.json',{'surface':'report','manifest':{'version':1,'surface':'report','title':title,'generatedAt':summary['timestamp_utc'],'blocks':blocks,'charts':charts,'tables':tables,'sources':sources_art},'snapshot':{'version':1,'status':'ready','generatedAt':summary['timestamp_utc'],'datasets':datasets},'sources':sources_art})
print(json.dumps(summary,ensure_ascii=True))
