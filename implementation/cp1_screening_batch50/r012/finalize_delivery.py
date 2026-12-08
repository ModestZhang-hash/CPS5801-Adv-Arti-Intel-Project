"""Bind completed assistant delivery to fresh actual boundary checks, without closeout."""
import json
from source_support import ROOT,OUT,sha,now
from validate_delivery import validate

ASSESS=ROOT/'outputs/cp1_isolation/r001/assessments/next50_delivery_20261014_r001'
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(name,value):
    path=OUT/name
    assert not path.exists(),name
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def binding(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha(path)}
def main():
    checked=validate()
    preflight=load(ASSESS/'preflight_stdout.json')
    gate=load(ASSESS/'gate_stdout.json')
    assert preflight['passed'] and preflight['protocol_unchanged']
    assert preflight['existing_private_and_historical_files_unchanged']
    assert preflight['T0_utc']=='2026-10-03T07:18:08.027012Z'
    assert len(preflight['slots'])==3 and all(s['passed'] for s in preflight['slots'])
    assert all(s['protected_file_read_denials']==preflight['private_file_count']+4 for s in preflight['slots'])
    assert preflight['frozen_corpus']['real_retrieval_performed'] is False
    assert gate['screening_boundary_verified'] and gate['real_dispatch_enabled'] is False
    assert not (OUT/'TASK_STATUS_REGISTERED.json').exists()
    (OUT/'TASK_STATUS_REGISTERED.json').write_bytes((OUT/'TASK_STATUS.json').read_bytes())
    status={
        'created_utc':now(),'stage':'ASSISTANT_PROCESSING_COMPLETE_HUMAN_REVIEW_DELIVERED',
        'processing_global_ranks':[201,250],'parents':50,'components':60,
        'assistant_processing_complete':True,
        'assistant_source_verified_components':30,'assistant_exclusion_recommendations':27,
        'assistant_source_unresolved_components':3,'source_unresolved_global_ranks':[225,238,245],
        'all_units_have_processing_reasons':True,
        'human_review_complete':False,'human_decisions_received':0,'formal_PASS_components':0,
        'formal_batch_closeout_authorized':False,'formal_batch_closeout_performed':False,
        'selection_authorized':False,'selection_performed':False,'real_dispatch_enabled':False,
        'experimental_model_calls_performed':False,'candidate_specific_natural_retrieval_performed':False,
        'full_500_frame_frozen':False,'prior_screening_files_changed':False,
        'preserved_existing_file_count':checked['preserved_existing_files'],
        'human_review_entry':'CP1_batch50_screening.md',
        'delivered_component_ledger':'DELIVERED_COMPONENT_LEDGER.json',
        'delivered_parent_ledger':'DELIVERED_PARENT_SCREENING_LEDGER.json',
        'human_editable_fields_per_unit':['审核结论','问题或修改'],
        'reviewer_and_actual_date_at_session_header_only':True,
        'next_stage':'Human primary-source review; receive actual decisions and resolve comments. Assess closeout readiness, then obtain separate formal closeout authorization.',
        'delivery_actual_preflight':binding(ASSESS/'preflight_stdout.json'),
        'delivery_gate':binding(ASSESS/'gate_stdout.json'),
        'boundary_scope':'STEP1 screening boundary only; does not authorize or validate future real experimental dispatch.'}
    (OUT/'TASK_STATUS.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    audit=load(OUT/'REVIEW_FORM_QA_FINAL.json')
    assert audit['delivery_form_QA_pass'] is True
    for f in audit['inputs']:assert sha(ROOT/f['path'])==f['sha256']
    save('DELIVERY_VALIDATION.json',{
        'created_utc':now(),'passed':True,'artifact_checks':checked,
        'fresh_actual_preflight':binding(ASSESS/'preflight_stdout.json'),
        'fresh_gate':binding(ASSESS/'gate_stdout.json'),
        'fresh_boundary_scope':preflight['scope'],
        'preflight_private_file_count':preflight['private_file_count'],
        'per_slot_protected_file_read_denials':[s['protected_file_read_denials'] for s in preflight['slots']],
        'source_qa_final':binding(OUT/'REVIEW_FORM_QA_FINAL.json'),
        'status':binding(OUT/'TASK_STATUS.json'),
        'formal_batch_closeout_performed':False,
        'review_form_editable_by_human_owner':True,
        'manifest_is_delivery_fingerprint_not_an_immutable_human_review_lock':True})
    files=[binding(p) for p in sorted(OUT.rglob('*')) if p.is_file()]
    code=[binding(p) for p in sorted((ROOT/'implementation/cp1_screening_batch50/r012').glob('*.py'))]
    save('DELIVERY_HASH_MANIFEST.json',{
        'created_utc':now(),'files':files,'implementation_files':code,
        'manifest_self_excluded':True,
        'purpose':'Delivery integrity fingerprint. Subsequent legitimate human edits are retained and received as a new review revision; this manifest does not freeze owner-editable review files.'})
    for f in files+code:assert sha(ROOT/f['path'])==f['sha256']
    print(json.dumps({'delivered':True,'parents':50,'components':60,'files_fingerprinted':len(files),'prior_files_preserved':checked['preserved_existing_files'],'actual_boundary_preflight_passed':True,'formal_closeout_performed':False}))

if __name__=='__main__':main()
