"""Bounded setup for the second question, using the accepted selector and retriever."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
FIRST_IMPL=PROJECT/'implementation/natural_rgb_first_formal_cluster'
FIRST_EXEC=PROJECT/'execution/natural_rgb_first_formal_cluster'
EXEC=PROJECT/'execution/natural_rgb_second_formal_cluster/r001'
OUT=PROJECT/'output/natural_rgb_second_formal_cluster/r001'
LEDGER=FIRST_EXEC/'r001/budget_events.jsonl'
sys.path.insert(0,str(FIRST_IMPL/'r001'))
import cluster_core as core
import production_adapters as adapters
from records import AppendOnlyStore
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def exclusion_sets(manifests):
    reserved={'rgb:en_fact:0'};prior={'rgb:en_refine:160'}
    for item in manifests:
        reserved.update(item.get('reserved_exclusion_ids',[]))
        prior.update(item.get('prior_run_exclusion_ids',[]))
        q=item.get('selected_question_id',item.get('question_id'))
        if isinstance(q,str) and q.startswith('rgb:'):prior.add(q)
    return reserved,prior

def validate_package_bindings(packages,question_id,old_ids):
    if question_id=='rgb:en_refine:160' or len(packages)!=3:raise ValueError('not a second-question package set')
    if len({p['package_id'] for p in packages})!=3 or len({p['package_record_id'] for p in packages})!=3:raise ValueError('duplicate package IDs')
    for p,(i,seed) in zip(packages,enumerate([101,202,303],1)):
        if p['question_id']!=question_id or p['run_id']!=f'run_{i}' or p['retrieval_seed']!=seed or p['package_id'] in old_ids:raise ValueError('fresh package binding mismatch')

def initialize():
    if EXEC.exists() or OUT.exists():raise ValueError('namespace already exists; do not select again')
    store=AppendOnlyStore(EXEC)
    zip_path=PROJECT/'output/natural_rgb_first_formal_cluster/r003/Natural_Only_RGB_First_Formal_Cluster_Resume_r003_Return_To_Chat.zip'
    if digest(zip_path)!='db4d6494a0d4f3d9df4f22088949875415d0a890fc59f9ef7d2aaaf29bd0ffb6':raise ValueError('accepted predecessor ZIP drift')
    auth={'task':'Natural-only RGB Pilot — Execute and Seal the Second Formal Question Cluster',
          'authority':'owner explicit instruction in current task, 2026-09-04','contract_sha256':digest(HERE/'AUTHORIZATION.md'),
          'question_limit':1,'cluster_ordinal':2,'third_question_authorized':False,'first_chat_review':'PASS reported by owner; execution acceptance only',
          'first_zip_sha256':digest(zip_path),'first_manual_review':read(FIRST_EXEC/'r003/MANUAL_REVIEW_ROUTE.json'),
          'accepted_resume_path':str(FIRST_IMPL/'r003/resume.py'),'accepted_resume_sha256':digest(FIRST_IMPL/'r003/resume.py'),
          'r004_run_id':'a1_20260903T105934Z_8d2c5a10','cluster_attempt_limit':18,'attempt_limit_per_call':2,
          'retrieval_seeds':[101,202,303],'api_seed':None,'compatibility_smoke':False}
    auth['authorization_id']=core.canonical_sha256(auth)
    store.write_json('AUTHORIZATION_RECEIPT.json',auth)
    paths=set()
    for root in [FIRST_EXEC,FIRST_IMPL,PROJECT/'output/natural_rgb_first_formal_cluster']:
        paths.update(p for p in root.rglob('*') if p.is_file() and p!=LEDGER)
    for item in read(FIRST_EXEC/'r003/SOURCE_BINDING.json')['files']:
        p=Path(item['path'])
        if p!=LEDGER:
            if digest(p)!=item['sha256']:raise ValueError('accepted source drift: '+str(p))
            paths.add(p)
    for name in adapters.RAW_HASHES:paths.add(adapters.RAW_RGB/name)
    paths.add(HERE/'AUTHORIZATION.md')
    store.write_json('SOURCE_BINDING.json',{'files':[{'path':str(p),'sha256':digest(p),'bytes':p.stat().st_size} for p in sorted(paths)],'ledger_policy':'separate append-only prefix snapshot; all other predecessor files immutable'})
    with (EXEC/'LEDGER_PRE_RUN.jsonl').open('xb') as f:f.write(LEDGER.read_bytes())
    manifest_paths=sorted((PROJECT/'execution').glob('natural_rgb*/*/SELECTION_MANIFEST.json'))
    status_paths=sorted((PROJECT/'execution').glob('natural_rgb*/*/EXECUTION_STATUS.json'))
    sources=[p for p in manifest_paths+status_paths if EXEC not in p.parents]
    reserved,prior=exclusion_sets([read(p) for p in sources])
    store.write_json('EXCLUSION_AUDIT.json',{'sources':[{'path':str(p),'sha256':digest(p)} for p in sources],'reserved_ids':sorted(reserved),'previously_selected_or_executed_ids':sorted(prior),'selection_consults_outcomes':False})
    result=core.deterministic_select(adapters.load_real_rgb_questions(),reserved,prior)
    q=result.pop('selected');result.pop('eligible_ids')
    cid='nrgc-'+core.canonical_sha256({'question_id':q['question_id'],'selection_digest':result['selection_digest']})[:24]
    public={'question_cluster_id':cid,'question_id':q['question_id'],'question_text':q['question'],'question_text_hash':core.canonical_sha256(q['question']),
            'dataset':'RGB','partition_role':'FORMAL_EMPIRICAL','source_split':q['source_file'].removesuffix('.json'),
            'source_record_sha256':q['source_record_sha256'],'selection_seed':5801,'eligibility_status':'SELECTED_LOCKED','gold_answer_hash':core.canonical_sha256(q['reference'])}
    ref={'access_class':'RESTRICTED_LABEL_PATH_ONLY','question_cluster_id':cid,'question_id':q['question_id'],'gold_reference':q['reference'],'gold_reference_sha256':core.canonical_sha256(q['reference']),'source_file':q['source_file'],'source_record_index':q['source_record_index']}
    manifest={**result,'selected_question_id':q['question_id'],'selection_locked':True,'question_record_hash':core.canonical_sha256(public),
              'separate_gold_reference_hash':core.canonical_sha256(ref),'source_files':[{'path':str(adapters.RAW_RGB/n),'sha256':h} for n,h in adapters.RAW_HASHES.items()],
              'exact_formula':'SHA256(UTF8(selector_identity) || 0x00 || UTF8("5801") || 0x00 || UTF8(question_id))','prior_run_exclusion_ids':result['prior_exclusion_ids']}
    store.write_json('SELECTION_MANIFEST.json',manifest)
    store.write_json('QUESTION_RECORD_PUBLIC.json',public)
    store.write_json('restricted/REFERENCE_RECORD.json',ref)
    store.append_jsonl('CLUSTER_STATE_TRANSITIONS.jsonL',{'state':'SECOND_QUESTION_SELECTED_LOCKED','question_id':q['question_id'],'cluster_id':cid,'provider_attempt_count':0})
    print(json.dumps({'locked':q['question_id'],'cluster':cid,'candidate_count':result['candidate_count'],'reserved':sorted(reserved),'prior':sorted(prior)}),flush=True)

def retrieve():
    if (EXEC/'RETRIEVAL_STARTED.json').exists():raise ValueError('retrieval already started; inspect checkpoint; never replace question')
    AppendOnlyStore(EXEC).write_json('RETRIEVAL_STARTED.json',{'question_id':read(EXEC/'QUESTION_RECORD_PUBLIC.json')['question_id'],'seeds':[101,202,303],'provider_calls':0})
    import execute_retrieval
    execute_retrieval.EXEC=EXEC
    execute_retrieval.main()
    print('Fresh second-question retrieval complete',flush=True)

def validate_execution_binding():
    q=read(EXEC/'QUESTION_RECORD_PUBLIC.json');m=read(EXEC/'SELECTION_MANIFEST.json');auth=read(EXEC/'AUTHORIZATION_RECEIPT.json')
    if auth['cluster_ordinal']!=2 or auth['question_limit']!=1 or auth['third_question_authorized']:raise ValueError('invalid second-cluster authority')
    if digest(HERE/'AUTHORIZATION.md')!=auth['contract_sha256']:raise ValueError('authority drift')
    if q['question_id']!=m['selected_question_id'] or core.canonical_sha256(q)!=m['question_record_hash'] or not m['selection_locked']:raise ValueError('selection drift')
    old_ids={read(FIRST_EXEC/f'r003/evidence_packages/run_{i}.json')['package_id'] for i in range(1,4)}
    packages=[read(EXEC/f'evidence_packages/run_{i}.json') for i in range(1,4)]
    validate_package_bindings(packages,q['question_id'],old_ids)
    retrieval=read(EXEC/'RETRIEVAL_RESULT.json')
    if retrieval['question_id']!=q['question_id'] or retrieval['provider_attempt_count']!=0:raise ValueError('retrieval record mismatch')
    for p,h in zip(packages,retrieval['package_hashes']):
        core.validate_evidence_package(p)
        if core.canonical_sha256(p)!=h['package_sha256']:raise ValueError('retrieval package drift')
    return q,packages

def prepare():
    import runner as r
    q,packages=validate_execution_binding()
    store=AppendOnlyStore(EXEC)
    generators=[r.map_body(adapters.build_generator_body(p['run_id'],p['retrieval_seed'],q['question_text'],core.validate_evidence_package(p)['visible_evidence'])) for p in packages]
    supports=[r.evaluator_wire('evidence_support',question=q['question_text'],answer='',evidence=core.validate_evidence_package(p)['visible_evidence']) for p in packages]
    eq=[r.evaluator_wire('answer_equivalence',answer_a_raw='',answer_b_raw='',answer_a_normalized='',answer_b_normalized='') for _ in range(3)]
    plan=r.budget_plan(generators,supports,eq)
    plan['reservation_id']='res-second-r001-'+core.canonical_sha256({'question_id':q['question_id'],'plan':plan})[:24]
    store.write_json('CALL_PLAN.json',plan)
    store.write_json('PREPARED_GENERATOR_WIRES.json',generators)
    store.write_json('CREDENTIAL_GATE.json',{'credential_name':'OPENROUTER_API_KEY','present':bool(os.environ.get('OPENROUTER_API_KEY')),'value_persisted':False})
    store.write_json('USE_FILE_TRANSPORT.json',read(FIRST_EXEC/'r003/USE_FILE_TRANSPORT.json'))
    result=subprocess.run([sys.executable,'-B',str(HERE/'test_second.py')],capture_output=True,text=True)
    with (EXEC/'TEST_RESULTS_RAW.txt').open('x',encoding='utf-8') as f:f.write(result.stdout+'\n'+result.stderr)
    store.write_json('TEST_RESULTS.json',{'passed':result.returncode==0,'exit_code':result.returncode,'test_count':3,'scope':'new question exclusion and package binding; accepted computational functions AST unchanged; second namespace','implementation_sha256':{p.name:digest(p) for p in HERE.glob('*.py')}})
    if result.returncode:raise ValueError('targeted tests failed')
    print(json.dumps({'prepared':True,'question_id':q['question_id'],'reservation_usd':plan['reservation_usd'],'test_count':3}),flush=True)

if __name__=='__main__': {'initialize':initialize,'retrieve':retrieve,'prepare':prepare}[sys.argv[1]]()
