"""Reconcile fixed records, retained evidence, actual blank reviews and preservation."""
import json
import re
import sys
from collections import Counter
from datetime import datetime
from source_support import ROOT,OUT,sha,now

BASE=OUT.parent
RAW=ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
sys.path.insert(0,str(ROOT/'implementation/cp1_screening_batch50/r003'))
from review_workflow import parse_form

def read(name):return json.loads((OUT/name).read_text(encoding='utf-8'))
def verify_binding(binding,private=False):
    path=(ROOT/binding['path']).resolve()
    if private:assert path.is_relative_to(OUT.resolve()),path
    assert path.is_file() and sha(path)==binding['sha256'],path
def validate():
    protected=read('PRESERVATION_BASELINE.json')
    for f in protected:verify_binding(f)
    parents=read('PARENT_PROJECTION.json')
    order=json.loads((BASE/'processing_order.json').read_text(encoding='utf-8'))['all_500_in_order']
    assert len(parents)==50
    assert [p['source_id'] for p in parents]==order[200:250]
    assert [p['processing_rank'] for p in parents]==list(range(201,251))
    assert [p['batch_local_rank'] for p in parents]==list(range(1,51))
    raw_files={}
    for p in parents:
        name=p['source_file']
        if name not in raw_files:
            path=RAW/name
            raw_files[name]=(sha(path),path.read_bytes().splitlines(keepends=True))
        file_sha,lines=raw_files[name]
        assert file_sha==p['raw_file_sha256']
        import hashlib
        line=lines[p['raw_position']-1]
        assert hashlib.sha256(line).hexdigest()==p['raw_line_sha256_including_delimiter']
    initial=read('INDEPENDENT_COMPONENT_LEDGER.json')
    delivered=read('DELIVERED_COMPONENT_LEDGER.json')
    expected=[uid for p in parents for uid in p['component_ids']]
    units=delivered['components']
    assert len(expected)==len(set(expected))==60
    assert [u['unit_id'] for u in units]==expected
    assert [u['unit_id'] for u in initial['components']]==expected
    for f in read('INDEPENDENT_DECISION_SEAL.json')['files']:verify_binding(f,True)
    for f in initial['inputs']:verify_binding(f,True)
    form=(OUT/'CP1_batch50_screening.md').read_text(encoding='utf-8')
    session,values,contexts=parse_form(form,expected)
    assert all(not v for v in session.values())
    assert all(not v['decision'] and not v['note'] for v in values.values())
    assert re.findall(r'<!-- cp1-parent: ([^\n]+) -->',form)==[p['source_id'] for p in parents]
    for p in parents:assert '**原始问题**：'+p['original_query'].replace('|','／') in form
    assert form.count('| 审核人 |')==form.count('| 实际审核日期 |')==1
    assert form.count('| 审核结论 |')==form.count('| 问题或修改 |')==60
    assert '拟定审核题目：\n' not in form
    assert not any(x in form for x in ['\ufffd','â\x80','AppleÂ','ç½'])
    counts=Counter(u['assistant_disposition'] for u in units)
    expected_counts={'FACT_VERIFIED':30,'AMBIGUOUS_SCOPE':15,'PRIOR_FAMILY_OVERLAP':10,'DUPLICATE_ALIAS':2,'SOURCE_UNRESOLVED':3}
    assert counts==expected_counts
    assert Counter(u['formal_status'] for u in units)=={'PENDING_SCREEN':33,'EXCLUDED_PRE_RUN':27}
    assert all(u['assistant_processing_complete'] for u in units)
    for u in units:
        assert all(u[k] is None for k in ['human_decision','human_note','human_primary_examination','human_screener','human_review_date'])
        assert all(u[k] is False for k in ['formal_batch_closeout_performed','full_500_frame_frozen','real_dispatch_enabled'])
        assert u['assistant_explanation']
        if u['assistant_disposition']=='FACT_VERIFIED':
            assert u['source_keys']
            assert all(u['truth_record'].get(k) for k in ['independent_answer','scope','required_proposition','answer_type','aliases_and_precision'])
            assert u['truth_record']['benchmark_not_read_when_written'] is True
        else:assert u['truth_record'] is None
    assert [u['global_rank'] for u in units if u['assistant_disposition']=='SOURCE_UNRESOLVED']==[225,238,245]
    catalog=read('SOURCE_CATALOG.json')
    artifact_count=0
    for key,s in catalog.items():
        assert s['url'] and s['publisher'] and s['examined_locator']
        for f in s['artifacts']:verify_binding(f,True);artifact_count+=1
    for u in units:
        for key in u['source_keys']:
            assert key in catalog
            assert catalog[key]['url'] in form
    assert catalog['B_226_model']['publication_date'] is None
    assert catalog['B_226_model']['update_date']=='2025-02-27'
    comparisons=read('BENCHMARK_COMPARISON_REVIEWED.json')
    assert comparisons['independent_ledger_sha256']==sha(OUT/'INDEPENDENT_COMPONENT_LEDGER.json')
    assert comparisons['independent_seal_sha256']==sha(OUT/'INDEPENDENT_DECISION_SEAL.json')
    assert comparisons['initial_comparison_sha256']==sha(OUT/'BENCHMARK_COMPARISON.json')
    assert comparisons['eligibility_changed_by_benchmark'] is False
    assert comparisons['fake_or_positive_or_negative_evidence_exported'] is False
    fact_ids={u['unit_id'] for u in units if u['assistant_disposition']=='FACT_VERIFIED'}
    assert len(comparisons['components'])==30
    assert {u['unit_id'] for u in comparisons['components']}==fact_ids
    assert Counter(u['comparison'] for u in comparisons['components'])=={'BENCHMARK_MATCH':19,'BENCHMARK_UNCLEAR':9,'BENCHMARK_STALE_OR_WRONG':2}
    nobel=[u for u in comparisons['components'] if u['global_rank']==232]
    assert len(nobel)==2 and all(u['comparison']=='BENCHMARK_STALE_OR_WRONG' for u in nobel)
    assert 'Annie' in json.dumps(nobel[0]['mapped_component_answer'])
    assert 'Bernanke' in json.dumps(nobel[1]['mapped_component_answer'])
    seal_time=datetime.fromisoformat(read('INDEPENDENT_DECISION_SEAL.json')['sealed_utc'])
    assert seal_time<datetime.fromisoformat(comparisons['created_utc'])
    correction=read('DELIVERY_CORRECTIONS.json')
    assert correction['pre_benchmark_seal_unchanged'] and correction['benchmark_driven'] is False
    assert delivered['delivery_revision']['truth_values_sources_and_dispositions_unchanged']
    for old,new in zip(initial['components'],units):
        if old['global_rank']!=250:assert old==new
        else:
            assert old['truth_record']['independent_answer']==new['truth_record']['independent_answer']
            assert old['assistant_disposition']==new['assistant_disposition']
            assert old['source_keys']==new['source_keys']
            assert 'announcement' in new['truth_record']['scope']
            assert '| 事实范围及精度 | '+new['truth_record']['scope']+' |' in form
    parent_ledger=read('DELIVERED_PARENT_SCREENING_LEDGER.json')
    assert [u for p in parent_ledger for u in p['components']]==units
    family=read('FAMILY_AND_EXPOSURE_REGISTER.json')
    assert family['full_500_frame_frozen'] is False and family['old_human_records_changed'] is False
    assert family['selected_representatives']==[] and family['ranking_performed'] is False
    auth=read('AUTHORIZATION.json')
    assert auth['T0_utc']=='2026-10-03T07:18:08.027012Z'
    assert auth['human_editable_fields_per_unit']==['审核结论','问题或修改']
    assert all(auth[k] is False for k in ['formal_batch_closeout_authorized','selection_authorized','real_dispatch_enabled'])
    assert sha(ROOT/auth['start_preflight'])==auth['start_preflight_sha256']
    assert json.loads((ROOT/auth['start_preflight']).read_text(encoding='utf-8-sig'))['passed']
    return {'created_utc':now(),'passed':True,'preserved_existing_files':len(protected),
        'parents':50,'components':60,'source_catalog_entries':len(catalog),
        'source_artifact_hash_bindings_verified':artifact_count,'assistant_disposition_counts':dict(counts),
        'human_review_fields_per_unit':['审核结论','问题或修改'],'human_decisions_filled':0,
        'formal_PASS_components':0,'formal_closeout_performed':False,
        'fixed_processing_order_verified':True,'original_raw_files_and_lines_unchanged':True,
        'all_pre_benchmark_seals_unchanged':True,'documented_post_comparison_scope_correction_checked':True,
        'review_context_hashes':contexts,'review_form_sha256':sha(OUT/'CP1_batch50_screening.md')}

if __name__=='__main__':
    result=validate()
    target=OUT/'ARTIFACT_VALIDATION.json'
    assert not target.exists()
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='review_context_hashes'},ensure_ascii=False))
