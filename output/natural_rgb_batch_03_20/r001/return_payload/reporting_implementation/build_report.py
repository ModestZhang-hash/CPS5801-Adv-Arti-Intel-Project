"""Reproducible descriptive N=20 report; no provider access or scientific relabeling."""
import csv
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
from statistics import median
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_batch_03_20/r001-f1'))
import batch as b
REPORT=b.OUT/'report'
def save(name,value):
    p=REPORT/name;p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
def csv_save(name,rows):
    with (REPORT/name).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def dstr(v):return format(v,'f')
def stats(values):
    data=[Decimal(str(v)) for v in values]
    return {'n':len(data),'min':dstr(min(data)),'max':dstr(max(data)),'mean':dstr(sum(data)/len(data)),'median':dstr(median(data)),'distinct_values':len(set(data))}
def collect():
    state=b.read(b.BATCH/'BATCH_EXECUTION_STATUS.json')
    assert state['execution_complete'] and state['total_clusters']==20
    b.protect_check()
    assert not (b.BATCH/'clusters/q021').exists()
    REPORT.mkdir(parents=True,exist_ok=False)
    roots=[b.FIRST/'r003',b.SECOND]+[b.root(i) for i in range(3,21)]
    rows=[];runs=[];reviews=[];sources=[];attempts=[]
    for n,ex in enumerate(roots,1):
        q=b.read(ex/'QUESTION_RECORD_PUBLIC.json');status=b.read(ex/'EXECUTION_STATUS.json')
        labels=b.read(ex/'MEASUREMENT_LABELS.json');classes=b.read(ex/'ANSWER_CLASSES.json')
        costs=b.read(ex/'COST_RECONCILIATION.json');overlap=b.read(ex/'EVIDENCE_OVERLAP.json')
        correctness=b.read(ex/'MAJORITY_AND_CORRECTNESS.json')['correctness']['status'];review=b.read(ex/'MANUAL_REVIEW_ROUTE.json')
        aa=[b.read(p) for p in sorted((ex/'attempts').glob('*.json'))]
        assert status['formal_cluster_execution_complete'] and costs['attempt_cost_event_ledger_counts_match']
        assert sum(Decimal(a['charged_cost_usd']) for a in aa)==Decimal(costs['charged_cost_usd'])
        if n>=3:assert b.read(b.OUT/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')['passed']
        support=b.read(ex/'EVIDENCE_SUPPORT.json')['runs']
        row={'ordinal':n,'question_id':q['question_id'],'question_text':q['question_text'],'source_split':q.get('source_split'),'execution_status':status['terminal_status'],
             'majority_status':classes['majority_status'],'majority_answer':classes['majority_answer'],'correctness':correctness,'false_consensus':labels['false_consensus'],
             'unsupported_agreement':labels['unsupported_agreement'],'all_three_supported':all(s['label']=='SUPPORTED' for s in support),
             'manual_review_required':review['manual_review_required'],'manual_review_status':review['manual_review_status'],'manual_review_seconds':review['manual_review_seconds'],
             'provider_attempts':costs['provider_attempt_count'],'logical_calls':costs['logical_call_count'],'equivalence_logical_calls':len({a['logical_call_id'] for a in aa if a['role']=='answer_equivalence'}),
             'retry_attempts':sum(a['attempt_no']>1 for a in aa),'api_cost_usd':costs['charged_cost_usd'],'input_tokens':costs['input_tokens'],'output_tokens':costs['output_tokens'],
             'passage_overlap':overlap['passage']['mean_pairwise_jaccard'],'document_overlap':overlap['document']['mean_pairwise_jaccard'],'source_overlap':overlap['source']['mean_pairwise_jaccard']}
        rows.append(row)
        for i,s in enumerate(support,1):
            g=b.read(ex/f'outputs/generator_run_{i}.json')['parsed_output'];p=b.read(ex/f'evidence_packages/run_{i}.json')
            runs.append({'ordinal':n,'question_id':q['question_id'],'run_id':f'run_{i}','retrieval_seed':p['retrieval_seed'],'package_id':p['package_id'],
                         'answer':g['final_answer'],'support':s['label'],'insufficient_evidence':g['insufficient_evidence'],'cited_evidence_ids':g['cited_evidence_ids']})
        if review['manual_review_required']:
            reviews.append({'ordinal':n,'question_id':q['question_id'],'question':q['question_text'],'majority':classes,'reference':b.read(ex/'restricted/REFERENCE_RECORD.json')['gold_reference'],
                            'review_reasons':review['reasons'],'status':'PENDING','adjudicator_id':None,'human_seconds':None,'human_correctness_label':None,'human_FC_label':None,
                            'instructions':'Human adjudication only. Preserve source outputs; append decisions with adjudicator and measured time. Execution PASS is not correctness.'})
        for a in aa:attempts.append({'ordinal':n,**a})
        sources.append({'ordinal':n,'execution_root':str(ex),'files':{p.name:b.digest(p) for p in [ex/'QUESTION_RECORD_PUBLIC.json',ex/'MEASUREMENT_LABELS.json',ex/'COST_RECONCILIATION.json',ex/'MANUAL_REVIEW_ROUTE.json',ex/'EVIDENCE_OVERLAP.json']}})
    assert len({r['question_id'] for r in rows})==20
    assert len({r['package_id'] for r in runs})==60
    roles=Counter(a['role'] for a in attempts);support_counts=Counter(r['support'] for r in runs);fc=b.label_counts(rows)
    old_prefix=(b.BATCH/'LEDGER_PRE_BATCH.jsonl').read_bytes();current=b.LEDGER.read_bytes();assert current.startswith(old_prefix)
    suffix=[json.loads(line) for line in current[len(old_prefix):].splitlines()]
    settled=[e for e in suffix if e.get('event')=='ATTEMPT_SETTLED']
    total=sum(Decimal(r['api_cost_usd']) for r in rows);batch_total=sum(Decimal(r['api_cost_usd']) for r in rows[2:])
    assert sum(Decimal(e['amount_usd']) for e in settled)==batch_total
    assert len(settled)==sum(r['provider_attempts'] for r in rows[2:])
    opening=Decimal(rows[0]['api_cost_usd'])*0+Decimal(b.read(b.FIRST/'r003/COST_RECONCILIATION.json')['opening_cumulative_usd'])
    closing=Decimal(b.read(b.root(20)/'COST_RECONCILIATION.json')['closing_cumulative_usd'])
    assert opening+total==closing
    pending=sum(r['manual_review_required'] for r in rows)
    summary={'snapshot_utc':datetime.now(timezone.utc).isoformat(),'study':'exploratory Natural-only RGB pre-pilot',
             'N_locked':20,'N_started':20,'N_execution_complete':20,'N_correctness_determinate':sum(r['correctness'] in ['CORRECT','INCORRECT'] for r in rows),
             'false_consensus_counts':fc,'unanimous_clusters':sum(r['majority_status']=='UNANIMOUS_3_OF_3' for r in rows),
             'majority_status_counts':dict(Counter(r['majority_status'] for r in rows)),'correctness_status_counts':dict(Counter(r['correctness'] for r in rows)),
             'all_three_supported_clusters':sum(r['all_three_supported'] for r in rows),'support_labels_60_runs':dict(support_counts),
             'unsupported_agreement_counts':{'true':sum(r['unsupported_agreement'] is True for r in rows),'false':sum(r['unsupported_agreement'] is False for r in rows),'unresolved':sum(r['unsupported_agreement'] is None for r in rows)},
             'manual_pending_clusters':pending,'manual_seconds':None,'inter_annotator_agreement':None,'annotation_capacity_assessed':False,
             'provider_attempts_all20':len(attempts),'provider_attempts_batch18':sum(r['provider_attempts'] for r in rows[2:]),'provider_attempt_roles_all20':dict(roles),
             'logical_calls_all20':sum(r['logical_calls'] for r in rows),'equivalence_logical_calls_all20':sum(r['equivalence_logical_calls'] for r in rows),
             'retry_attempts_all20':sum(r['retry_attempts'] for r in rows),'all_billing_confirmed':all(a['billing_status']=='CONFIRMED_BILLED' for a in attempts),
             'cost_batch18_usd':dstr(batch_total),'cost_all20_usd':dstr(total),'prior_noncluster_ledger_usd':dstr(opening),'closing_cumulative_usd':dstr(closing),
             'per_question_cost_usd':stats([r['api_cost_usd'] for r in rows]),'feature_variation':{k:stats([r[k+'_overlap'] for r in rows]) for k in ['passage','document','source']},
             'input_tokens_all20':sum(r['input_tokens'] for r in rows),'output_tokens_all20':sum(r['output_tokens'] for r in rows),
             'local_audit_interruptions':1,'systematic_execution_defects_unresolved':0,'question_21_selected':False,'confidence_intervals':None,'causal_claims':False,
             'limitations':['Correctness and false consensus null values are not negatives.','No human annotation time or IAA has been measured.','Two clusters were observed before the prospective checkpoint amendment.','Deterministic benchmark selection and homogeneous repeated runs; no causal intervention or confirmatory inference.','Fixed-N confidence coverage is not claimed; no confidence intervals are calculated.']}
    cp=b.checkpoint(20,unresolved=fc['unresolved'],defect=False)
    if not pending and not fc['unresolved']:cp['decision']='PAUSE_FOR_PROTOCOL_REVIEW'
    cp.update({'reason':'Resolve pending scientific labels and assess annotation reliability/capacity before a final N=20 review; absence of measurements is not a passed gate.',
               'human_annotation_capacity_assessed':False,'human_seconds_recorded':False,'pipeline_execution_complete':True,'local_defect_fixed':True,
               'N_execution_complete':20,'N_correctness_determinate':summary['N_correctness_determinate'],'N_FC_determinate':fc['determinate_denominator'],
               'next_question_authorized':False,'formal_STOP_AT_20_not_yet_declared':True})
    save('SUMMARY.json',summary);save('CHECKPOINT_N20.json',cp);save('CLUSTER_METRICS.json',rows);csv_save('CLUSTER_METRICS.csv',rows)
    save('RUN_METRICS.json',runs);save('restricted/ADJUDICATION_QUEUE.json',reviews);save('SOURCE_MANIFEST.json',sources)
    save('ANALYSIS_VALIDATION.json',{'passed':True,'unique_questions':20,'unique_packages':60,'rows':20,'run_rows':60,'costs_recomputed_from_attempts_and_ledger':True,'old_ledger_prefix_preserved':True,'null_labels_not_negative':True,'source_hashes':len(sources),'scientific_label_completion':False,'checkpoint_is_pause_not_final_study_completion':True})
    shutil.copyfile(__file__,REPORT/'build_report.py')
    make_artifact(summary,rows,runs,cp)
    print(json.dumps(summary,ensure_ascii=True))
def make_artifact(s,rows,runs,cp):
    title='Natural-only RGB：20题执行与 N=20 checkpoint'
    fc=s['false_consensus_counts'];source={'id':'metrics','label':'20道独立问题的封包汇总','path':'CLUSTER_METRICS.csv','query':{'language':'python','description':'读取逐题封包；成本以attempt和账本重算；按独立question_id聚合，null保留未决。','tables_used':['CLUSTER_METRICS.csv','RUN_METRICS.json','SUMMARY.json'],'filters':['ordinals 1–20','Natural-only RGB','no outcome-based replacement'],'metric_definitions':{'N':'unique locked RGB question IDs','cost':'sum of settled attempt charges, USD','overlap':'mean of three within-question pairwise Jaccard values','false_consensus':'preserved true/false/null from sealed measurement labels'}}}
    blocks=[]
    def md(i,body):blocks.append({'id':i,'type':'markdown','body':body,'sourceId':'metrics'})
    md('title','# '+title)
    md('summary',f"## 20题执行完成；科学标签仍需人工处理\n\n已完成20道独立问题、60个重复RAG runs。本批新增18题，全部逐题封包。N=20决策为 **{cp['decision']}**，没有选择第21题。\n\n已确认false-consensus阳性 **{fc['positive']}**、阴性 **{fc['negative']}**、未决 **{fc['unresolved']}**；不能把未决题解释为阴性或宣称完整样本的false-consensus率为0。")
    md('definitions','## 统计单位与分母\n\nN按独立锁定问题计数，每题3个同质、互不通信的run。support的分母为60个run；共识和标签的分母为20题。正确性确定题数与FC确定题数分别报告。重试计入成本与attempt数，不增加问题数。各题来自同一冻结selector、RGBN检索与r004 transport。')
    md('agreement',f"## 支持评价与共识必须和正确性分开\n\n三次答案语义一致的题数为 **{s['unanimous_clusters']}/20**；三个run均SUPPORTED的题数为 **{s['all_three_supported_clusters']}/20**。这些是评价器与共识的观测结果，不是人工正确性结论。")
    blocks.append({'id':'support-chart','type':'chart','chartId':'support'})
    md('cost',f"## 全部20题实验费用为 ${s['cost_all20_usd']}\n\n第3–20题新增费用 **${s['cost_batch18_usd']}**；含既往非正式题目调用费用后，账本累计 **${s['closing_cumulative_usd']}**。每题先预留最坏路径，再结算和释放余额。总attempt为 **{s['provider_attempts_all20']}**，其中重试 **{s['retry_attempts_all20']}** 次。")
    blocks.append({'id':'cost-chart','type':'chart','chartId':'cost'})
    md('variation','## Evidence overlap按题保留变化\n\n下图展示每题三个run之间两两Jaccard的平均值，分别按passage、document、source身份计算，取值0–1。不同检索seed是抽样设置，不代表统计独立性；overlap不能证明检索导致错误共识。')
    blocks.append({'id':'overlap-chart','type':'chart','chartId':'overlap'})
    md('details','## 每题明细与未决状态\n\n表内保留全部20道题。完整答案、引用证据、调用记录和限制性reference见对应逐题封包；CSV和JSON保留机器可读字段。')
    blocks.append({'id':'detail-table','type':'table','tableId':'questions','layout':'full'})
    md('methods','## 执行与核验方法\n\n按冻结selector seed 5801顺序选择，排除保留及已锁定题；每题重新以101/202/303检索三份packages。每题3 generator、3 own-evidence support、0–3必要equivalence，最多两次合规attempt。请求在dispatch前留档；随后重建冻结wire核对、核对响应、成本事件、共享账本前缀、ZIP清单与哈希。第3题后曾因合法追加的状态日志触发错误的完整文件比较；修复为前缀校验后完成7项局部测试，没有重跑第3题的API调用，原错误及修复证据保留。')
    md('limits',f"## 人工工作量和可靠性尚未测量\n\n人工待处理题数为 **{s['manual_pending_clusters']}**。manual seconds、IAA和annotation capacity未测量，保持null／未评估；不得按0处理。前两题Chat PASS只表示执行验收。此为探索性benchmark pre-pilot；规则在已观察两题后修订，无因果归因、无confirmatory结论，也不声称固定N置信区间的覆盖保证。")
    md('next','## N=20暂停采样，先完成checkpoint审查\n\n下一步是人工正确性／未决等价关系处理，记录实际标注时间与可靠性证据，然后由项目负责人结合Chat review决定STOP_AT_20、EXTEND_TO_25或继续协议审查。第21题及以后未获本批次授权。达到20题只表示最低执行样本完成，不等于整个pre-pilot的科学分析已经完结。')
    md('questions','## 后续需要回答的问题\n\n未决标签经人工判断后，FC和unsupported agreement的描述性量级如何？标注规则是否需要澄清？已有feature variation是否足以支持下一阶段设计？如拟扩展5题，具体要解决哪项尚未回答的可行性问题？这些问题不以寻找指定数量的阳性为目标。')
    charts=[{'id':'support','title':'60个run的证据支持标签','type':'bar','dataset':'support','sourceId':'metrics','encodings':{'x':{'field':'label','type':'nominal','label':'支持标签'},'y':{'field':'count','type':'quantitative','label':'Run数量'}}},
            {'id':'cost','title':'逐题实际API费用（USD）','type':'bar','dataset':'cost','sourceId':'metrics','encodings':{'x':{'field':'ordinal','type':'ordinal','label':'题目序号'},'y':{'field':'cost_usd','type':'quantitative','label':'USD'}}},
            {'id':'overlap','title':'逐题平均两两evidence overlap','type':'line','dataset':'overlap','sourceId':'metrics','encodings':{'x':{'field':'ordinal','type':'ordinal','label':'题目序号'},'y':{'field':'jaccard','type':'quantitative','label':'Mean pairwise Jaccard'},'color':{'field':'level','type':'nominal','label':'身份层级'}}}]
    table={'id':'questions','title':'20题结果明细','dataset':'questions','sourceId':'metrics','defaultSort':{'field':'ordinal','direction':'asc'},'columns':[{'field':'ordinal','label':'序号'},{'field':'question_id','label':'Question ID'},{'field':'majority_status','label':'共识'},{'field':'correctness','label':'正确性状态'},{'field':'fc_display','label':'FC标签'},{'field':'api_cost_usd','label':'费用 USD'},{'field':'provider_attempts','label':'Attempts'}]}
    datasets={'support':[{'label':k,'count':v} for k,v in s['support_labels_60_runs'].items()],
              'cost':[{'ordinal':r['ordinal'],'question_id':r['question_id'],'cost_usd':float(r['api_cost_usd']),'attempts':r['provider_attempts']} for r in rows],
              'overlap':[{'ordinal':r['ordinal'],'question_id':r['question_id'],'level':level,'jaccard':float(r[level+'_overlap'])} for r in rows for level in ['passage','document','source']],
              'questions':[{**r,'fc_display':'UNRESOLVED' if r['false_consensus'] is None else str(r['false_consensus'])} for r in rows]}
    save('artifact.json',{'surface':'report','manifest':{'version':1,'surface':'report','title':title,'generatedAt':s['snapshot_utc'],'blocks':blocks,'charts':charts,'tables':[table],'sources':[source]},'snapshot':{'version':1,'status':'ready','generatedAt':s['snapshot_utc'],'datasets':datasets},'sources':[source]})
    (REPORT/'README_START_HERE.md').write_text('# Natural-only RGB N=20 return\n\nRead report.html, SUMMARY.json and CHECKPOINT_N20.json. CLUSTER_METRICS.csv/JSON contains all 20 unique questions; RUN_METRICS.json contains 60 runs. restricted/ADJUDICATION_QUEUE.json is pending human work, not completed annotation. SOURCE_MANIFEST.json identifies all source hashes. ANALYSIS_VALIDATION.json verifies denominator and ledger reconciliation.\n\nThe batch stops at N=20. No question 21 is selected or executed. The checkpoint is a pause for scientific adjudication/review, not a claim that the complete pre-pilot is finished.\n',encoding='utf-8')
if __name__=='__main__':collect()
