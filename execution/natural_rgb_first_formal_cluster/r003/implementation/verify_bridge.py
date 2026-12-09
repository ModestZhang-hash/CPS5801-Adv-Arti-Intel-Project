import sys
sys.dont_write_bytecode=True
import subprocess
import resume as r
result=subprocess.run([sys.executable,'-B',str(r.HERE/'test_resume.py')],capture_output=True,text=True)
store=r.AppendOnlyStore(r.EXEC)
with (r.EXEC/'TEST_RESULTS_BRIDGE_RAW.txt').open('x',encoding='utf-8') as f:f.write(result.stdout+'\n'+result.stderr)
store.write_json('TEST_RESULTS_BRIDGE.json',{'passed':result.returncode==0,'exit_code':result.returncode,'test_count':13,'implementation_sha256':{p.name:r.digest(p) for p in r.HERE.glob('*.py')}})
store.write_json('USE_FILE_TRANSPORT.json',{'enabled':True,'reason':'sandbox account can read frozen sources; approved network account cannot. Separate audited request/ledger process from approved network transport without changing ACLs.','network_destinations':['https://openrouter.ai/api/v1/models','https://openrouter.ai/api/v1/chat/completions'],'protocol':'exclusive immutable job ID, saved-request digest + authorization + reservation verification, atomic result; at most 18 completion attempts','compatibility_smoke_run':False})
print('focused tests passed='+str(result.returncode==0))
sys.exit(result.returncode)
