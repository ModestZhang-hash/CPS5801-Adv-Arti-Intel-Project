"""Assemble assistant notes without claiming human truth approval."""
import json, hashlib, html
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone

# Current Markdown workflow supersedes this historical writer.
if (Path(__file__).resolve().parents[3] / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/REVIEW_WORKFLOW.json').exists():
    raise SystemExit('Historical writer disabled; preserve human Markdown and use r003/review_workflow.py.')

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).parent
OUT=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
def sha(b):return hashlib.sha256(b).hexdigest()
def read(name):return json.loads((OUT/name).read_text(encoding='utf-8'))
def save(name,obj):
    with (OUT/name).open('x',encoding='utf-8',newline='\n') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def jl(name,rows):
    with (OUT/name).open('x',encoding='utf-8',newline='\n') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
def main():
    if (OUT/'review_data.json').exists():raise RuntimeError('Review already materialized. Preserve it; corrections require a new release.')
    now=datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
    specs=json.loads((HERE/'review_specs.json').read_text(encoding='utf-8'))
    sources=json.loads((HERE/'source_catalog.json').read_text(encoding='utf-8'))
    assert len({s['source_key'] for s in sources})==len(sources)
    frames=[json.loads(s) for s in (OUT/'parent_frame_500.jsonl').read_text(encoding='utf-8').splitlines()]
    ordered=read('processing_order.json')['all_500_in_order'];byid={r['source_id']:r for r in frames}
    activation=read('activation.json');batch=[];components=[];edges=[];anchors={}
    specs['32']['sources']=['WIMBLEDON2022M','WIMBLEDON2022W']
    for i,sid in enumerate(ordered[:50],1):
        p=dict(byid[sid]);spec=specs[str(i)]
        p['assistant_structural_review']='COMPLETE_FIRST_PASS'
        p['assistant_id']='Codex, chat 01a1009e-37b2-77a0-ae7b-b06efb8e3eff'
        p['assistant_record_timestamp_utc']=now
        p['human_screener_id']=None;p['human_review_minutes']=None;p['human_review_complete']=False
        p['component_ids']=[];p['proposed_reason']=spec.get('reason')
        p['alias_targets']=spec.get('alias',[]);p['source_keys']=spec.get('sources',[])
        p['issue_zh']=spec['issue'];p['prior_family_targets']=spec.get('family_prior',[])
        p['screening_status']='EXCLUDED_PRE_RUN' if p['prior_id_overlap'] or p['reserved_id_overlap'] else 'PENDING_SCREEN'
        p['final_exclusion_reason']=('PRIOR_EXPOSURE' if p['prior_id_overlap'] else 'RESERVED_FAMILY') if p['screening_status']=='EXCLUDED_PRE_RUN' else None
        p['final_exclusion_basis']='Deterministic pre-existing source-ID rule' if p['screening_status']=='EXCLUDED_PRE_RUN' else None
        p['no_component_reason']=spec.get('reason') if not spec['components'] else None
        for j,(wording,stratum,scope) in enumerate(spec['components'],1):
            cid=f'{sid}#c{j:03d}';p['component_ids'].append(cid)
            c={'component_id':cid,'parent_source_id':sid,'batch_rank':i,'component_ordinal':j,'original_query':p['original_query'],'proposed_wording':wording.replace('T0',activation['T0_utc']),'wording_change_reason':'Grammar, named component extraction, or explicit T0 anchor only. Proposed wording requires human scope confirmation.','wording_is_frozen_execution_input':False,'proposed_stratum':stratum,'reference_scope':scope,'family_id_provisional':cid,'family_complete':False,'canonical_status':'PENDING_FULL_FRAME_SEMANTIC_CHECK','source_keys':p['source_keys'],'screening_status':p['screening_status'],'final_exclusion_reason':p['final_exclusion_reason'],'proposed_reason':p['proposed_reason'],'human_screener_id':None,'human_review_minutes':None,'benchmark_comparison':None,'benchmark_raw_preserved_in':'Original immutable source file, not copied before independent human truth verification.','issue_zh':p['issue_zh']}
            components.append(c)
        for a,b in zip(p['component_ids'],p['component_ids'][1:]):edges.append({'left':a,'right':b,'type':'SAME_SOURCE_PARENT','rationale':'All components from one raw parent share a selection family.','status':'STRUCTURAL_CONFIRMED'})
        for target in spec.get('alias',[]):
            if '#c' in target:
                anchors[target]={'component_id':target,'parent_source_id':target.split('#')[0],'status':'OUTSIDE_BATCH_UNSCREENED_ANCHOR','original_query':byid[target.split('#')[0]]['original_query']}
                if p['component_ids']:edges.append({'left':p['component_ids'][0],'right':target,'type':'EQUIVALENT_FACT_PROPOSAL','rationale':p['issue_zh'],'status':'PENDING_HUMAN_SCOPE_CONFIRMATION'})
        for target in spec.get('family_prior',[]):
            # int14 expresses the 2022 and 2023 ceremony in this order.
            ordinal=1 if i==18 else (2 if target=='rgb:en_int:14' else 1)
            cid=f'{target}#c{ordinal:03d}'
            anchors[cid]={'component_id':cid,'parent_source_id':target,'status':'PRIOR_EXECUTED_PUBLIC_ANCHOR','original_query':byid[target]['original_query']}
            if p['component_ids']:edges.append({'left':p['component_ids'][0],'right':cid,'type':'PRIOR_FACT_OR_EPISODE_PROPOSAL','rationale':p['issue_zh'],'status':'PENDING_HUMAN_CONFIRMATION'})
        batch.append(p)
    # Family links explicitly preserve different event editions.
    edges.append({'left':batch[0]['component_ids'][0],'right':batch[10]['component_ids'][0],'type':'SAME_DECISIVE_EVENT_PROPOSAL','rationale':'Both relate to the 92nd Academy Awards ceremony, provided row 11 means the 2020 ceremony.','status':'PENDING_HUMAN_SCOPE_CONFIRMATION'})
    union={c['component_id']:c['component_id'] for c in components}
    union.update({cid:cid for cid in anchors})
    def find(a):
        if union[a]!=a:union[a]=find(union[a])
        return union[a]
    for edge in edges:
        a,b=find(edge['left']),find(edge['right'])
        lo,hi=sorted([a,b],key=lambda x:x.encode('utf-8'));union[hi]=lo
    for c in components:c['family_id_provisional']=find(c['component_id'])
    for p in batch:
        p['component_count']=len(p['component_ids'])
        p['family_ids_provisional']=sorted({find(x) for x in p['component_ids']})
    assert len(batch)==50 and len(set(c['component_id'] for c in components))==len(components)
    assert sum(p['component_count'] for p in batch)==len(components)
    assert not any(c['screening_status']=='PASS' for c in components)
    reviewed={p['source_id']:p for p in batch}
    full=[]
    for r in frames:
        p=reviewed.get(r['source_id'],r)
        p['query_projection_exposure']='ASSISTANT_STRUCTURAL_QUERY_REVIEW'
        p['substantive_batch_assistance']=r['source_id'] in reviewed and not r['reserved_id_overlap']
        p['protected_truth_evidence_opened']=False
        full.append(p)
    expected=read('exclusion_register.json')['input_hashes']
    checks=[{'check':'parent_count','expected':500,'actual':len(full),'passed':len(full)==500},{'check':'batch_count','expected':50,'actual':len(batch),'passed':len(batch)==50},{'check':'component_parent_reconciliation','passed':sum(p['component_count'] for p in batch)==len(components)},{'check':'zero_automatic_PASS','passed':not any(c['screening_status']=='PASS' for c in components)},{'check':'reserved_parent_zero_components','passed':next(p for p in batch if p['reserved_id_overlap'])['component_count']==0}]
    for e in expected:
        actual=sha((ROOT/e['path']).read_bytes());checks.append({'check':'preserve_input','path':e['path'],'expected_sha256':e['sha256'],'actual_sha256':actual,'passed':actual==e['sha256']})
    for s in read('source_verification.json')['files']:
        actual=sha(Path(s['path']).read_bytes());checks.append({'check':'preserve_raw','path':s['path'],'expected_sha256':s['sha256'],'actual_sha256':actual,'passed':actual==s['sha256']})
    assert all(c['passed'] for c in checks)
    history=ROOT/'docs/cp1_question_pool_60.spec.psv'
    import csv
    with history.open(encoding='utf-8-sig',newline='') as f:old=[{'source_id':r['rgb_id'],'design_query':r['question']} for r in csv.DictReader(f,delimiter='|')]
    save('historical_design_exposure.json',{'path':str(history.relative_to(ROOT)),'sha256':sha(history.read_bytes()),'status':'Historical design only. Not an admission preference or automatic exclusion.','records':old})
    prior_digest=json.loads((ROOT/'tmp/cp1_protocol_v25/verification_result.json').read_text(encoding='utf-8'))['protocol_sha256']
    deviations=[{'id':'VERSION_BINDING','status':'OWNER_CONFIRMATION_PENDING','detail':'Current protocol hash differs from the September 28 verification result. Instructor reply identifies v2.5 but does not bind a hash. Owner has been asked to confirm the actual approved attachment.','current_sha256':activation['protocol_sha256'],'historical_verification_sha256':prior_digest,'restriction':'No human admission, selection or execution certified in this release.'},{'id':'COMPONENT_RECORD_TIMING','status':'DISCLOSED_REVIEW_REQUIRED','detail':'The batch processing order was saved before batch queries were inspected. Complete component specifications were saved after some assisted source discovery. They were not a persisted pre-lookup decomposition freeze. Every expressly requested component is retained in original reading order, but the human must confirm the decomposition without selecting easy components.','affected':'Assisted source-discovered split parents, including batch ranks 17, 22 and 37.','restriction':'No PASS generated. Future batches must persist full component enumeration before truth lookup.'}]
    stats={'registered_raw_parents':500,'assistant_first_pass_parents':50,'remaining_raw_parents_for_batch_processing':450,'batch_source_counts':dict(Counter(p['source_file'] for p in batch)),'batch_components':len(components),'batch_zero_component_parents':sum(not p['component_ids'] for p in batch),'direct_prior_parent_exclusions':sum(p['prior_id_overlap'] for p in batch),'direct_reserved_parent_exclusions':sum(p['reserved_id_overlap'] for p in batch),'rule_completed_parent_exclusions':sum(p['screening_status']=='EXCLUDED_PRE_RUN' for p in batch),'human_review_completed_parents':0,'remaining_human_or_semantic_review_parents':sum(p['screening_status']=='PENDING_SCREEN' for p in batch),'PASS_components':0,'temporary_PASS_components':0,'proposed_component_strata':dict(Counter(c['proposed_stratum'] or 'UNRESOLVED' for c in components)),'source_records':len(sources),'directly_opened_primary_source_records':sum(s['assistant_access'].startswith('PRIMARY_') for s in sources),'actual_human_minutes':None,'human_rate_per_parent':None,'remaining_human_hours_estimate':None,'resource_conclusion':'Human review has not been logged. No empirical completion-time or full-frame U/H capacity estimate is available.','assistant_stage':'50-parent assistance complete; human screening incomplete.','protocol_binding':'PENDING_OWNER_CONFIRMATION'}
    data={'activation':activation,'stats':stats,'batch':batch,'components':components,'sources':sources,'frame':full,'edges':edges,'anchors':list(anchors.values()),'deviations':deviations,'source_access_date':'2026-10-03','source_access_precision':'Session-level date from web tools; exact per-source timestamps not available. Human access timestamps must be recorded separately.','source_snapshot_status':'No original-page snapshot captured. Assistant discovery summaries are not primary-source snapshots or human approvals. Primary snapshot/permission and source-content hashes remain pending.','human_log':[]}
    jl('parent_ledger_500.jsonl',full);jl('batch50_parent_review.jsonl',batch);jl('component_ledger_batch50.jsonl',components)
    save('family_edges_provisional.json',{'edges':edges,'anchors':list(anchors.values()),'freeze_status':'NOT_FROZEN_FULL_FRAME_GROUPING_INCOMPLETE'})
    save('development_exposure_register.json',{'all_500_query_metadata_compared':True,'batch_substantive_assisted_parents':[p['source_id'] for p in batch if not p['reserved_id_overlap']],'reserved_truth_evidence_access':False,'protected_content_copied':False,'future_confirmatory_use':'Do not certify any query inspected here as wholly unseen. Account for query, variant and family exposures in later independent-frame planning.','human_truth_exposure_recorded':False})
    save('deviations.json',deviations);save('resource_checkpoint.json',stats);save('verification.json',{'passed':True,'checks':checks,'limit':'Data and preservation checks only. Human truth screening and full semantic-family verification are incomplete.'});save('review_data.json',data)
    save('human_truth_record_template.json',{'component_id':None,'screener_id':None,'review_start_utc':None,'review_end_utc':None,'active_review_minutes':None,'final_wording':None,'reference_time':None,'geographic_scope':None,'answer_type':None,'required_proposition':None,'accepted_aliases_precision':None,'primary_sources':[],'conflict_resolution':None,'independent_answer':None,'benchmark_raw':None,'benchmark_component_mapping':None,'benchmark_comparison':None,'atomicity_check':None,'duplicate_check':None,'family_check':None,'exposure_check':None,'stratum_check':None,'status':'PENDING_SCREEN','primary_exclusion_reason':None,'all_exclusion_reasons':[],'snapshot_permission_status':None,'snapshot_path':None,'snapshot_sha256':None,'snapshot_limitation':None,'correction_of_record':None})
    report='''<!doctype html><html lang="zh"><meta charset="utf-8"><title>CP1 首批50条处理报告</title><style>body{font:16px/1.6 Arial,Microsoft YaHei,sans-serif;max-width:1150px;margin:40px auto;padding:0 24px;color:#253044}h1,h2{color:#183f68}table{border-collapse:collapse;width:100%}td,th{padding:9px;border-bottom:1px solid #d9e0e9;text-align:left;vertical-align:top}th{background:#edf2f8}.pending{background:#fff2d2;padding:15px}a{color:#185b91}code{font-size:13px}</style>'''
    report+='<h1>CP1 首批50条原始记录处理报告</h1><p>日期：2026-10-03。已完成助手可承担的首轮整理。全部500条保留，人工筛查仍待完成。</p><div class="pending">协议版本哈希待负责人确认。原始记录登记、助手结构审查、规则排除和人工筛查完成分别统计。无自动PASS。</div>'
    report+='<h2>阶段计数</h2><table><tr><th>项目</th><th>结果</th></tr>'
    for label,key in [('全部原始记录','registered_raw_parents'),('助手首轮处理','assistant_first_pass_parents'),('首批组件','batch_components'),('直接历史题排除','direct_prior_parent_exclusions'),('直接保留记录排除','direct_reserved_parent_exclusions'),('待人工或语义复核原始记录','remaining_human_or_semantic_review_parents'),('已记录人工完成原始记录','human_review_completed_parents'),('PASS组件','PASS_components')]:report+=f'<tr><td>{label}</td><td>{stats[key]}</td></tr>'
    report+='</table><h2>真实工时与后续评估</h2><p>人工实际用时未提供，保留为空。助手工作历时不作为人工工时。现在无法由实测速度推算剩余500条所需时间，也不能由首批拟定U/H宣称完整框架容量。人工审阅后按实际已完成原始记录数计算每条平均有效分钟，再结合组件数、困难类型和返工时间更新预测。第51条以后保持既定处理序列，每约50条复核一次。</p>'
    report+='<h2>待负责人确认</h2><p>先核对当前v2.5与获批附件的版本绑定；随后按固定顺序审阅。每个候选须确认原题范围、完整组件、重复及family关系、历史暴露、U/H分类、权威原始记录、独立真值、冲突、benchmark比较和快照记录。只有全部要求完成才能写PASS。结构性排除可不做无意义真值查询。</p>'
    report+='<h2>流程偏差</h2><p>部分辅助网页检索早于组件清单正式保存。已记录完整拆分及该时间偏差，不能声称事前冻结。下一批必须先将组件枚举落盘。当前来源笔记不是真值签字或原始页面快照。</p>'
    report+='<h2>首批固定顺序与逐条事项</h2><table><tr><th>顺序 / 来源ID</th><th>原始问题</th><th>组件 / 记录状态</th><th>处理事项</th></tr>'
    for p in batch:report+=f"<tr><td>{p['processing_rank']}<br><code>{p['source_id']}</code></td><td>{html.escape(p['original_query'])}</td><td>{p['component_count']}<br>{p['screening_status']}</td><td>{html.escape(p['issue_zh'])}</td></tr>"
    report+='</table><h2>原始来源核验材料</h2><table><tr><th>发布者与页面</th><th>助手访问结果</th><th>适用范围 / 未解决事项</th></tr>'
    for s in sources:report+=f"<tr><td>{html.escape(s['publisher'])}<br><a href='{html.escape(s['url'],quote=True)}'>{html.escape(s['title'])}</a></td><td>{s['assistant_access']}</td><td>{html.escape(s['applicability'])}</td></tr>"
    report+='</table><h2>交付文件</h2><p><a href="CP1_batch50_screening.xlsx">打开可填写Excel台账</a>。机器可读台账、固定顺序、family边、暴露记录、偏差与核对结果保存在同一目录。第二标注者Dr. Omar的独立八题工作在实验输出后开始，本阶段不预填IAA或盲审结果。</p></html>'
    with (OUT/'CP1_batch50_report.html').open('x',encoding='utf-8') as f:f.write(report)
    print(json.dumps(stats,ensure_ascii=True,indent=2))
if __name__=='__main__':main()
