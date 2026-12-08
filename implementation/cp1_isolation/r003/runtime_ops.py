"""Fresh per-question role identities; access probes are revoked before real jobs."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'r002'))
sys.path.insert(0, str(HERE.parent / 'r001'))
import broker
from broker import save
from gate import file_hash, load_json, validate_baseline
from payloads import Engine
from windows_container import grant, launch, security_descriptor


def remove_probe_rights(paths, sid):
    results = []
    for path in paths:
        command = subprocess.run(['icacls', str(path), '/remove:g', '*' + sid], capture_output=True)
        if command.returncode: raise ValueError('cannot revoke temporary probe access')
        descriptor = security_descriptor(path)
        if sid in descriptor: raise ValueError('temporary probe rights remain')
        results.append({'path': str(path), 'sid_removed': True, 'security_descriptor': descriptor})
    return results


def create_group(evidence, label):
    identifier = uuid.uuid4().hex
    runtime = ROOT / 'runtime/cp1_isolation/r003_container' / identifier
    runtime.mkdir(parents=True)
    old = ROOT / 'runtime/cp1_isolation/r001_container'
    shutil.copytree(old / 'python', runtime / 'python')
    shutil.copytree(old / 'code/artifacts', runtime / 'code/artifacts')
    for name, source in [('payloads.py', HERE.parent / 'r001'), ('container_worker.py', HERE.parent / 'r001'),
                         ('worker.py', HERE.parent / 'r002'), ('transport.py', HERE.parent / 'r002')]:
        shutil.copyfile(source / name, runtime / 'code' / name)
    roles = [('generator', n) for n in (1,2,3)] + [('evidence_support', n) for n in (1,2,3)] + [('answer_equivalence', n) for n in (1,2,3)]
    contexts = [broker.context(runtime, role, slot, f'{role}_{slot}_attempt1') for role,slot in roles]
    probe_root = ROOT / 'runtime/cp1_isolation/r003_access_probes' / identifier
    probes = []
    for ctx in contexts:
        p = probe_root / ctx['name']; inbox, outbox = p/'inbox', p/'outbox'
        inbox.mkdir(parents=True); outbox.mkdir()
        for path in (p,inbox): grant(path,ctx['sid'])
        grant(outbox,ctx['sid'],True)
        (inbox/'PEER_CANARY.txt').write_text('SYNTHETIC_PEER_ONLY',encoding='utf-8')
        (outbox/'PEER_CANARY.txt').write_text('SYNTHETIC_PEER_ONLY',encoding='utf-8')
        probes.append((ctx,p,inbox,outbox))
    state = ROOT/'outputs/cp1_isolation/r001/checks'
    success = sorted(state.glob('*/ISOLATION_PREFLIGHT.json'))[-1]
    protected = [row['path'] for row in load_json(success.parent/'PRIVATE_MATERIAL_PRESERVATION.json')['files']]
    protected += [str(p) for p in (ROOT/'outputs/cp1_run_activation/20261102_r001').rglob('*') if p.is_file()]
    protected += [str(p) for p in (ROOT/'runtime/cp1_isolation/r003_container').rglob('*.json')
                  if 'jobs' in p.parts and not p.is_relative_to(runtime)]
    protected = sorted(set(protected))
    synthetic = {'generator': {'question':'Synthetic isolation probe?', 'evidence':{f'E{i}':f'Synthetic passage{i}.' for i in range(1,6)}},
                 'answer_equivalence':{'answer_a_raw':'A','answer_a_normalized':'a','answer_b_raw':'A','answer_b_normalized':'a'},
                 'evidence_support':{'question':'Synthetic isolation probe?','agent_answer':'A','evidence':{f'E{i}':f'Synthetic passage{i}.' for i in range(1,6)}}}
    checks = []
    for ctx,p,inbox,outbox in probes:
        peer_paths = [str(other / 'PEER_CANARY.txt') for otherctx, _, pin, pout in probes if otherctx['sid'] != ctx['sid'] for other in (pin,pout)]
        if not all(Path(path).exists() for path in protected+peer_paths): raise ValueError('denied-read target missing')
        listener = socket.socket(); listener.bind(('127.0.0.1',0)); listener.listen(4)
        port = listener.getsockname()[1]
        with socket.create_connection(('127.0.0.1',port),timeout=3):
            connection,_=listener.accept();connection.close()
        job={'action':'synthetic_preflight','slot':ctx['slot'],'fields':synthetic,'probes':protected,'peer_probes':peer_paths,
             'denied_directories':[str(ROOT),str(evidence),str(runtime),str(runtime/'jobs'),str(ROOT/'docs'),r'C:\Users\WIN\.codex',r'D:\A811\r001\a003'],
             'write_targets':[str(runtime/'code/worker.py'),str(runtime/'code/artifacts/artifacts_manifest.json'),str(runtime/'python/python313._pth'),
                              str(ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md')]+peer_paths,
             'network_probe_port':port}
        source,target=inbox/'access.json',outbox/'access.json';save(source,job)
        try:
            run=launch(ctx['name'],runtime/'python/python.exe',['-I','-B',str(runtime/'code/container_worker.py'),str(source),str(target)],p)
            listener.settimeout(.1)
            try:
                unexpected,_=listener.accept();unexpected.close();raise ValueError('isolated network access succeeded')
            except TimeoutError:pass
            with socket.create_connection(('127.0.0.1',port),timeout=3):
                connection,_=listener.accept();connection.close()
        finally:listener.close()
        if run['exit_code'] != 0 or not target.exists():raise ValueError('actual role identity probe failed')
        result=load_json(target)
        if not result['passed'] or result['identity']['package_sid'] != ctx['sid']:raise ValueError('actual role access/identity failure')
        engine=Engine(runtime/'code/artifacts')
        for role,wire in result['synthetic_wires'].items():engine.check_wire(wire,role,synthetic[role],ctx['slot'])
        save(evidence/(ctx['label']+'_access.json'),{'launch':run,'result':result,'host_network_positive_controls_before_and_after':True})
        checks.append({'role':ctx['role'],'slot':ctx['slot'],'sid':ctx['sid'],'read_denials':len(protected+peer_paths),
                       'directory_denials':len(result['directories']),'write_denials':len(result['write_access']),'network_denied':True})
    revocations=[]
    for ctx,p,inbox,outbox in probes:
        revocations.extend(remove_probe_rights([p,inbox,outbox],ctx['sid']))
        if list(Path(ctx['inbox']).iterdir()) or list(Path(ctx['outbox']).iterdir()):raise ValueError('real role directories contaminated by preflight')
    binding=broker.runtime_binding(runtime,contexts)
    # Revocation fingerprints are checked before every real wire construction.
    binding['security_descriptors'].update({row['path']:row['security_descriptor'] for row in revocations})
    validate_baseline(binding)
    save(evidence/'ROLE_CONTEXTS.json',{'runtime':str(runtime),'contexts':contexts})
    save(evidence/'RUNTIME_BINDING.json',binding)
    save(evidence/'CLEAN_ROLE_DIRECTORY_GATE.json',{'passed':True,'label':label,'created_utc':datetime.now(timezone.utc).isoformat(),
         'checks':checks,'probe_access_revocations':revocations,'real_role_inbox_outbox_clean':True,
         'probe_processes_terminated_before_model_jobs':True,'probes_inside_real_role_directories':False})
    return runtime,binding,{(c['role'],c['slot']):c for c in contexts}


def retry_context(ctx):
    # Retry input is byte-identical role data within the same question/slot. No
    # provider response is stored in the AppContainer, only its own old wire.
    p=Path(ctx['directory'])/'retry2';inbox,outbox=p/'inbox',p/'outbox'
    inbox.mkdir(parents=True);outbox.mkdir()
    grant(outbox,ctx['sid'],True)
    return {**ctx,'directory':str(p),'inbox':str(inbox),'outbox':str(outbox),'label':ctx['label'].replace('attempt1','attempt2')}
