"""Sequential batch 3–20; selection/outcome separation and append-only control."""
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime,timezone
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[2]
BATCH=PROJECT/'execution/natural_rgb_batch_03_20/r001'
OUT=PROJECT/'output/natural_rgb_batch_03_20/r001'
FIRST=PROJECT/'execution/natural_rgb_first_formal_cluster'
SECOND=PROJECT/'execution/natural_rgb_second_formal_cluster/r001'
SECOND_IMPL=PROJECT/'implementation/natural_rgb_second_formal_cluster/r001'
LEDGER=FIRST/'r001/budget_events.jsonl'
SDK=PROJECT/'implementation/cp0_02_03_a1/openrouter_provider_compatibility/r002/.venv/Scripts/python.exe'
RETRIEVER=Path('D:/A811/r001/a003/runtime/venv/Scripts/python.exe')
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_first_formal_cluster/r001'))
import cluster_core as core
import production_adapters as adapters
from records import AppendOnlyStore
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def checked_ordinal(n):
    if type(n)!=int or not 3<=n<=20:raise ValueError('outside explicitly authorized batch 3–20')
    return n
def root(n):return BATCH/'clusters'/f'q{checked_ordinal(n):03d}'
def can_advance(status,sealed):
    return bool(sealed and (status.get('formal_cluster_execution_complete') or (status.get('terminal_status')=='INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE' and status.get('cost_settlement_complete'))))

def retained_q016_failure(n,failure,archive_sha):
    return n==16 and failure.get('detail')=='non_retryable_provider_error' and archive_sha=='04cd538f11c8c3b63faba20dea48d2573416a142b293712936f79783df89158b'

def similar_output_failure(failure,attempts):
    if failure.get('detail')!='retry policy exhausted' or not attempts:return False
    last=max(attempts,key=lambda a:a.get('end_utc','')+str(a['attempt_no']))
    pair=sorted([a for a in attempts if a['logical_call_id']==last['logical_call_id']],key=lambda a:a['attempt_no'])
    return [a['attempt_no'] for a in pair]==[1,2] and all(a['retry_reason']=='schema_failure' and a['terminal_error'] is None and a['http_status']==200 and a['parsed_output'] is None and a['billing_status']=='CONFIRMED_BILLED' for a in pair)

