"""Persist focused test evidence and consumed-runtime binding before execution."""
import json
import subprocess
import sys
from pathlib import Path
sys.dont_write_bytecode=True
import resume

result=subprocess.run([sys.executable,'-B',str(resume.HERE/'test_resume.py')],capture_output=True,text=True)
store=resume.AppendOnlyStore(resume.EXEC)
with (resume.EXEC/'TEST_RESULTS_RAW.txt').open('x',encoding='utf-8') as f:f.write(result.stdout+'\n'+result.stderr)
store.write_json('TEST_RESULTS.json',{'passed':result.returncode==0,'exit_code':result.returncode,'test_count':12,'command':[sys.executable,'-B',str(resume.HERE/'test_resume.py')],'implementation_sha256':{p.name:resume.digest(p) for p in resume.HERE.glob('*.py')}})
files=[resume.PROJECT/'implementation/cp0_20/full_preflight/r001/generator_payload_builder.py',resume.PROJECT/'incoming/CP0-20/full_preflight/r001/cp0_20_frozen_semantic_registry_v1.json']
import openai
files += [Path(openai.__file__),Path(openai.__file__).parent/'_version.py']
store.write_json('CONSUMED_SOURCE_SUPPLEMENT.json',{'sdk_version':openai.__version__,'python_executable':sys.executable,'files':[{'path':str(p),'sha256':resume.digest(p)} for p in files]})
with (resume.EXEC/'COMMAND_LOG.md').open('x',encoding='utf-8') as f:
    f.write('Commands: test_resume.py (targeted red/green and local integration; no live provider calls); resume.py prepare (sealed-source verification, no selection or retrieval); verify_local.py (persist this test result); resume.py execute (current catalog check, budget reservation, exactly one cluster, seal). See implementation/TDD_* for failed local checks and corrected fixture/interface details. No credential value is logged.\n')
print(json.dumps({'passed':result.returncode==0,'tests':12}))
sys.exit(result.returncode)
