from workflow import *
from collections import Counter
import importlib.util

def verify():
    failures=[];checks={};protected=read(OUT/'PRESERVATION_BASELINE.json')
    changed=[x['path'] for x in protected if not (ROOT/x['path']).exists() or sha(ROOT/x['path'])!=x['sha256']]
    checks['historical_protected_file_count']=len(protected);checks['historical_protected_changed']=changed
    if changed:failures.append('historical files changed')
    order=read(BASE/'processing_order.json')['all_500_in_order'];parents=read(OUT/'PARENT_LEDGER.json');data=read(OUT/'COMPONENT_LEDGER.json');units=data['components']
    checks['exact_251_500_order']=[p['source_id'] for p in parents]==order[250:500]
    checks['exact_251_500_ranks']=[p['processing_rank'] for p in parents]==list(range(251,501))
    checks['parent_count']=len(parents);checks['component_count']=len(units)
    checks['unique_ids']=len({p['source_id'] for p in parents})==250 and len({u['unit_id'] for u in units})==300
    checks['parent_component_links_reconcile']=[x for p in parents for x in p['component_ids']]==[u['unit_id'] for u in units]
    checks['no_missing_assistant_processing']=all(u['assistant_disposition'] in {'FACT_VERIFIED','SOURCE_UNRESOLVED','AMBIGUOUS_SCOPE','DUPLICATE_ALIAS','PRIOR_FAMILY_OVERLAP'} for u in units)
    checks['all_formal_pending_no_PASS']=all(u['formal_status']=='PENDING_SCREEN' and not any(u[k] for k in ['human_decision','human_note','human_screener','human_review_date','human_primary_examination']) for u in units)
    checks['no_dispatch']=all(u['real_dispatch_enabled'] is False for u in units) and read(ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')['real_dispatch_enabled'] is False
    ind=read(OUT/'INDEPENDENT_SCREENING.json');im={u['unit_id']:u for u in ind['components']}
    checks['independent_answers_unchanged_after_benchmark']=all(u['independent_answer']==im[u['unit_id']]['independent_answer'] and u['assistant_disposition']==im[u['unit_id']]['assistant_disposition'] for u in units)
    ss=read(OUT/'INDEPENDENT_DECISION_SEAL.json')
    checks['independent_seal_intact']=all(sha(ROOT/x['path'])==x['sha256'] for x in ss['files'])
    checks['seal_before_benchmark_access']=ss['created_utc']<read(OUT/'BENCHMARKS_AFTER_INDEPENDENT_SEAL.json')['created_utc']
    checks['verified_truth_has_source_and_exact_locator']=all(u.get('source_keys') and u.get('examined_locator') and u.get('scope') and u.get('assistant_truth_record') for u in units if u['assistant_disposition']=='FACT_VERIFIED')
    checks['no_verified_alias_or_prior_family']=all(u['unit_id']==u['canonical_component_id'] and not u['prior_or_reserved_family_overlap'] for u in units if u['assistant_disposition']=='FACT_VERIFIED')
    cat=read(OUT/'SOURCE_CATALOG.json');artifact_fail=[];artifact_count=0
    pairs=[('text_path','text_sha256'),('snapshot_path','snapshot_sha256'),('extracted_text_path','extracted_text_sha256'),('extracted_pdf_text_path','extracted_pdf_text_sha256'),('access_metadata','access_metadata_sha256'),('structured_data_path','structured_data_sha256'),('pdf_text_path','pdf_text_sha256'),('web_trace','web_trace_sha256'),('pdf_extraction','pdf_extraction_sha256')]
    for key,m in cat.items():
        for a,h in pairs:
            if m.get(a) and m.get(h):
                p=Path(m[a]);p=p if p.is_absolute() else ROOT/p;artifact_count+=1
                if not p.exists() or sha(p)!=m[h]:artifact_fail.append({'key':key,'field':a,'path':str(p)})
    checks['source_artifacts_checked']=artifact_count;checks['source_artifact_hash_failures']=artifact_fail
    if artifact_fail:failures.append('source artifact mismatch')
    form=OUT/'CP1_batch250_screening.md';text=form.read_text(encoding='utf8')
    spec=importlib.util.spec_from_file_location('form_parser',ROOT/'implementation/cp1_screening_batch50/r003/review_workflow.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    session,values,contexts=mod.parse_form(text,[u['unit_id'] for u in units])
    checks['human_pairs_exactly_two_fields_300']=len(values)==300 and all(not r['decision'] and not r['note'] for r in values.values())
    checks['header_reviewer_date_blank_once']=not any(session.values()) and text.count('<!-- cp1-review-session -->')==1
    checks['all_parent_markers_present_once']=text.count('<!-- cp1-parent: ')==250
    checks['all_original_questions_preserved']=all('> '+p['original_query'].replace('\n','\n> ') in text for p in parents)
    checks['initial_context_binding_matches']=contexts==read(OUT/'FORM_INITIAL_CONTEXTS.json')['unit_context_hashes']
    checks['human_form_initial_hash_matches']=sha(form)==read(OUT/'FORM_INITIAL_CONTEXTS.json')['form_sha256_at_delivery']
    checks['protocol_sha256']=sha(ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md')
    checks['protocol_unchanged']=checks['protocol_sha256']==read(OUT/'AUTHORIZATION.json')['protocol_sha256']
    checks['T0_unchanged']=data['T0_utc']==T0
    for name,v in checks.items():
        if isinstance(v,bool) and not v:failures.append(name)
    return {'created_utc':now(),'passed':not failures,'failures':failures,'checks':checks,'assistant_counts':dict(Counter(u['assistant_disposition'] for u in units)),'formal_PASS_count':0,'limitations':['Structural and file validation is not human source approval.','This report does not certify a future blind experiment or authorize real dispatch.']}

if __name__=='__main__':
    import sys
    v=verify();save(OUT/('DELIVERY_VALIDATION'+(('_'+sys.argv[1]) if len(sys.argv)>1 else '')+'.json'),v)
    print(json.dumps({'passed':v['passed'],'failures':v['failures'],'historical_files_checked':v['checks']['historical_protected_file_count'],'source_artifacts_checked':v['checks']['source_artifacts_checked'],'counts':v['assistant_counts']}))
    if not v['passed']:raise SystemExit(1)