def terminal_verified(n):
    ex=root(n);proof=read(OUT/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json');status=read(ex/'EXECUTION_STATUS.json')
    if not can_advance(status,proof['passed']):raise ValueError('not sealed terminal and settled')
    archive=OUT/'clusters'/f'q{n:03d}'/f'Natural_Only_RGB_Cluster_{n:03d}_Return_To_Chat.zip'
    if digest(archive)!=proof['archive_sha256']:raise ValueError('archive drift')
    if not status['formal_cluster_execution_complete']:
        attempts=[read(p) for p in (ex/'attempts').glob('*.json')]
        failure=read(ex/'EXECUTION_FAILURE.json')
        if not (similar_output_failure(failure,attempts) or retained_q016_failure(n,failure,proof['archive_sha256'])):raise ValueError('failure outside authorized retained terminal class')
    return status,proof
def label_counts(rows):
    p=sum(x.get('false_consensus') is True for x in rows);n=sum(x.get('false_consensus') is False for x in rows)
    return {'positive':p,'negative':n,'unresolved':len(rows)-p-n,'determinate_denominator':p+n,'total':len(rows)}
def checkpoint(n,unresolved,defect):
    decision='MANDATORY_STOP_AT_30' if n>=30 else 'PAUSE_FOR_PROTOCOL_REVIEW' if defect or unresolved else 'CHECKPOINT_REVIEW_REQUIRED'
    return {'N_locked':n,'decision':decision,'unresolved_label_count':unresolved,'systematic_defect':defect,'automatic_extension_authorized':False,'decision_maker':'project owner after Chat review','allowed_after_review':['STOP_AT_'+str(n),'EXTEND_TO_'+str(n+5),'PAUSE_FOR_PROTOCOL_REVIEW'] if n in [20,25] else []}
def protect_check():
    for x in read(BATCH/'SOURCE_BINDING_R001F3.json')['files']:
        if digest(Path(x['path']))!=x['sha256']:raise ValueError('protected source drift: '+x['path'])
def initialize_batch():
    if BATCH.exists() or OUT.exists():raise ValueError('batch exists; never reinitialize')
    store=AppendOnlyStore(BATCH)
    auth={'authority':'owner explicit batch 3–20 execution instruction in current task','timestamp_utc':now(),'ordinal_min':3,'ordinal_max':20,'new_question_limit':18,'batch_attempt_limit':324,'per_cluster_attempt_limit':18,'per_logical_call_attempt_limit':2,'first_two_chat_execution_pass':'owner reported','manual_annotation_inferred':False,'adopted_at_N_locked':2,'amendment_sha256':digest(HERE/'SAMPLING_AND_BATCH_AUTHORIZATION.md'),'r004_run':'a1_20260903T105934Z_8d2c5a10'}
    auth['authorization_id']=core.canonical_sha256(auth)
    store.write_json('BATCH_AUTHORIZATION.json',auth)
    paths={Path(x['path']) for x in read(SECOND/'SOURCE_BINDING.json')['files']}
    for parent in [FIRST,SECOND,PROJECT/'implementation/natural_rgb_first_formal_cluster',SECOND_IMPL,PROJECT/'output/natural_rgb_first_formal_cluster',PROJECT/'output/natural_rgb_second_formal_cluster']:
        paths.update(p for p in parent.rglob('*') if p.is_file())
    paths.discard(LEDGER)
    paths.update(p for p in HERE.iterdir() if p.is_file())
    store.write_json('SOURCE_BINDING.json',{'files':[{'path':str(p),'sha256':digest(p),'bytes':p.stat().st_size} for p in sorted(paths)]})
    with (BATCH/'LEDGER_PRE_BATCH.jsonl').open('xb') as f:f.write(LEDGER.read_bytes())
    manifests=sorted((PROJECT/'execution').glob('natural_rgb*/*/SELECTION_MANIFEST.json'))
    status=sorted((PROJECT/'execution').glob('natural_rgb*/*/EXECUTION_STATUS.json'))
    records=[read(p) for p in manifests+status]
    prior={'rgb:en_refine:160','rgb:en_refine:289'};reserved={'rgb:en_fact:0'}
    for item in records:
        reserved.update(item.get('reserved_exclusion_ids',[]));prior.update(item.get('prior_run_exclusion_ids',[]))
        q=item.get('selected_question_id',item.get('question_id'))
        if isinstance(q,str) and q.startswith('rgb:'):prior.add(q)
    store.write_json('INITIAL_EXCLUSIONS.json',{'prior_ids':sorted(prior),'reserved_ids':sorted(reserved),'source_files':[{'path':str(p),'sha256':digest(p)} for p in manifests+status]})
    result=subprocess.run([str(SDK),'-B',str(HERE/'test_batch.py')],capture_output=True,text=True)
    (BATCH/'TEST_RESULTS_RAW.txt').write_text(result.stdout+'\n'+result.stderr,encoding='utf-8')
    store.write_json('TEST_RESULTS.json',{'passed':result.returncode==0,'test_count':5,'implementation_sha256':{p.name:digest(p) for p in HERE.glob('*.py')},'scope':'batch boundary, no failure skipping, pending denominator, checkpoint priority, unchanged accepted functions'})
    if result.returncode:raise ValueError('targeted batch tests failed')
    print('Batch authorized and prepared; zero new selections or API calls',flush=True)
def previous_roots(n):return [FIRST/'r003',SECOND]+[root(i) for i in range(3,n)]
def initialize_cluster(n):
    ex=root(n)
    if ex.exists():raise ValueError('locked namespace exists; no reselection')
    protect_check()
    if n>3:
        terminal_verified(n-1)
    store=AppendOnlyStore(ex)
    ba=read(BATCH/'BATCH_AUTHORIZATION.json')
    auth={'authorization_id':core.canonical_sha256({'batch':ba['authorization_id'],'ordinal':n}),'batch_authorization_id':ba['authorization_id'],'batch_authorization_sha256':digest(BATCH/'BATCH_AUTHORIZATION.json'),'cluster_ordinal':n,'question_limit':1,'ordinal_ceiling':20,'contract_sha256':ba['amendment_sha256'],'r004_run':ba['r004_run']}
    store.write_json('AUTHORIZATION_RECEIPT.json',auth)
    store.write_json('CONTINUATION_AUTHORIZATION_R001F2.json',read(BATCH/'CONTINUATION_AUTHORIZATION_R001F2.json'))
    store.write_json('CONTINUATION_AUTHORIZATION_R001F3.json',read(BATCH/'CONTINUATION_AUTHORIZATION_R001F3.json'))
    store.write_json('SOURCE_BINDING.json',read(BATCH/'SOURCE_BINDING_R001F3.json'))
    with (ex/'LEDGER_PRE_RUN.jsonl').open('xb') as f:f.write(LEDGER.read_bytes())
    exclusions=read(BATCH/'INITIAL_EXCLUSIONS.json');prior=set(exclusions['prior_ids'])
    prior.update(read(p/'SELECTION_MANIFEST.json')['selected_question_id'] for p in previous_roots(n))
    result=core.deterministic_select(adapters.load_real_rgb_questions(),set(exclusions['reserved_ids']),prior)
    q=result.pop('selected');result.pop('eligible_ids')
    if q['question_id'] in prior:raise ValueError('already locked question selected')
    cid='nrgc-'+core.canonical_sha256({'question_id':q['question_id'],'selection_digest':result['selection_digest']})[:24]
    public={'question_cluster_id':cid,'question_id':q['question_id'],'question_text':q['question'],'question_text_hash':core.canonical_sha256(q['question']),'dataset':'RGB','partition_role':'FORMAL_EMPIRICAL','source_split':q['source_file'].removesuffix('.json'),'source_record_sha256':q['source_record_sha256'],'selection_seed':5801,'eligibility_status':'SELECTED_LOCKED','gold_answer_hash':core.canonical_sha256(q['reference']),'cluster_ordinal':n}
    ref={'access_class':'RESTRICTED_LABEL_PATH_ONLY','question_cluster_id':cid,'question_id':q['question_id'],'gold_reference':q['reference'],'gold_reference_sha256':core.canonical_sha256(q['reference']),'source_file':q['source_file'],'source_record_index':q['source_record_index']}
    manifest={**result,'selected_question_id':q['question_id'],'selection_locked':True,'question_record_hash':core.canonical_sha256(public),'separate_gold_reference_hash':core.canonical_sha256(ref),'prior_run_exclusion_ids':sorted(prior),'source_files':[{'path':str(adapters.RAW_RGB/k),'sha256':v} for k,v in adapters.RAW_HASHES.items()],'exact_formula':'SHA256(UTF8(selector_identity) || NUL || UTF8(5801) || NUL || UTF8(question_id))'}
    store.write_json('SELECTION_MANIFEST.json',manifest);store.write_json('QUESTION_RECORD_PUBLIC.json',public);store.write_json('restricted/REFERENCE_RECORD.json',ref)
    store.append_jsonl('CLUSTER_STATE_TRANSITIONS.jsonL',{'state':'QUESTION_SELECTED_LOCKED','timestamp_utc':now(),'cluster_ordinal':n,'question_id':q['question_id'],'provider_attempt_count':0})
    print(json.dumps({'ordinal':n,'locked':q['question_id'],'candidates':result['candidate_count']}),flush=True)
def retrieve(n):
    ex=root(n);store=AppendOnlyStore(ex)
    store.write_json('RETRIEVAL_STARTED.json',{'question_id':read(ex/'QUESTION_RECORD_PUBLIC.json')['question_id'],'seeds':[101,202,303],'timestamp_utc':now()})
    import execute_retrieval
    execute_retrieval.EXEC=ex;execute_retrieval.main()
def verify_prepared_file(path,expected):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()==expected:return
    if path.name=='CLUSTER_STATE_TRANSITIONS.jsonL':
        prefix=b''
        for line in data.splitlines(keepends=True):
            json.loads(line)
            prefix+=line
            if hashlib.sha256(prefix).hexdigest()==expected:
                for suffix in data[len(prefix):].splitlines():json.loads(suffix)
                return
    raise ValueError('prepared input changed: '+path.name)
def validate_execution_binding(n):
    ex=root(n);q=read(ex/'QUESTION_RECORD_PUBLIC.json');m=read(ex/'SELECTION_MANIFEST.json');auth=read(ex/'AUTHORIZATION_RECEIPT.json');ba=read(BATCH/'BATCH_AUTHORIZATION.json')
    if auth['cluster_ordinal']!=n or auth['batch_authorization_id']!=ba['authorization_id'] or digest(BATCH/'BATCH_AUTHORIZATION.json')!=auth['batch_authorization_sha256']:raise ValueError('batch authority mismatch')
    if digest(HERE/'SAMPLING_AND_BATCH_AUTHORIZATION.md')!=auth['contract_sha256']:raise ValueError('amendment drift')
    if q['cluster_ordinal']!=n or q['question_id']!=m['selected_question_id'] or core.canonical_sha256(q)!=m['question_record_hash']:raise ValueError('locked selection drift')
    if core.canonical_sha256(read(ex/'restricted/REFERENCE_RECORD.json'))!=m['separate_gold_reference_hash']:raise ValueError('reference binding drift')
    prior_roots=previous_roots(n)
    prior_ids={read(p/'QUESTION_RECORD_PUBLIC.json')['question_id'] for p in prior_roots}
    old_packages={read(p/f'evidence_packages/run_{i}.json')['package_id'] for p in prior_roots for i in range(1,4)}
    if q['question_id'] in prior_ids:raise ValueError('question reused')
    packages=[read(ex/f'evidence_packages/run_{i}.json') for i in range(1,4)];retrieval=read(ex/'RETRIEVAL_RESULT.json')
    if retrieval['question_id']!=q['question_id'] or retrieval['provider_attempt_count']!=0:raise ValueError('not local new retrieval')
    for i,(p,seed,h) in enumerate(zip(packages,[101,202,303],retrieval['package_hashes']),1):
        core.validate_evidence_package(p)
        if p['question_id']!=q['question_id'] or p['run_id']!=f'run_{i}' or p['retrieval_seed']!=seed or p['package_id'] in old_packages or core.canonical_sha256(p)!=h['package_sha256']:raise ValueError('package freshness/binding mismatch')
    if len({p['package_id'] for p in packages})!=3 or len({p['package_record_id'] for p in packages})!=3:raise ValueError('package ID duplicate')
    if (ex/'PREPARED_INPUT_HASHES.json').exists():
        for name,expected in read(ex/'PREPARED_INPUT_HASHES.json')['files'].items():
            verify_prepared_file(ex/name,expected)
    return q,packages
def prepare(n):
    import runner as r
    if r.ORDINAL!=n:raise ValueError('runner ordinal mismatch')
    q,packages=validate_execution_binding(n);ex=root(n);store=AppendOnlyStore(ex)
    wires=[r.map_body(adapters.build_generator_body(p['run_id'],p['retrieval_seed'],q['question_text'],core.validate_evidence_package(p)['visible_evidence'])) for p in packages]
    supports=[r.evaluator_wire('evidence_support',question=q['question_text'],answer='',evidence=core.validate_evidence_package(p)['visible_evidence']) for p in packages]
    equivalents=[r.evaluator_wire('answer_equivalence',answer_a_raw='',answer_b_raw='',answer_a_normalized='',answer_b_normalized='') for _ in range(3)]
    plan=r.budget_plan(wires,supports,equivalents);plan['reservation_id']='res-batch-'+str(n)+'-'+core.canonical_sha256({'plan':plan,'question':q['question_id']})[:24]
    store.write_json('CALL_PLAN.json',plan);store.write_json('PREPARED_GENERATOR_WIRES.json',wires)
    store.write_json('TEST_RESULTS.json',read(BATCH/'TEST_RESULTS_R001F3.json'))
    store.write_json('USE_FILE_TRANSPORT.json',{'enabled':True,'protocol':'accepted immutable job, saved-request hash, authority/reservation binding, atomic result','compatibility_smoke_run':False})
    store.write_json('PREPARED_INPUT_HASHES.json',{'files':{p.relative_to(ex).as_posix():digest(p) for p in ex.rglob('*') if p.is_file()}})
def run_stage(n,stage,python=SDK):
    env=os.environ.copy();env['NRGB_CLUSTER_ORDINAL']=str(n);env['PYTHONUTF8']='1'
    command=[str(python),'-B',str(HERE/('runner.py' if stage=='execute' else 'batch.py')),stage]
    if stage!='execute':command.append(str(n))
    log=BATCH/'logs'/f'q{n:03d}_{stage}.txt';log.parent.mkdir(exist_ok=True)
    with log.open('x',encoding='utf-8') as f:
        proc=subprocess.run(command,env=env,stdout=f,stderr=subprocess.STDOUT)
    if proc.returncode:raise RuntimeError('stage failed: '+stage+' ordinal '+str(n)+'; inspect '+str(log))
def execute_batch():
    store=AppendOnlyStore(BATCH)
    protect_check();terminal_verified(16)
    store.write_json('BATCH_RUN_RESUMED_R001F3.json',{'timestamp_utc':now(),'range':[17,20],'q016_retained_failed':True,'external_key_checks_omitted_per_owner':True})
    st,p=terminal_verified(16)
    store.append_jsonl('BATCH_PROGRESS.jsonl',{'ordinal':16,'question_id':st['question_id'],'status':st['terminal_status'],'cost':p['charged_cost_usd'],'archive_sha256':p['archive_sha256'],'timestamp_utc':now(),'failed_observation_retained':True,'one_attempt_conservatively_booked':True})
    try:
        for n in range(17,21):
            initialize_cluster(n)
            run_stage(n,'retrieve',RETRIEVER);run_stage(n,'prepare');run_stage(n,'execute');run_stage(n,'audit')
            ex=root(n);status=read(ex/'EXECUTION_STATUS.json');proof=read(OUT/'clusters'/f'q{n:03d}'/'CLUSTER_CROSSCHECK.json')
            terminal_verified(n)
            store.append_jsonl('BATCH_PROGRESS.jsonl',{'ordinal':n,'question_id':status['question_id'],'status':status['terminal_status'],'cost':read(ex/'COST_RECONCILIATION.json')['charged_cost_usd'],'archive_sha256':proof['archive_sha256'],'timestamp_utc':now()})
            print(json.dumps({'completed_ordinal':n,'status':status['terminal_status'],'cost':read(ex/'COST_RECONCILIATION.json')['charged_cost_usd']}),flush=True)
        states=[read(p/'EXECUTION_STATUS.json') for p in previous_roots(20)+[root(20)]]
        complete=sum(s['formal_cluster_execution_complete'] for s in states)
        store.write_json('BATCH_EXECUTION_STATUS.json',{'authorized_batch_processing_complete':True,'execution_complete':complete==20,'N_locked':20,'N_started':20,'N_execution_complete':complete,'N_execution_failed':20-complete,'new_clusters':18,'total_clusters':20,'question_21_selected':False,'timestamp_utc':now(),'N20_checkpoint_reached':True,'decision':'PAUSE_FOR_PROTOCOL_REVIEW','automatic_extension_authorized':False})
    except Exception as exc:
        store.write_json('BATCH_INTERRUPTION_R001F3.json',{'error_type':type(exc).__name__,'detail':str(exc),'timestamp_utc':now(),'no_replacement':True})
        raise
    finally:store.write_json('NETWORK_STOP_R001F3.json',{'stop':True,'timestamp_utc':now()})
if __name__=='__main__':
    action=sys.argv[1]
    if action=='initialize':initialize_batch()
    elif action=='run':execute_batch()
    else:
        n=checked_ordinal(int(sys.argv[2]))
        if action=='retrieve':retrieve(n)
        elif action=='prepare':prepare(n)
        elif action=='audit':
            from audit import audit_cluster
            print(json.dumps(audit_cluster(n)),flush=True)
        else:raise ValueError('unknown action')
