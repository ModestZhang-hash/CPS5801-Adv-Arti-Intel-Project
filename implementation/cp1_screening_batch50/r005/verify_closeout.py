"""Audit closeout coverage, byte provenance, independent truth order and human gate."""
from __future__ import annotations
import datetime as dt
import json
from collections import Counter
from pathlib import Path
from build_closeout import ROOT, BASE, OUT, T0, read, sha, record_hash, write, human_source_gate

def verify():
    failures=[]
    checks=[]
    def check(name, condition):
        checks.append({'check':name,'passed':bool(condition)})
        if not condition:failures.append(name)
    auth=read(OUT/'AUTHORIZATION.json');state=read(OUT/'CLOSEOUT_STATE.json')
    frame=read(BASE/'review_data.json');human=read(BASE/'REVIEW_STATE.json')
    units=read(OUT/'UNIT_LEDGER.json');parents=read(OUT/'PARENT_LEDGER.json')
    truth=read(OUT/'TRUTH_RECORDS.json');wordings=read(OUT/'QUESTION_WORDINGS.json')
    sources=read(OUT/'SOURCE_EVIDENCE_CATALOG.json');bench=read(OUT/'BENCHMARK_COMPARISONS.json')
    specs=read(OUT/'FACT_SPECIFICATIONS.json');freeze=read(OUT/'TRUTH_FREEZE.json')
    input_bench=read(OUT/'BENCHMARK_RAW_COMPARISON_INPUT.json')
    required=read(OUT/'HUMAN_SOURCE_CONFIRMATION.json')['units']
    check('exact_first_50_parent_id_coverage',len(parents)==50 and {p['parent_id'] for p in parents}=={p['source_id'] for p in frame['batch']})
    check('59_unique_historical_review_units_retained',len(units)==59 and len({u['unit_id'] for u in units})==59 and {u['historical_review_unit_id'] for u in units}=={u['unit_id'] for u in human['units']})
    check('58_components_and_only_reserved_zero_parent',sum(not u['zero_component'] for u in units)==58 and [u['parent_id'] for u in units if u['zero_component']]==['rgb:en_fact:0'])
    check('all_assistant_dispositions_terminal',all(u['assistant_disposition'] in ('FACT_VERIFIED','EXCLUSION_DISPOSITION','DUPLICATE_ALIAS') for u in units) and state['assistant_unassigned_pending_units']==0)
    twenty=next(u for u in units if u['batch_rank']==20)
    check('record_20_complete_set_corrected_but_duplicate_excluded',twenty['unit_id']=='rgb:en_refine:25#c001' and not twenty['zero_component'] and twenty['canonical_component_id']=='rgb:en_int:99#c001' and twenty['assistant_disposition']=='DUPLICATE_ALIAS')
    check('human_filled_form_byte_identical',sha(BASE/'CP1_batch50_screening.md')==auth['human_form_sha256'])
    oldhumans={u['unit_id']:u for u in human['units']}
    check('all_original_human_labels_notes_identity_dates_preserved',all(all(u['human_review'][k]==oldhumans[u['historical_review_unit_id']][k] for k in ('human_decision','problem_or_change','reviewer','actual_review_date','received_utc')) for u in units))
    protected=read(BASE/'REVIEW_WORKFLOW.json')['protected_files']
    protected_failures=[]
    for p in protected:
        path=ROOT/p['path']
        if not path.exists() or sha(path)!=p['sha256']:protected_failures.append(p['path'])
    check('all_76_sealed_protected_file_hashes_unchanged',len(protected)==76 and not protected_failures)
    check('fixed_T0_and_protocol_binding',state['T0_utc']==auth['T0_utc']==T0 and sha(ROOT/frame['activation']['protocol_path'])==frame['activation']['protocol_sha256'])
    check('truth_specification_immutable_since_pre_benchmark_freeze',sha(OUT/'FACT_SPECIFICATIONS.json')==freeze['independent_truth_sha256'])
    check('actual_benchmark_access_after_truth_freeze',dt.datetime.fromisoformat(input_bench['access_utc'])>dt.datetime.fromisoformat(freeze['frozen_at_utc']) and freeze['benchmark_access_before_freeze'] is False)
    specids={s['unit_id'] for s in specs};ids={t['unit_id'] for t in truth}
    check('22_candidate_truth_wording_benchmark_records_aligned',len(truth)==len(wordings)==len(bench)==22 and specids==ids=={w['component_id'] for w in wordings}=={b['unit_id'] for b in bench})
    check('benchmark_read_parents_only_the_19_candidates',len(input_bench['records'])==19 and {r['parent_id'] for r in input_bench['records']}=={uid.split('#')[0] for uid in ids})
    truthmap={t['unit_id']:t for t in truth};wordmap={w['component_id']:w for w in wordings}
    check('truth_and_answer_free_wording_have_identical_hashes',all(t['question_wording_sha256']==wordmap[t['unit_id']]['question_wording_sha256'] and t['question_wording']==wordmap[t['unit_id']]['question'] for t in truth))
    check('truth_record_and_benchmark_record_hashes_valid',all(record_hash({k:v for k,v in r.items() if k!='record_sha256'})==r['record_sha256'] for r in truth+bench+units))
    check('each_candidate_has_complete_primary_provenance',all(all(k in sources and sources[k]['examined_locator'] and sources[k]['access_utc'] and sources[k]['effective_scope'] for k in t['source_keys']) for t in truth))
    source_failures=[]
    for key,s in sources.items():
        if s['snapshot_path']:
            if sha(ROOT/s['snapshot_path'])!=s['snapshot_sha256']:source_failures.append(key)
            if not s['permission_basis']:source_failures.append(key+' permission basis missing')
        else:
            if not s['snapshot_limitation'] or not s.get('access_proof_path'):source_failures.append(key+' undocumented limitation')
            elif sha(ROOT/s['access_proof_path'])!=s['access_proof_sha256']:source_failures.append(key+' proof hash')
        if 'access_cache_path' in s and sha(ROOT/s['access_cache_path'])!=s['access_cache_sha256']:source_failures.append(key+' technical cache hash')
        if 'failed_http_proof_path' in s and sha(ROOT/s['failed_http_proof_path'])!=s['failed_http_proof_sha256']:source_failures.append(key+' failed access hash')
    check('all_source_snapshot_or_actual_limitation_proof_hashes_valid',not source_failures)
    raw_failures=[]
    for p in parents:
        path=ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'/p['raw_file']
        raw=path.read_bytes()
        if sha(path)!=p['raw_file_sha256']:raw_failures.append(p['parent_id']+' file')
        # Hash bytes without parsing any excluded/reserved truth fields.
        import hashlib
        if hashlib.sha256(raw.splitlines(keepends=True)[p['raw_position_1based']-1]).hexdigest()!=p['raw_line_sha256_including_delimiter']:raw_failures.append(p['parent_id']+' line')
    check('all_50_raw_byte_provenance_hashes_match_no_excluded_truth_parsing',not raw_failures)
    check('four_wrong_and_one_unclear_benchmarks_retained',Counter(r['comparison'] for r in bench)=={'BENCHMARK_MATCH':17,'BENCHMARK_STALE_OR_WRONG':4,'BENCHMARK_UNCLEAR':1})
    check('no_PASS_without_explicit_real_human_primary_examination',all(u['formal_status']!='PASS' or human_source_gate(u) for u in units))
    check('one_existing_human_source_proof_and_21_pending_confirmations',state['formal_PASS_components']==1 and [u['batch_rank'] for u in units if u['formal_status']=='PASS']==[26] and len(required)==21)
    check('new_confirmation_receipt_does_not_fabricate_human_examination',all(r['reviewer'] is None and r['actual_review_date'] is None and r['primary_source_examined'] is None for r in required))
    check('human_gate_rejects_accepted_label_without_examination',not human_source_gate({'human_review':{'human_decision':'可采纳','reviewer':'Joe','actual_review_date':'2026-10-04'}}))
    check('human_gate_rejects_missing_reviewer_or_date',not human_source_gate({'human_primary_examination':{'reviewer':None,'actual_review_date':'2026-10-04','statement':'actual source examined','evidence_reference':'receipt','examined_required_proposition':True}}) and not human_source_gate({'human_primary_examination':{'reviewer':'Joe','actual_review_date':None,'statement':'actual source examined','evidence_reference':'receipt','examined_required_proposition':True}}))
    check('inherited_22_human_exclusions_and_15_new_separate_dispositions',state['inherited_human_EXCLUDED_units']==22 and state['assistant_new_exclusion_dispositions_pending_formal_activation']==15)
    check('no_global_freeze_selection_dispatch_or_other450_truth_claimed',state['full_frame_frozen'] is False and state['selection_authorized'] is False and state['real_dispatch_enabled'] is False and state['formal_eligibility_complete'] is False)
    proofpath=ROOT/auth['preflight'];preflight=read(proofpath)
    check('actual_AppContainer_preflight_passed_all_three_real_denied_read_checks',preflight.get('passed') is True and len(preflight.get('slots',[]))==3 and all(s.get('passed') is True and s.get('protected_file_read_denials',0)>=323 and s.get('network_denied') is True for s in preflight['slots']) and preflight.get('model_dispatch_count')==0)
    latest=read(ROOT/auth['post_closeout_full_preflight'])
    check('post_closeout_actual_denied_reads_cover_new_private_files',latest.get('passed') is True and latest['private_file_count']>preflight['private_file_count'] and all(s['protected_file_read_denials']==latest['private_file_count']+4 and s['passed'] is True and s['network_denied'] is True for s in latest['slots']) and latest['frozen_corpus']['passed'] is True and latest['model_dispatch_count']==0)
    gate=read(BASE/auth['final_gate_result'])
    gatejson=json.loads(gate['stdout'][gate['stdout'].find('{'):])
    check('sealed_baseline_gate_passed_and_real_dispatch_stays_locked',gate['exit_code']==0 and gatejson['screening_boundary_verified'] is True and gatejson['real_dispatch_enabled'] is False and gatejson['T0_utc']==T0)
    result={'checked_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'passed':not failures,'check_count':len(checks),'checks':checks,
        'failures':failures,'protected_files_checked':len(protected),'protected_file_failures':protected_failures,
        'source_provenance_failures':source_failures,'raw_provenance_failures':raw_failures,
        'scope':'Restricted batch administration only; not a future-experiment isolation claim',
        'full_AppContainer_preflight_before_lookup':auth['preflight'],'full_AppContainer_preflight_after_closeout':auth['post_closeout_full_preflight'],'gate_result_reference':auth.get('final_gate_result')}
    write('VERIFICATION.json',result)
    print(json.dumps({'passed':result['passed'],'checks':len(checks),'failures':failures},ensure_ascii=False))
    if failures:raise SystemExit(1)

if __name__=='__main__':verify()
