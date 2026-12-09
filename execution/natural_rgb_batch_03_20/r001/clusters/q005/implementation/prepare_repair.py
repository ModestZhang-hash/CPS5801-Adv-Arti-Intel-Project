"""Validate the local audit repair and continue after sealed q003 without API replay."""
import subprocess
import sys
import batch as b
store=b.AppendOnlyStore(b.BATCH)
outputs=[]
for name in ['test_batch.py','test_log_prefix.py']:
    p=subprocess.run([str(b.SDK),'-B',str(b.HERE/name)],capture_output=True,text=True)
    outputs.append(p.stdout+'\n'+p.stderr)
    if p.returncode:raise ValueError(name+' failed: '+outputs[-1])
store.write_json('TEST_RESULTS_R001F1.json',{'passed':True,'test_count':7,'implementation_sha256':{p.name:b.digest(p) for p in b.HERE.glob('*.py')},'scope':'five batch tests plus append-only-log positive and tamper negative regressions'})
(b.BATCH/'TEST_RESULTS_R001F1_RAW.txt').write_text('\n'.join(outputs),encoding='utf-8')
original=b.read(b.BATCH/'SOURCE_BINDING.json')
for x in original['files']:
    if b.digest(b.Path(x['path']))!=x['sha256']:raise ValueError('prior protected file changed')
new=[{'path':str(p),'sha256':b.digest(p),'bytes':p.stat().st_size} for p in b.HERE.iterdir() if p.is_file()]
store.write_json('SOURCE_BINDING_R001F1.json',{'files':original['files']+new})
from audit import audit_cluster
proof=audit_cluster(3)
if not proof['execution_complete']:raise ValueError('q003 execution incomplete')
store.write_json('AUDIT_REPAIR_R001F1.json',{'root_cause':'CLUSTER_STATE_TRANSITIONS.jsonL was included in immutable prepared-input equality, although it is an append-only execution event log.','correction':'Verify the original saved log prefix SHA256 and JSON suffix; all other prepared inputs require exact equality.','old_error_preserved':True,'sealed_q003_modified':False,'q003_archive_sha256':proof['archive_sha256'],'q003_provider_attempts_replayed':0,'next_ordinal':4,'timestamp_utc':b.now(),'authority':'existing batch authorization permits necessary local fixes and continuous execution'})
store.append_jsonl('BATCH_PROGRESS.jsonl',{'ordinal':3,'question_id':proof['question_id'],'status':b.read(b.root(3)/'EXECUTION_STATUS.json')['terminal_status'],'cost':proof['charged_cost_usd'],'archive_sha256':proof['archive_sha256'],'timestamp_utc':b.now(),'audit_recovered_without_reexecution':True})
print('7 focused tests passed; q003 independently verified; resume at q004; zero repeated API calls',flush=True)
