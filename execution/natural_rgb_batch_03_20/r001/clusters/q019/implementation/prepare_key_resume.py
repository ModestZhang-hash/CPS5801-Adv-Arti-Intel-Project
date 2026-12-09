import subprocess
import batch as b
store=b.AppendOnlyStore(b.BATCH)
original=b.read(b.BATCH/'SOURCE_BINDING_R001F2.json')
for item in original['files']:assert b.digest(b.Path(item['path']))==item['sha256'],item['path']
assert not b.root(17).exists()
outputs=[]
for name in ['test_batch.py','test_log_prefix.py','test_failure_progression.py','test_key_resume.py']:
    p=subprocess.run([str(b.SDK),'-B',str(b.HERE/name)],capture_output=True,text=True,encoding='utf-8')
    outputs.append(p.stdout+'\n'+p.stderr);assert p.returncode==0,outputs[-1]
store.write_json('CONTINUATION_AUTHORIZATION_R001F3.json',{'timestamp_utc':b.now(),'owner_instruction':'API Key额度上限已经可以保证后续的实验，如果达到上限直接中断任务提醒我即可。','preceding_owner_instruction':'已提高API key的总限额，可以继续中子星当前任务','ordinal_min':17,'ordinal_max':20,'N_locked_at_resume':16,'additional_unique_question_limit':4,'failed_questions_count_toward_N_locked':True,'replacement_authorized':False,'replay_authorized':False,'added_key_allowance_checks_authorized':False,'q016_retained_archive_sha256':'04cd538f11c8c3b63faba20dea48d2573416a142b293712936f79783df89158b','addendum_sha256':b.digest(b.HERE/'EXTERNAL_LIMIT_RESUME.md'),'parent_authorization_sha256':b.digest(b.BATCH/'CONTINUATION_AUTHORIZATION_R001F2.json')})
store.write_json('TEST_RESULTS_R001F3.json',{'passed':True,'test_count':11,'implementation_sha256':{p.name:b.digest(p) for p in b.HERE.glob('*.py')},'scope':'prior 10 focused tests plus exact retained-q016 exception; no compatibility smoke or extra model calls'})
with (b.BATCH/'TEST_RESULTS_R001F3_RAW.txt').open('x',encoding='utf-8') as f:f.write('\n'.join(outputs))
paths=list(b.HERE.iterdir())+[b.BATCH/'CONTINUATION_AUTHORIZATION_R001F3.json']+[p for p in b.OUT.rglob('*') if p.is_file()]
new=[{'path':str(p),'sha256':b.digest(p),'bytes':p.stat().st_size} for p in paths if p.is_file()]
store.write_json('SOURCE_BINDING_R001F3.json',{'files':original['files']+new})
b.protect_check();b.terminal_verified(16)
print('11 focused tests passed; previous evidence preserved; ready to execute q017–q020.',flush=True)
