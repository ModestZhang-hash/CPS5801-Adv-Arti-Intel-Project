"""Validate actual delivered records, provenance and unchanged scientific inputs."""
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from initialize_closeout import ROOT, BASE, BATCH, OUT, read, save, sha
from build_closeout import rh

def main():
    baseline = read(OUT / 'PRESERVATION_BASELINE.json')
    mismatches = [row['path'] for row in baseline if not (ROOT / row['path']).is_file() or sha(ROOT / row['path']) != row['sha256']]
    assert not mismatches, ('Existing input drift', mismatches)
    receipt = read(BATCH / 'followup_20261014_r001/HUMAN_REVIEW_RECEIPT.json')
    units = read(OUT / 'UNIT_LEDGER.json'); truths = read(OUT / 'TRUTH_RECORDS.json')
    parents = read(OUT / 'PARENT_LEDGER.json'); state = read(OUT / 'RECONCILED_STATE.json')
    approvals = read(OUT / 'HUMAN_APPROVAL_RECEIPTS.json'); cumulative = read(OUT / 'CUMULATIVE_FIRST200_OVERLAY.json')
    old_units = read(BASE / 'human_acceptance_20261008_r002/UNIT_LEDGER.json')
    source_catalog = read(OUT / 'SOURCE_CATALOG.json')
    ids = [u['unit_id'] for u in units]
    assert len(ids) == len(set(ids)) == 180 and len(parents) == 150
    assert [p['processing_rank'] for p in parents] == list(range(51, 201))
    assert [uid for p in parents for uid in p['component_ids']] == ids
    assert ids == [u['unit_id'] for u in receipt['units_received']]
    original_humans = {u['unit_id']: u for u in receipt['units_received']}
    assert all(u['human_review'] == original_humans[u['unit_id']] for u in units)
    assert all(u['final_review_conclusion'] in {'可采纳','不采纳','待核实'} for u in units)
    assert Counter(u['final_review_conclusion'] for u in units) == {'可采纳':95,'不采纳':83,'待核实':2}
    assert Counter(u['formal_status'] for u in units) == {'PASS':91,'EXCLUDED_PRE_RUN':77,'PENDING_SCREEN':12}
    assert Counter(u['stratum'] for u in units if u['formal_status']=='PASS') == {'H':87,'U':4}
    for unit in units: assert rh({k:v for k,v in unit.items() if k!='record_sha256'}) == unit['record_sha256']
    umap = {u['unit_id']:u for u in units}; tmap = {t['unit_id']:t for t in truths}
    amap = {a['unit_id']:a for a in approvals}
    assert len(tmap) == len(truths) == 95 and len(amap) == len(approvals) == 91
    verified_artifacts = {}; limitation_only_sources = []
    for truth in truths:
        uid = truth['unit_id']; unit = umap[uid]
        assert rh({k:v for k,v in truth.items() if k!='record_sha256'}) == truth['record_sha256'] == unit['truth_record_sha256']
        assert truth['confirmed_wording_sha256'] == hashlib.sha256(truth['confirmed_wording'].encode()).hexdigest()
        assert truth['sources'] and truth['canonical_answer'] and truth['required_proposition']
        assert truth['benchmark_comparison']['comparison'] in {'BENCHMARK_MATCH','BENCHMARK_STALE_OR_WRONG','BENCHMARK_UNCLEAR'}
        assert truth['source_conflicts']['unresolved'] is False
        if truth['formal_status'] == 'PASS':
            assert unit['final_review_conclusion'] == '可采纳' and unit['human_review']['human_decision'] == '可采纳'
            assert truth['human_primary_examination'] == unit['human_primary_examination']
            proof = truth['human_primary_examination']; assert proof and uid in amap
            assert proof['reviewer'] == 'Xiaoqian Zhang (Joe)' and proof['actual_review_date'] == '2026-10-14'
            assert '本人查阅原始来源' in proof['statement'] and proof['examined_required_proposition'] is True
            assert sha(ROOT / proof['evidence_reference']) == proof['evidence_sha256'] == receipt['source_form_sha256']
            assert unit['canonical_component_id'] == uid and not unit['prior_or_reserved_family_overlap']
        else:
            assert truth['human_primary_examination'] is None and truth['formal_status'] == 'PENDING_SCREEN'
        for source in truth['sources']:
            assert source['source_key'] in source_catalog and source['publisher'] and source['title'] and source['url']
            assert source['access_utc'] and source['examined_locator'] and source['effective_scope']
            artifacts = [(source.get('extracted_text_path'),source.get('extracted_text_sha256')),
                         (source.get('snapshot_path'),source.get('snapshot_sha256')),
                         (source.get('web_trace'),source.get('web_trace_sha256')),
                         (source.get('access_metadata'),source.get('access_metadata_sha256'))]
            existing = 0
            for path, expected in artifacts:
                if path:
                    p = (ROOT / path).resolve(); assert p.is_relative_to(ROOT)
                    assert p.is_file() and expected and sha(p) == expected
                    if path == source.get('extracted_text_path'): assert p.stat().st_size > 0
                    verified_artifacts[path] = expected; existing += 1
            if not existing:
                assert source.get('matches') and source.get('response_sha256') and source.get('snapshot_limitation')
                limitation_only_sources.append(source['source_key'])
            if source.get('error'):
                assert source.get('body_examined_through_web_despite_http_failure') and source.get('web_trace')
    for parent in parents:
        assert parent['components'] == [umap[uid] for uid in parent['component_ids']]
        assert [u['component_ordinal'] for u in parent['components']] == list(range(1,len(parent['components'])+1))
        assert sum(parent['formal_status_counts'].values()) == len(parent['component_ids'])
    for row in cumulative:
        if row['batch'] == 'NEXT150': assert row['source_record_sha256'] == umap[row['unit_id']]['record_sha256']
        else:
            old = next(u for u in old_units if u['unit_id']==row['unit_id'])
            assert old['record_sha256'] == row['source_record_sha256'] and old['formal_status'] == row['formal_status']
    assert len(cumulative)==239 and sum(not r['zero_component'] for r in cumulative)==238
    assert Counter(r['formal_status'] for r in cumulative if not r['zero_component']) == {'PASS':113,'EXCLUDED_PRE_RUN':112,'PENDING_SCREEN':13}
    assert all(not u['actual_owner_source_lookup_task'] for u in units)
    assert sum(bool(u['required_owner_action']) for u in units)==5
    # Previously sealed source-derived decision records remain byte-identical after raw comparison.
    supplement_read = read(OUT / 'SUPPLEMENT_BENCHMARK_READ.json')
    assert sha(OUT / 'SOURCE_DERIVED_SUPPLEMENT_SEAL.json') == supplement_read['source_seal_sha256']
    raw_root = ROOT / 'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
    raw_hashes = {p['source_file']:p['raw_file_sha256'] for p in parents}
    for name, expected in raw_hashes.items(): assert sha(raw_root/name) == expected
    for row in supplement_read['units']:
        unit=umap[row['unit_id']]; parent=next(p for p in parents if p['source_id']==unit['source_id'])
        data=(raw_root/parent['source_file']).read_bytes().splitlines(keepends=True)[parent['raw_position']-1]
        assert hashlib.sha256(data).hexdigest()==row['raw_line_sha256']
    questions=read(OUT/'ANSWER_FREE_WORDING.json')['questions']
    assert len(questions)==91 and {q['unit_id'] for q in questions}==set(amap)
    assert all(set(q)=={'unit_id','question_text','question_text_sha256'} for q in questions)
    assert all(q['question_text']==umap[q['unit_id']]['closeout_wording'] for q in questions)
    report=(OUT/'CLOSEOUT_REPORT.md').read_text(encoding='utf-8')
    assert len(re.findall(r'^### 第\d{3}条组件\d+',report,re.M))==95
    assert len(re.findall(r'^\| \d{3} \| rgb:',report,re.M))==180
    confirm=(OUT/'TARGETED_CONFIRMATION.md').read_text(encoding='utf-8')
    assert len(re.findall(r'^<!-- cp1-closeout-confirm-unit:',confirm,re.M))==5
    assert all(not state[key] for key in ('full_frame_frozen','selection_authorized','ranking_performed','real_dispatch_enabled','real_retrieval_performed'))
    boundary=read(ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    assert boundary['T0_utc']==state['T0_utc']=='2026-10-03T07:18:08.027012Z'
    assert boundary['protocol_sha256']==state['protocol_sha256']=='1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1'
    result={'version':'cp1-next150-closeout-validation-r009','passed':True,
        'verified_utc':datetime.now(timezone.utc).isoformat(),'existing_files_byte_unchanged':len(baseline),
        'parents':150,'components':180,'source_supported_records':95,'actual_human_attestations_reused':91,
        'new_human_source_attestations_fabricated':0,'formal_status_counts':state['formal_status_counts'],
        'review_conclusion_counts':state['closeout_review_conclusion_counts'],
        'verified_source_artifact_hashes':verified_artifacts,'source_artifact_hash_count':len(verified_artifacts),
        'documented_no_snapshot_sources':sorted(set(limitation_only_sources)),
        'original_raw_files_unchanged':raw_hashes,'source_decision_seal_verified':True,
        'first50_records_preserved_and_cumulative_units_reconciled':True,
        'human_input_and_notes_preserved':True,'all_review_labels_only_three_allowed_values':True,
        'new_positive_recommendations_not_promoted_to_human_PASS':True,
        'specific_confirmation_items':5,'additional_owner_source_lookup_tasks':0,
        'scientific_gaps_and_pending_statuses_not_hidden':True,'real_dispatch_enabled':False,
        'T0_utc':state['T0_utc'],'protocol_sha256':state['protocol_sha256']}
    if '--final' in sys.argv:
        preflight=ROOT/sys.argv[sys.argv.index('--preflight')+1]
        evidence=read(preflight); gate=read(OUT/'END_GATE.json')
        assert evidence['passed'] and evidence['protocol_unchanged'] and evidence['existing_private_and_historical_files_unchanged']
        assert gate['exit_code']==0 and gate['gate_result']['real_dispatch_enabled'] is False
        result.update(actual_end_preflight=preflight.relative_to(ROOT).as_posix(),actual_end_preflight_sha256=sha(preflight),
            actual_end_preflight_scope=evidence['scope'],actual_slot_read_denials=[s['protected_file_read_denials'] for s in evidence['slots']],
            synthetic_test_methods=evidence['synthetic_test_methods'],
            gate_evidence_sha256=sha(OUT/'END_GATE.json'),all_future_experiments_isolated_claimed=False)
        save('VALIDATION.json',result)
        save('TASK_PROGRESS.json', {'prior_two_tasks_accepted_by_user':True,'batch_closeout_authorized':True,
            'assistant_closeout_processing_complete':True,'units_reconciled':180,'total_units':180,
            'formal_PASS_components':91,'formal_eligibility_complete':False,'full_frame_frozen':False,
            'remaining_specific_human_confirmations':5,'additional_owner_source_lookup_tasks':0,
            'selection_authorized':False,'real_dispatch_enabled':False})
        pointer=BATCH/'LATEST_CLOSEOUT.json'
        assert not pointer.exists()
        pointer.write_text(json.dumps({'revision':'closeout_20261014_r001',
            'state':'closeout_20261014_r001/RECONCILED_STATE.json','report':'closeout_20261014_r001/CLOSEOUT_REPORT.md',
            'validation':'closeout_20261014_r001/VALIDATION.json','historical_TASK_STATUS_json_is_delivery_snapshot':True,
            'updated_utc':datetime.now(timezone.utc).isoformat()},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        files=[p for p in OUT.rglob('*') if p.is_file()]
        files += list((ROOT/'implementation/cp1_screening_batch50/r009').glob('*.py'))+[pointer]
        save('ARTIFACT_MANIFEST.json', {'version':'cp1-next150-closeout-artifact-manifest-r009',
            'files':[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(files)],
            'includes_implementation_and_latest_pointer':True,'self_excluded_to_avoid_circular_hash':True,
            'original_inputs_referenced_by':'PRESERVATION_BASELINE.json'})
    else: save('DRAFT_VALIDATION.json',result)
    print(json.dumps({k:result[k] for k in ('passed','existing_files_byte_unchanged','source_artifact_hash_count','formal_status_counts','review_conclusion_counts')},ensure_ascii=False))

if __name__=='__main__':main()
