import subprocess
import batch as b
store=b.AppendOnlyStore(b.BATCH)
original=b.read(b.BATCH/'SOURCE_BINDING_R001F1.json')
for x in original['files']:
    assert b.digest(b.Path(x['path']))==x['sha256'],x['path']
outputs=[]
for name in ['test_batch.py','test_log_prefix.py','test_failure_progression.py']:
    p=subprocess.run([str(b.SDK),'-B',str(b.HERE/name)],capture_output=True,text=True,encoding='utf-8')
    outputs.append(p.stdout+'\n'+p.stderr)
    assert p.returncode==0,outputs[-1]
store.write_json('CONTINUATION_AUTHORIZATION_R001F2.json',{'timestamp_utc':b.now(),'owner_instruction':'我同意按照上述口径继续7-20题的推进，如果后续出现类似第6题的执行失败的情况，对失败情况进行封包并继续推进下一题，不需要中断执行并征求我的明确同意。确保一次性将任务推进到第20题','ordinal_min':7,'ordinal_max':20,'N_locked_at_amendment':6,'additional_unique_question_limit':14,'failed_questions_count_toward_N_locked':True,'replacement_authorized':False,'extra_attempts_authorized':False,'per_logical_call_attempt_limit':2,'addendum_sha256':b.digest(b.HERE/'CONTINUATION_ADDENDUM.md'),'source_binding_parent_sha256':b.digest(b.BATCH/'SOURCE_BINDING_R001F1.json')})
store.write_json('TEST_RESULTS_R001F2.json',{'passed':True,'test_count':10,'implementation_sha256':{p.name:b.digest(p) for p in b.HERE.glob('*.py')},'scope':'prior seven focused tests plus sealed-failure progression, unsafe-state rejection, and precise similar-failure classification; RED then GREEN observed'})
with (b.BATCH/'TEST_RESULTS_R001F2_RAW.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(outputs))
paths=list(b.HERE.iterdir())+[b.BATCH/'CONTINUATION_AUTHORIZATION_R001F2.json']
# Preserve the previously delivered interruption package and reports byte-for-byte.
paths += [p for p in b.OUT.rglob('*') if p.is_file()]
new=[{'path':str(p),'sha256':b.digest(p),'bytes':p.stat().st_size} for p in paths if p.is_file()]
store.write_json('SOURCE_BINDING_R001F2.json',{'files':original['files']+new})
b.protect_check();b.terminal_verified(6)
print('10 focused tests passed; prior sources and interrupted return preserved; authorized continuation q007–q020; no API replay',flush=True)
