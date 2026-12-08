"""Trusted source-only follow-up; no experimental transport or raw benchmark lookup."""
from pathlib import Path
from datetime import datetime, timezone
import json,hashlib
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OLD=BASE/'next250_20261018_r001'
OUT=BASE/'source_followup17_20261018_r002'
T0='2026-10-03T07:18:08.027012Z'
def now():return datetime.now(timezone.utc).isoformat()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,obj):
    with Path(p).open('x',encoding='utf8',newline='\n') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def init():
    assert not (OUT/'AUTHORIZATION_AND_BOUNDARY.json').exists(),'Never overwrite a previous delivery'
    roots=[BASE]
    historical=[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)} for r in roots for p in r.rglob('*') if p.is_file() and 'r020' not in p.parts and not p.is_relative_to(OUT)]
    for name in ['ACTIVE_BOUNDARY.json','FROZEN_BASELINE_v2.json']:
        p=ROOT/'outputs/cp1_isolation/r001'/name;historical.append({'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
    p=ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md';historical.append({'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
    OUT.mkdir(exist_ok=True);(OUT/'web').mkdir(exist_ok=True)
    targets=[u for u in read(OLD/'COMPONENT_LEDGER.json')['components'] if u['assistant_disposition']=='SOURCE_UNRESOLVED']
    assert len(targets)==17
    save(OUT/'HISTORICAL_BASELINE.json',{'created_utc':now(),'files':historical})
    # Existing answer/benchmark fields deliberately omitted from the research projection.
    keys=['global_rank','unit_id','original_query','proposed_wording','scope','stratum','source_keys','explanation','canonical_component_id','family_id']
    save(OUT/'TARGETS_BEFORE_LOOKUP.json',{'created_utc':now(),'components':[{k:u[k] for k in keys} for u in targets]})
    pf=ROOT/'outputs/cp1_isolation/r001/checks/20261018T154737729905Z/ISOLATION_PREFLIGHT.json'
    assert read(pf)['passed']
    save(OUT/'AUTHORIZATION_AND_BOUNDARY.json',{'created_utc':now(),'request':'补充核查17个来源证据待核实组件，尽可能补齐权威主来源，以新版本记录，沿用精简审核表。','T0_utc':T0,'protocol_sha256':sha(ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md'),'preflight':pf.relative_to(ROOT).as_posix(),'preflight_sha256':sha(pf),'gate_passed':True,'real_dispatch_enabled':False,'experimental_model_calls':0,'selection_authorized':False,'human_fields':['审核结论','问题或修改'],'source_screening_controller_is_unblinded':True,'new_raw_benchmark_lookup':False,'previous_context_contains_candidate_values':True})
    print(json.dumps({'targets':len(targets),'historical_files':len(historical),'output':str(OUT)}))
if __name__=='__main__':init()
