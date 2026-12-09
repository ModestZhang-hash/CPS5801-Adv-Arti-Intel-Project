"""Network-only worker for authorized immutable jobs in batch q021–q030."""
import os
import sys
import time
from collections import Counter
sys.dont_write_bytecode=True
import batch as b
import runner as r
store=b.AppendOnlyStore(b.BATCH/'network_worker_f1')
auth=b.read(b.BATCH/'BATCH_AUTHORIZATION.json')
if auth['ordinal_min']!=21 or auth['ordinal_max']!=30 or auth['batch_attempt_limit']!=180:raise ValueError('invalid batch scope')
store.write_json('STARTED.json',{'timestamp_utc':b.now(),'max_completions':180,'max_per_cluster':18,'sdk_hidden_retries':0})

deadline=time.monotonic()+7200
counts=Counter({n:len(list((b.root(n)/'attempts').glob('*.json'))) for n in range(21,31)})
while time.monotonic()<deadline and not (b.BATCH/'NETWORK_STOP_F1.json').exists():
    for n in range(28,31):
        ex=b.root(n);bridge=ex/'transport_bridge'
        for path in sorted((bridge/'jobs').glob('*.json')):
            st=b.AppendOnlyStore(bridge)
            if (bridge/'started'/path.name).exists():continue
            job=b.read(path);ca=b.read(ex/'AUTHORIZATION_RECEIPT.json')
            if ca['cluster_ordinal']!=n or ca['batch_authorization_id']!=auth['authorization_id']:raise ValueError('cross-cluster authority mismatch')
            st.write_json('started/'+path.name,{'timestamp_utc':b.now(),'job':job,'cluster_ordinal':n})
            try:
                if job['kind']=='catalog' and path.stem=='catalog':
                    result=r.accepted_run.http_json(r.accepted.OPENROUTER_BASE_URL+'/models')
                elif job['kind']=='completion':
                    if counts[n]>=18 or sum(counts.values())>=180:raise ValueError('batch completion ceiling')
                    wire=r.validate_bridge_job(ex,job)
                    req=b.read(ex/'requests'/f"{job['attempt_id']}.json")
                    q=b.read(ex/'QUESTION_RECORD_PUBLIC.json')
                    if req['controls']['question_id']!=q['question_id'] or req['controls']['cluster_id']!=q['question_cluster_id']:raise ValueError('cross-cluster request')
                    counts[n]+=1
                    result=r.send_wire(wire,job['attempt_id'])
                else:raise ValueError('unsupported job')
                output={'result':result}
            except Exception as exc:output={'error':r.accepted_run.sanitize_exception(exc,secret=os.environ.get('OPENROUTER_API_KEY',''))}
            r.accepted.assert_secret_free(output,secret=os.environ.get('OPENROUTER_API_KEY',''))
            temp=st.write_json('pending/'+path.name,output)
            dest=bridge/'results'/path.name;dest.parent.mkdir(exist_ok=True);temp.rename(dest)
            print(f'q{n:03d} {path.stem} completed',flush=True)
    time.sleep(.2)
store.write_json('STOPPED.json',{'timestamp_utc':b.now(),'completion_attempts':sum(counts.values()),'per_cluster':dict(counts),'stop_marker':(b.BATCH/'NETWORK_STOP_F1.json').exists(),'counts_include_prior_worker_attempts':True})
print('network worker stopped; completion attempts='+str(sum(counts.values())),flush=True)
