import subprocess
import batch as b
def main():
    if b.BATCH.exists() or b.OUT.exists():raise ValueError('new batch namespace must be empty')
    original=b.read(b.PRIOR_BATCH/'SOURCE_BINDING_R001F3.json')
    for item in original['files']:assert b.digest(b.Path(item['path']))==item['sha256'],item['path']
    st=b.read(b.PRIOR_BATCH/'BATCH_EXECUTION_STATUS.json');assert st['N_locked']==20 and st['authorized_batch_processing_complete']
    store=b.AppendOnlyStore(b.BATCH)
    auth={'authority':'owner instruction to advance to 30 before unified review','owner_instruction':'如果剩余额度足够再执行10题的实验，我认为完全可以先将实验推进到30题，再进行审查和部分题目的人工判定。','timestamp_utc':b.now(),'ordinal_min':21,'ordinal_max':30,'new_question_limit':10,'batch_attempt_limit':180,'per_cluster_attempt_limit':18,'per_logical_call_attempt_limit':2,'adopted_at_N_locked':20,'amendment_sha256':b.digest(b.HERE/'SAMPLING_AND_BATCH_AUTHORIZATION.md'),'r004_run':'a1_20260903T105934Z_8d2c5a10','manual_annotation_inferred':False,'N25_decision':'CONTINUE_TO_FIXED_30','prior_N20_checkpoint_record_preserved':True,'additional_key_allowance_checks':False}
    auth['authorization_id']=b.core.canonical_sha256(auth);store.write_json('BATCH_AUTHORIZATION.json',auth)
    with (b.BATCH/'LEDGER_PRE_BATCH.jsonl').open('xb') as f:f.write(b.LEDGER.read_bytes())
    store.write_json('INITIAL_EXCLUSIONS.json',b.read(b.PRIOR_BATCH/'INITIAL_EXCLUSIONS.json'))
    outputs=[]
    for name in ['test_extension.py','test_log_prefix.py','test_failure_progression.py']:
        p=subprocess.run([str(b.SDK),'-B',str(b.HERE/name)],capture_output=True,text=True,encoding='utf-8');outputs.append(p.stdout+'\n'+p.stderr);assert p.returncode==0,outputs[-1]
    store.write_json('TEST_RESULTS.json',{'passed':True,'test_count':8,'implementation_sha256':{p.name:b.digest(p) for p in b.HERE.glob('*.py')},'scope':'extension boundaries, prior-question exclusion, unchanged frozen functions, existing log and failure-progression tests'})
    with (b.BATCH/'TEST_RESULTS_RAW.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(outputs))
    paths=set(b.Path(i['path']) for i in original['files'])
    for parent in [b.PRIOR_BATCH,b.PRIOR_OUT,b.HERE]:paths.update(p for p in parent.rglob('*') if p.is_file())
    paths.discard(b.LEDGER)
    store.write_json('SOURCE_BINDING.json',{'files':[{'path':str(p),'sha256':b.digest(p),'bytes':p.stat().st_size} for p in sorted(paths)]})
    b.protect_check();b.terminal_verified(20)
    print('Eight focused local tests passed; prior 20 protected; fixed extension 21–30 authorized.',flush=True)
if __name__=='__main__':main()
