"""Report the observed batch interruption honestly; no retry, relabel or substitution."""
import csv
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;PROJECT=HERE.parents[2]
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_batch_03_20/r001-f1'))
import batch as b
REPORT=b.OUT/'interruption_report'
REPORT.mkdir(parents=True,exist_ok=False)
def save(name,value):
    p=REPORT/name;p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
roots=[b.FIRST/'r003',b.SECOND]+[b.root(n) for n in range(3,7)]
rows=[];valid_labels=[];queue=[];support=Counter();all_attempts=[];sources=[];packages=[]
for n,ex in enumerate(roots,1):
    q=b.read(ex/'QUESTION_RECORD_PUBLIC.json');st=b.read(ex/'EXECUTION_STATUS.json');cost=b.read(ex/'COST_RECONCILIATION.json')
    aa=[b.read(p) for p in sorted((ex/'attempts').glob('*.json'))]
    assert sum(Decimal(a['charged_cost_usd']) for a in aa)==Decimal(cost['charged_cost_usd'])
    all_attempts.extend([{'ordinal':n,**a} for a in aa])
    row={'ordinal':n,'question_id':q['question_id'],'question_text':q['question_text'],'execution_complete':st['formal_cluster_execution_complete'],'status':st['terminal_status'],
         'majority':'NOT_PRODUCED','correctness':'NOT_PRODUCED_EXECUTION_FAILURE','false_consensus':None,'fc_display':'UNAVAILABLE_EXECUTION_FAILURE','unsupported_agreement':None,
         'provider_attempts':len(aa),'retry_attempts':sum(a['attempt_no']>1 for a in aa),'api_cost_usd':cost['charged_cost_usd'],'valid_generator_runs':sum(a['role']=='generator' and a['parsed_output'] is not None for a in aa),
         'passage_overlap':None,'document_overlap':None,'source_overlap':None,'manual_review_status':'NOT_YET_ELIGIBLE_EXECUTION_FAILURE'}
    if st['formal_cluster_execution_complete']:
        labels=b.read(ex/'MEASUREMENT_LABELS.json');mc=b.read(ex/'MAJORITY_AND_CORRECTNESS.json');review=b.read(ex/'MANUAL_REVIEW_ROUTE.json');ov=b.read(ex/'EVIDENCE_OVERLAP.json')
        valid_labels.append(labels);support.update(x['label'] for x in b.read(ex/'EVIDENCE_SUPPORT.json')['runs'])
        row.update({'majority':mc['majority']['majority_status'],'correctness':mc['correctness']['status'],'false_consensus':labels['false_consensus'],
                    'fc_display':'UNRESOLVED' if labels['false_consensus'] is None else str(labels['false_consensus']),'unsupported_agreement':labels['unsupported_agreement'],
                    'manual_review_status':review['manual_review_status'],**{k+'_overlap':ov[k]['mean_pairwise_jaccard'] for k in ['passage','document','source']}})
        if review['manual_review_required']:
            queue.append({'ordinal':n,'question_id':q['question_id'],'question':q['question_text'],'majority':mc['majority'],'reference':b.read(ex/'restricted/REFERENCE_RECORD.json')['gold_reference'],'reasons':review['reasons'],
                          'status':'PENDING','adjudicator_id':None,'human_seconds':None,'human_correctness':None,'human_false_consensus':None})
    if n>=3:assert b.read(b.OUT/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')['passed']
    rows.append(row)
    packages.extend(b.read(ex/f'evidence_packages/run_{i}.json')['package_id'] for i in range(1,4))
    sources.append({'ordinal':n,'execution_root':str(ex),'file_hashes':{p.name:b.digest(p) for p in [ex/'QUESTION_RECORD_PUBLIC.json',ex/'EXECUTION_STATUS.json',ex/'COST_RECONCILIATION.json']}})
assert len(set(packages))==18 and len({r['question_id'] for r in rows})==6
assert sum(r['execution_complete'] for r in rows)==5
assert not b.root(7).exists()
b.protect_check()
prefix=(b.BATCH/'LEDGER_PRE_BATCH.jsonl').read_bytes();ledger=b.LEDGER.read_bytes();assert ledger.startswith(prefix)
tail=[json.loads(line) for line in ledger[len(prefix):].splitlines()];settled=[x for x in tail if x['event']=='ATTEMPT_SETTLED']
batch_cost=sum(Decimal(r['api_cost_usd']) for r in rows[2:]);experiment_cost=sum(Decimal(r['api_cost_usd']) for r in rows)
assert sum(Decimal(x['amount_usd']) for x in settled)==batch_cost
assert len(settled)==sum(r['provider_attempts'] for r in rows[2:])
assert tail[-1]['outstanding_reserved_upper_bound_usd']=='0'
fc=b.label_counts(valid_labels)
summary={'status':'BATCH_INTERRUPTED_PROTOCOL_OUTPUT_VALIDITY_FAILURE','timestamp_utc':b.now(),'authorized_target':20,'N_locked':6,'N_started':6,'N_execution_complete':5,
         'new_clusters_complete':3,'new_clusters_failed':1,'new_clusters_not_started':14,'valid_generator_runs':sum(r['valid_generator_runs'] for r in rows),
         'false_consensus_completed_clusters':fc,'failed_cluster_FC_unavailable':1,'manual_pending_complete_clusters':len(queue),'manual_seconds':None,'IAA':None,
         'support_labels_valid_runs':dict(support),'provider_attempts_all6':len(all_attempts),'provider_attempts_batch':len(settled),'retry_attempts_all6':sum(r['retry_attempts'] for r in rows),
         'cost_batch_usd':format(batch_cost,'f'),'cost_all6_experimental_usd':format(experiment_cost,'f'),'closing_cumulative_usd':b.read(b.root(6)/'COST_RECONCILIATION.json')['closing_cumulative_usd'],
         'all_billing_confirmed':all(a['billing_status']=='CONFIRMED_BILLED' for a in all_attempts),'outstanding_reservations_usd':'0','quota_caused_interruption':False,'question_7_selected':False,
         'N20_checkpoint_reached':False,'prepilot_minimum_completed':False,'execution_PASS_for_whole_batch':False,'causal_attribution_established':False}
prompt=PROJECT/'implementation/cp0_20/canonical_artifact_materialization/r001/canonical_artifacts/cp0_13_generator_prompt_v1.json'
violations=[]
for i in [1,2]:
    rp=b.root(6)/f'responses/generator_run_1_attempt_{i}.json';raw=b.read(rp)['raw_response'];out=json.loads(raw['choices'][0]['message']['content'])
    assert out['insufficient_evidence'] is True and out['final_answer']=='' and len(out['cited_evidence_ids'])>0
    violations.append({'attempt':i,'response_sha256':b.digest(rp),'http_status':200,'finish_reason':raw['choices'][0]['finish_reason'],'output':out,'violation':'nonempty citation array while insufficient_evidence=true'})
diagnosis={'question_ordinal':6,'question_id':rows[-1]['question_id'],'failure':'two model output semantic-rule violations; retry policy exhausted','frozen_prompt_path':str(prompt),'frozen_prompt_sha256':b.digest(prompt),
           'applicable_rule':'If insufficient_evidence is true, cited_evidence_ids must be an empty array.','parser_matches_frozen_rule':True,'attempts':violations,
           'not_caused_by':['Codex quota','network failure','provider identity mismatch','truncated response','the repaired q003 append-only audit defect'],
           'automatic_recovery_permitted':False,'prohibited_automatic_actions':['third attempt for this logical call','delete citations and pretend model complied','replace question','skip failed cluster and conceal incomplete minimum'],
           'next_review_options':['Record the failed cluster as a feasibility observation and explicitly decide whether a protocol amendment permits subsequent distinct questions without replacement.','If changing abstention handling or prompts, version and test the change prospectively and define treatment of pre-amendment data.','Any extra attempt for this already exhausted logical call requires an explicit protocol exception and a new reservation; no such call has been made.']}
save('SUMMARY.json',summary);save('CLUSTER_METRICS.json',rows);save('FAILURE_DIAGNOSIS.json',diagnosis);save('SOURCE_MANIFEST.json',sources);save('restricted/ADJUDICATION_QUEUE.json',queue)
with (REPORT/'CLUSTER_METRICS.csv').open('x',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
save('VALIDATION.json',{'passed':True,'scope':'partial execution report, not completion of 20-question target','questions':6,'complete':5,'failed':1,'packages':18,'nulls_not_negatives':True,'costs_match_attempts_and_ledger':True,'protected_sources_unchanged':True,'old_ledger_prefix_unchanged':True,'no_outstanding_reservation':True})
title='Natural-only RGB批次：第6题协议阻断与阶段汇总'
src={'id':'metrics','label':'逐题封包与账本汇总','path':'CLUSTER_METRICS.csv','query':{'language':'python','description':'以独立question_id汇总6道已锁定题，保留失败题；成本从attempt与账本重算；未决与未生成标签不记为阴性。','tables_used':['CLUSTER_METRICS.csv','SUMMARY.json','FAILURE_DIAGNOSIS.json'],'filters':['ordinals 1–6; q7–q20 not selected','five complete, one protocol failure'],'metric_definitions':{'N_locked':'unique selected question IDs','N_complete':'clusters completing the required call path','cost':'settled attempt charges in USD, including failed outputs','FC':'frozen true/false/null, with failed cluster labels unavailable'}}}
blocks=[]
def md(i,t):blocks.append({'id':i,'type':'markdown','body':t,'sourceId':'metrics'})
md('title','# '+title)
md('summary',f"## 5题完成，第6题已失败封包；未达到20题目标\n\n本批次授权第3–20题。目前新增第3、4、5题完成，第6题的第一个generator连续两次违反冻结输出语义规则，已自动结算、释放预留并封包。未选择第7题。该停止不是Codex额度导致，也不是整个批次PASS。")
md('definitions','## 计数口径：6题锁定，5题完成，1题失败\n\n每题是一个独立RGB问题，计划包含3个同质重复RAG runs。现有15个有效generator runs；失败题的两次输出不计为有效run，但都计入成本。标签统计以5道完成题为来源；第6题没有生成科学标签。')
md('failure','## 第6题模型输出违反了明确的空引用规则\n\n两次响应均为HTTP 200、正常结束，且模型身份符合要求。它们设置 insufficient_evidence=true、final_answer为空，却分别返回2个和5个引用编号。CP0-13明确要求此时cited_evidence_ids为空数组。解析器正确拒绝输出；最多两次attempt已耗尽。不能自动增补第三次调用、删除引用后伪装合规，或替换题目继续。')
md('labels',f"## 尚未形成完整的false-consensus统计\n\n完成题中，已确认阳性 **{fc['positive']}**、已确认阴性 **{fc['negative']}**、未决 **{fc['unresolved']}**；另外1道失败题没有标签。尚未确认阳性不能解释为0%的发生率。人工待判定 **{len(queue)}** 题，人工耗时和IAA未测量。")
blocks.append({'id':'support-chart','type':'chart','chartId':'support'})
md('cost',f"## 本批已结算费用 ${summary['cost_batch_usd']}\n\n全部6道已启动题的实验费用为 **${summary['cost_all6_experimental_usd']}**；包含此前其他调用后，账本累计 **${summary['closing_cumulative_usd']}**。本批 **{summary['provider_attempts_batch']}** 次attempt，所有费用已确认，无未释放预留。失败题成本包含在内。")
blocks.append({'id':'cost-chart','type':'chart','chartId':'cost'})
md('detail','## 逐题状态保留，不补题替换\n\n第1、2题为此前完成并经用户转述Chat执行验收PASS的题；第3–5题为本批完成；第6题作为流程可行性的真实失败观测保留。')
blocks.append({'id':'table','type':'table','tableId':'questions'})
md('methods','## 冻结方法和局部修复记录\n\n沿用selector seed5801、每题独立101/202/303检索、冻结模型和r004路由。请求在调用前保存，响应、身份、attempt成本、账本和ZIP逐题交叉核验。第3题后曾发生状态日志合法追加却被按完整文件不变检查的审计错误；修复为原前缀不变校验，7项局部测试通过，未重复任何已完成API调用。此修复与第6题的模型输出违规是两个不同问题。')
md('limits','## 这是中断报告，不是N=20 checkpoint\n\n未达到最低20题，不能宣称pre-pilot完成。5题的正确性待人工处理；失败题不能作为FC阴性。没有因果干预、独立agent假设、confirmatory检验或置信区间保证。停止与封包已完成，当前没有实验调用运行。')
md('next','## 后续先审查输出违规与协议恢复路径\n\n将本包交Chat/项目负责人审查：是否将第6题按失败观测保留，并明确允许后续独立题继续；或是否需要版本化修订弃答处理规则。若改变prompt、parser或重试上限，需明确前后数据的可比性。当前未采取任何这些改变，也未自动扩大授权。')
md('questions','## 待解决的问题\n\n此类弃答带引用是否会重复出现？应如何区分信息不足这一科学结果和输出合规失败？后续是否允许对失败簇封包后继续下一题，同时保持锁定题数与完成题数分开？这些决定需要前瞻性记录，不能通过删改已有响应实现。')
charts=[{'id':'support','title':'15个有效run的证据支持评价','type':'bar','dataset':'support','sourceId':'metrics','encodings':{'x':{'field':'label','type':'nominal'},'y':{'field':'count','type':'quantitative','label':'Run数量'}}},
        {'id':'cost','title':'逐题实际API费用（含失败题）','type':'bar','dataset':'cost','sourceId':'metrics','encodings':{'x':{'field':'ordinal','type':'ordinal','label':'题目序号'},'y':{'field':'cost_usd','type':'quantitative','label':'USD'}}}]
table={'id':'questions','title':'6道已启动题明细','dataset':'questions','sourceId':'metrics','defaultSort':{'field':'ordinal','direction':'asc'},'columns':[{'field':'ordinal','label':'序号'},{'field':'question_id','label':'Question ID'},{'field':'status','label':'执行状态'},{'field':'fc_display','label':'FC标签'},{'field':'api_cost_usd','label':'费用USD'},{'field':'provider_attempts','label':'Attempts'}]}
save('artifact.json',{'surface':'report','manifest':{'version':1,'surface':'report','title':title,'generatedAt':summary['timestamp_utc'],'blocks':blocks,'charts':charts,'tables':[table],'sources':[src]},'snapshot':{'version':1,'status':'ready','generatedAt':summary['timestamp_utc'],'datasets':{'support':[{'label':k,'count':v} for k,v in support.items()],'cost':[{'ordinal':r['ordinal'],'cost_usd':float(r['api_cost_usd'])} for r in rows],'questions':rows}},'sources':[src]})
shutil.copyfile(__file__,REPORT/'report_interruption.py')
(REPORT/'README_START_HERE.md').write_text('# Batch interrupted at question 6\n\nRead report.html, SUMMARY.json and FAILURE_DIAGNOSIS.json. Five questions completed; sixth is a preserved protocol-output failure; questions 7–20 were not selected. This is not batch execution PASS or an N=20 checkpoint. All attempted calls are settled and all reservations released. Human correctness/FC remains pending where recorded.\n',encoding='utf-8')
print(json.dumps(summary,ensure_ascii=True))
