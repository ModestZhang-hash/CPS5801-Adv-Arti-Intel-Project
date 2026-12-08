from workflow import *
from structure import Union
from collections import Counter

st=read(OUT/'STRUCTURE_BEFORE_SOURCE_LOOKUP.json');units=st['components'];byid={f"{u['global_rank']}.{u['component_ordinal']}":u for u in units}
rows=[x for p in sorted(Path(__file__).parent.glob('decisions_*.json')) for x in read(p)]
assert len(rows)==150 and len({d['id'] for d in rows})==150
assert {d['id'] for d in rows}=={k for k,u in byid.items() if u['assistant_disposition']=='NEEDS_SOURCE_RESEARCH'}
for d in rows:byid[d['id']].update({k:v for k,v in d.items() if k!='id'})
amend=read(Path(__file__).with_name('decision_amendments_prebenchmark.json'))
for d in amend:byid[d['id']].update({k:v for k,v in d.items() if k!='id'})
edge={'left':byid['304.1']['unit_id'],'right':byid['332.1']['unit_id'],'type':'EQUIVALENT_FACT','basis':'Question-only correction: both ask actual date of 2023 / 80th Golden Globe ceremony. Initially same-event grouped but missed equivalence. Corrected during source work, before new raw benchmark reads; canonical 332.1 retained, 304.1 alias. No draw or extra candidate created.'}
edges=st['edges']+[edge];eq=Union();fam=Union()
for e in edges:
    fam.join(e['left'],e['right'])
    if e['type'] in ('EQUIVALENT_FACT','CANONICAL_EQUIVALENCE'):eq.join(e['left'],e['right'])
prior={fam.find(x) for x in st['prior_family_ids']};cat=read(OUT/'SOURCE_CATALOG.json')
for u in units:
    uid=u['unit_id'];u['canonical_component_id']=eq.find(uid);u['family_id']=fam.find(uid)
    u['prior_or_reserved_family_overlap']=fam.find(uid) in prior
    if u['prior_or_reserved_family_overlap']:u['assistant_disposition']='PRIOR_FAMILY_OVERLAP'
    elif uid!=eq.find(uid):u['assistant_disposition']='DUPLICATE_ALIAS'
    disp=u['assistant_disposition'];assert disp!='NEEDS_SOURCE_RESEARCH'
    u['screening_recommendation']={'FACT_VERIFIED':'建议可采纳，须本人实际查阅原始来源后裁定','SOURCE_UNRESOLVED':'建议待核实；收口时仍不能闭合权威真值则不采纳','AMBIGUOUS_SCOPE':'建议不采纳：原始目标／口径尚不唯一','DUPLICATE_ALIAS':'建议不采纳：同一事实的重复别名','PRIOR_FAMILY_OVERLAP':'建议不采纳：与既往执行／保留题族重叠'}[disp]
    u.setdefault('source_keys',[]);u.setdefault('independent_answer',None)
    u.setdefault('scope','原始问句范围；结构性排除，无新增受保护真值查询。')
    u.setdefault('explanation',u.get('structural_reason') or ('规范组件为 '+u['canonical_component_id']+'；不能增加抽样机会或绕过规范事实的既有失败。' if disp=='DUPLICATE_ALIAS' else '整个连通题族与既往已执行／保留记录重叠，依协议排除；未打开其受保护真值／证据。'))
    u['formal_status']='PENDING_SCREEN';u['human_decision']=None;u['human_note']=None;u['human_screener']=None;u['human_review_date']=None;u['human_primary_examination']=None
    u['new_raw_benchmark_read']=False;u['new_human_approval_inherited']=False;u['real_dispatch_enabled']=False
    u['proposed_execution_wording']=u['proposed_wording']
    if u['stratum']=='U':
        historical={286:'2021',443:'2022'}.get(u['global_rank'])
        u['temporal_anchor']=historical or T0
        if not historical:u['proposed_execution_wording']=u['proposed_wording'].rstrip('?.')+' (as of '+T0+')?'
    if disp=='FACT_VERIFIED':
        assert u['independent_answer'] and u['source_keys']
        for k in u['source_keys']:assert k in cat,(uid,k)
        a=u['independent_answer']
        at='date (day precision)' if re.fullmatch(r'\d{4}-\d\d-\d\d',a) else 'year' if re.fullmatch(r'\d{4}',a) else 'finite entity set' if ';' in a else 'numeric quantity with stated unit' if re.search(r'USD|million|vehicles',a) else 'entity/name or explicitly scoped categorical answer'
        u['assistant_truth_record']={'confirmed_wording_proposal':u['proposed_execution_wording'],'scope':u['scope'],'reference_time':u['temporal_anchor'],'answer_type':at,'required_proposition':u['proposed_wording']+' — '+u['scope'],'independent_answer':a,'aliases_and_precision':{'canonical':a,'normalization':'NFKC, case and whitespace normalization; diacritics variants only when same entity. No automatic fuzzy entity/date/amount substitution.','precision_and_scope':u['scope'],'numeric_tolerance':'No tolerance beyond explicitly described rounding; source units retained.','collection_policy':'For a finite set all members required; order immaterial.' if ';' in a else None},'source_keys':u['source_keys'],'examined_locator':u['examined_locator'],'assistant_only':True,'human_approval':False,'formal_PASS':False}
    u['exposure']={'development_exposed':True,'controller_is_trusted_unblinded':True,'new_raw_benchmark_read':False,'prior_screening_context_exposure':any(x['unit_id']==uid for x in read(OUT/'REUSE_CANDIDATES.json')),'cannot_use_as_blind_experimental_agent':True}

