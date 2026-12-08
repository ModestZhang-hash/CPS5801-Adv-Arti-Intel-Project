"""Approved network-only worker; never reads protected frozen-source files."""
import sys
import time
import os
sys.dont_write_bytecode=True
import runner as r

store=r.AppendOnlyStore(r.EXEC/'transport_bridge')
store.write_json('WORKER_STARTED.json',{'timestamp_utc':r.now(),'role':'approved network transport only','max_completions':18,'sdk_hidden_retries':0})
deadline=time.monotonic()+1200
count=0
while time.monotonic()<deadline and not (r.EXEC/'TRANSPORT_STOP.json').exists():
    for path in sorted((store.root/'jobs').glob('*.json')):
        marker=store.root/'started'/path.name
        if marker.exists():continue
        job=r.read(path)
        store.write_json('started/'+path.name,{'timestamp_utc':r.now(),'job':job})
        try:
            if job['kind']=='catalog' and path.stem=='catalog':
                result=r.accepted_run.http_json(r.accepted.OPENROUTER_BASE_URL+'/models')
            elif job['kind']=='completion':
                if count>=18:raise ValueError('network worker completion ceiling')
                wire=r.validate_bridge_job(r.EXEC,job)
                count+=1
                result=r.send_wire(wire,job['attempt_id'])
            else:raise ValueError('unsupported network job')
            output={'result':result}
        except Exception as exc:
            output={'error':r.accepted_run.sanitize_exception(exc,secret=os.environ.get('OPENROUTER_API_KEY',''))}
        # Write atomically so the audit process never observes a partial response file.
        r.accepted.assert_secret_free(output,secret=os.environ.get('OPENROUTER_API_KEY',''))
        temp=store.write_json('pending/'+path.name,output)
        final=store.root/'results'/path.name;final.parent.mkdir(exist_ok=True)
        temp.rename(final)
        print(path.stem+' completed',flush=True)
    time.sleep(.2)
print('network worker stopped; completion dispatches='+str(count),flush=True)