save(OUT/'STRUCTURAL_CORRECTIONS_PREBENCHMARK.json',{'created_utc':now(),'initial_structure_sha256':sha(OUT/'STRUCTURE_BEFORE_SOURCE_LOOKUP.json'),'corrections':[edge,*amend],'timing_note':'These are append-only research-stage corrections. 304 equivalence was missed initially and repaired during source work, not represented as a pre-lookup decision. All initial records retained. No human approval, frame freeze, ranking or dispatch has occurred.','scientific_protocol_changed':False})
save(OUT/'INDEPENDENT_SCREENING.json',{'created_utc':now(),'T0_utc':T0,'protocol_sha256':read(OUT/'AUTHORIZATION.json')['protocol_sha256'],'parents':250,'components':units,'assistant_disposition_counts':dict(Counter(u['assistant_disposition'] for u in units)),'raw_benchmark_fields_read':False,'formal_PASS_count':0})
save(OUT/'FAMILY_AND_EXPOSURE_REGISTER.json',{'created_utc':now(),'edges':edges,'components':[{k:u[k] for k in ['unit_id','source_id','global_rank','component_ordinal','canonical_component_id','family_id','prior_or_reserved_family_overlap','stratum']} for u in units],'prior_family_ids':st['prior_family_ids'],'existing_register_sha256':sha(BASE/'next50_20261014_r001/FAMILY_AND_EXPOSURE_REGISTER.json'),'full_500_frame_frozen':False,'ranking_performed':False,'selected_representatives':[],'scope':'Research-stage complete250 registration and inherited full500 grouping provenance; historical ledgers are untouched.'})
parents=read(OUT/'PARENT_PROJECTION.json')
for p in parents:p['component_ids']=[u['unit_id'] for u in units if u['source_id']==p['source_id']]
save(OUT/'PARENT_LEDGER.json',parents)
inputs=[OUT/'INDEPENDENT_SCREENING.json',OUT/'FAMILY_AND_EXPOSURE_REGISTER.json',OUT/'STRUCTURAL_CORRECTIONS_PREBENCHMARK.json',OUT/'PARENT_LEDGER.json',OUT/'SOURCE_CATALOG.json']+list(Path(__file__).parent.glob('decisions_*.json'))+[Path(__file__).with_name('decision_amendments_prebenchmark.json')]
save(OUT/'INDEPENDENT_DECISION_SEAL.json',{'created_utc':now(),'files':[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)} for p in inputs],'new_raw_benchmark_read':False,'no_formal_frame_freeze_or_approval':True})
print(json.dumps({'parents':len(parents),'components':len(units),'counts':dict(Counter(u['assistant_disposition'] for u in units)),'source_attempts':len(cat)}))
