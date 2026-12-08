from __future__ import annotations
import argparse, json, os, platform, shutil, subprocess, sys, traceback, zipfile
from pathlib import Path
from cp0_06b_core import *

ROOT=Path(__file__).resolve().parents[1]
BOOT=ROOT/'config/input_artifact_registry.json'
POLICY=ROOT/'config/cp0_06b_policy.json'
CONTROL_NAMES={'PACKAGE_MANIFEST.json','PACKAGE_MANIFEST.json.sha256','SHA256SUMS.txt','SHA256SUMS.txt.sha256'}


def next_rev(project:Path)->Path:
    er=project/'execution/cp0_06b'; er.mkdir(parents=True,exist_ok=True)
    nums=[int(p.name[1:]) for p in er.iterdir() if p.is_dir() and p.name.startswith('r') and p.name[1:].isdigit()]
    return er/f'r{max(nums,default=0)+1:03d}'


def read_sidecar(path:Path)->str:
    if not path.is_file(): raise CP0Error('BLOCKED_REQUIRED_INPUT_NOT_FOUND',str(path))
    parts=path.read_text(encoding='ascii').strip().split()
    if not parts or len(parts[0])!=64: raise CP0Error('BLOCKED_PARENT_MANIFEST_MISMATCH',f'malformed sidecar {path}')
    return parts[0].lower()


def verified_file(path:Path, sidecar_path:Path, role:str)->dict:
    declared=read_sidecar(sidecar_path); actual=sha256_file(path)
    if declared!=actual: raise CP0Error('BLOCKED_PARENT_MANIFEST_MISMATCH',f'{role}: sidecar mismatch')
    return {'logical_role':role,'path':str(path.resolve()),'byte_count':path.stat().st_size,'sha256':actual,'sidecar_path':str(sidecar_path.resolve()),'sidecar_byte_count':sidecar_path.stat().st_size,'sidecar_sha256':sha256_file(sidecar_path)}


def validate_candidate(source_path:Path,e:dict)->dict:
    parent=source_path.parent
    required=e['required_siblings']
    paths={n:parent/n for n in required}
    missing=[n for n,p in paths.items() if not p.is_file()]
    if missing: raise CP0Error('BLOCKED_REQUIRED_INPUT_NOT_FOUND',f'{e["artifact_space"]} siblings {missing}')
    protected=[]
    protected.append(verified_file(source_path,paths['source_units.jsonl.sha256'],'source_units'))
    protected.append(verified_file(paths['snapshot_manifest.json'],paths['snapshot_manifest.json.sha256'],'snapshot_manifest'))
    protected.append(verified_file(paths['source_inventory.jsonl'],paths['source_inventory.jsonl.sha256'],'source_inventory'))
    protected.append(verified_file(paths['lineage_manifest.jsonl'],paths['lineage_manifest.jsonl.sha256'],'lineage_manifest'))
    protected.append(verified_file(paths['exclusion_and_malformed_ledger.jsonl'],paths['exclusion_and_malformed_ledger.jsonl.sha256'],'exclusion_and_malformed_ledger'))
    if protected[0]['sha256']!=e['expected_sha256']:
        raise CP0Error('BLOCKED_INPUT_IDENTITY_MISMATCH',e['artifact_space'])
    manifest=json.loads(paths['snapshot_manifest.json'].read_text(encoding='utf-8'))
    assert_manifest_no_self_reference(manifest)
    canon=json.dumps(manifest,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    if e['expected_sha256'] not in canon:
        raise CP0Error('BLOCKED_PARENT_MANIFEST_MISMATCH',f'{e["artifact_space"]} content hash absent')
    parent_id=manifest.get('snapshot_id') or manifest.get('identity',{}).get('snapshot_id')
    if not parent_id: raise CP0Error('BLOCKED_PARENT_MANIFEST_MISMATCH',f'{e["artifact_space"]} snapshot_id absent')
    count=sum(1 for _ in source_path.open('rb'))
    if count!=e['expected_record_count']:
        raise CP0Error('BLOCKED_SOURCE_COUNT_RECONCILIATION_FAILURE',f'{e["artifact_space"]}: {count}')
    return {
        'artifact_space':e['artifact_space'],
        'source_units_path':str(source_path.resolve()),
        'source_units_byte_count':source_path.stat().st_size,
        'source_units_sha256':e['expected_sha256'],
        'source_units_record_count':count,
        'parent_snapshot_id':parent_id,
        'parent_snapshot_content_sha256':e['expected_sha256'],
        'parent_manifest_path':str(paths['snapshot_manifest.json'].resolve()),
        'parent_manifest_sha256':protected[1]['sha256'],
        'parent_source_inventory_sha256':protected[2]['sha256'],
        'parent_lineage_manifest_sha256':protected[3]['sha256'],
        'parent_exclusion_ledger_sha256':protected[4]['sha256'],
        'protected_files':protected,
    }


def discover(project:Path,rev:Path):
    rev.mkdir(parents=True,exist_ok=False); control=rev/'control'; control.mkdir()
    boot=json.loads(BOOT.read_text(encoding='utf-8'))
    resolved={'registry_schema':'cp0_06b_resolved_input_registry_v1','entries':[]}
    for e in boot['entries']:
        hash_matches=[]
        for p in project.rglob(e['expected_filename']):
            try:
                if p.is_file() and sha256_file(p)==e['expected_sha256']: hash_matches.append(p.resolve())
            except OSError: pass
        if not hash_matches: raise CP0Error('BLOCKED_REQUIRED_INPUT_NOT_FOUND',e['artifact_space'])
        eligible=[]; rejected=[]
        for p in sorted(set(hash_matches),key=lambda x:str(x).lower()):
            try: eligible.append(validate_candidate(p,e))
            except Exception as ex: rejected.append({'path':str(p),'reason':str(ex)})
        if not eligible:
            write_json(control/f'{e["artifact_space"]}_REJECTED_INPUT_CANDIDATES.json',rejected)
            raise CP0Error('BLOCKED_PARENT_MANIFEST_MISMATCH',f'no fully conforming parent for {e["artifact_space"]}')
        chosen=sorted(eligible,key=lambda x:x['source_units_path'].lower())[0]
        chosen['candidate_paths']=[x['source_units_path'] for x in eligible]
        chosen['rejected_candidate_paths']=rejected
        resolved['entries'].append(chosen)
    write_json(control/'RESOLVED_INPUT_ARTIFACT_REGISTRY.json',resolved)
    write_json(control/'DISCOVERY_STATUS.json',{'status':'PREFLIGHT_INPUTS_RESOLVED','execution_revision':rev.name,'resolved_registry_sha256':sha256_file(control/'RESOLVED_INPUT_ARTIFACT_REGISTRY.json')})
    print(json.dumps({'status':'PREFLIGHT_INPUTS_RESOLVED','revision':str(rev)},sort_keys=True))


def environment_receipt():
    return {'platform':platform.platform(),'machine':platform.machine(),'python_version':platform.python_version(),'implementation':platform.python_implementation(),'executable':sys.executable,'gil_enabled':bool(getattr(sys,'_is_gil_enabled',lambda:True)()),'python_dont_write_bytecode':bool(sys.dont_write_bytecode)}


def verify_manifest_file(manifest_path:Path)->bool:
    m=json.loads(manifest_path.read_text(encoding='utf-8'))
    for x in m['files']:
        p=ROOT/x['path']
        if not p.is_file() or p.stat().st_size!=x['bytes'] or sha256_file(p)!=x['sha256']: return False
    return True


def run_tests()->dict:
    cp=subprocess.run([sys.executable,'-B',str(ROOT/'tests/test_cp0_06b.py')],cwd=ROOT,text=True,capture_output=True)
    result={'status':'PASS' if cp.returncode==0 else 'FAIL','returncode':cp.returncode,'stdout':cp.stdout,'stderr':cp.stderr}
    if cp.returncode!=0: raise CP0Error('BLOCKED_SYNTHETIC_CONFORMANCE_TEST_FAILURE',cp.stdout+cp.stderr)
    return result


def preflight(project:Path,rev:Path):
    c=rev/'control'; reg=c/'RESOLVED_INPUT_ARTIFACT_REGISTRY.json'
    if (c/'PREFLIGHT_STATUS.json').exists() or (c/'FORMAL_EXECUTION_STARTED.json').exists() or (rev/'BLOCKED_STATUS.json').exists():
        raise CP0Error('BLOCKED_APPEND_ONLY_VIOLATION','preflight phase already recorded; create a new revision')
    if not reg.is_file(): raise CP0Error('BLOCKED_REQUIRED_INPUT_NOT_FOUND','resolved registry')
    env=environment_receipt(); write_json(c/'ENVIRONMENT_RECEIPT.json',env)
    if os.name!='nt' or env['python_version']!='3.13.14' or env['implementation']!='CPython' or not env['gil_enabled'] or platform.machine().lower() not in {'amd64','x86_64'}:
        raise CP0Error('BLOCKED_RUNTIME_ENVIRONMENT_DRIFT',str(env))
    if not verify_manifest_file(ROOT/'PACKAGE_MANIFEST.json'):
        raise CP0Error('BLOCKED_IMPLEMENTATION_BUNDLE_DRIFT','package manifest')
    if not verify_manifest_file(ROOT/'IMPLEMENTATION_BUNDLE_MANIFEST.json'):
        raise CP0Error('BLOCKED_IMPLEMENTATION_BUNDLE_DRIFT','implementation manifest')
    test_result=run_tests(); write_json(c/'SYNTHETIC_TEST_REPORT.json',test_result)
    resolved=json.loads(reg.read_text(encoding='utf-8'))
    source_bytes=sum(e['source_units_byte_count'] for e in resolved['entries'])
    pol=json.loads(POLICY.read_text(encoding='utf-8'))['execution_controls']
    required=max(int(pol['minimum_free_disk_gib'])*1024**3,int(source_bytes)*int(pol['free_disk_source_byte_multiplier']))
    free=shutil.disk_usage(project).free
    disk={'source_bytes':source_bytes,'required_free_bytes':required,'observed_free_bytes':free,'status':'PASS' if free>=required else 'FAIL'}
    write_json(c/'OUTPUT_CAPACITY_REPORT.json',disk)
    if free<required: raise CP0Error('BLOCKED_INSUFFICIENT_OUTPUT_CAPACITY',json.dumps(disk,sort_keys=True))
    write_json(c/'PRE_EXECUTION_PROTECTED_INPUT_INVENTORY.json',resolved)
    impl_hash=sha256_file(ROOT/'IMPLEMENTATION_BUNDLE_MANIFEST.json')
    write_json(c/'IMPLEMENTATION_RECEIPT.json',{'implementation_bundle_manifest_sha256':impl_hash,'package_manifest_sha256':sha256_file(ROOT/'PACKAGE_MANIFEST.json'),'policy_sha256':sha256_file(POLICY),'entry_point':'scripts/run_cp0_06b.ps1'})
    write_json(c/'PREFLIGHT_STATUS.json',{'status':'PREFLIGHT_PASS','execution_revision':rev.name,'implementation_bundle_sha256':impl_hash})
    print(json.dumps({'status':'PREFLIGHT_PASS','revision':str(rev)},sort_keys=True))


def inventory_tree(root:Path):
    return [{'path':p.relative_to(root).as_posix(),'bytes':p.stat().st_size,'sha256':sha256_file(p)} for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc']


def run_materializer(cmd:list[str])->None:
    cp=subprocess.run(cmd,cwd=ROOT,text=True,capture_output=True,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONHASHSEED':'0'})
    if cp.returncode!=0:
        raise CP0Error('BLOCKED_MATERIALIZATION_SUBPROCESS_FAILURE',(cp.stdout+'\n'+cp.stderr)[-8000:])


def finalize_space_after_replay(d:Path,space:str)->None:
    report_path=d/'technical_validation_report.json'
    report=json.loads(report_path.read_text(encoding='utf-8'))
    report['deterministic_replay_status']='PASS'; report['technical_gate_status']='TECHNICAL_PASS_CANDIDATE'
    write_json(report_path,report); sidecar(report_path)
    mp=d/f'processed_manifest__{space}.json'; m=json.loads(mp.read_text(encoding='utf-8'))
    for art in m['artifact_registry']['artifacts']:
        if art['relative_name']=='technical_validation_report.json':
            art['byte_count']=report_path.stat().st_size; art['file_sha256']=sha256_file(report_path)
    m['technical_validation']['deterministic_replay_status']='PASS'
    m['technical_validation']['technical_gate_status']='TECHNICAL_PASS_CANDIDATE'
    assert_manifest_no_self_reference(m); write_json(mp,m); sidecar(mp)


def verify_protected_inputs(resolved:dict)->None:
    for e in resolved['entries']:
        for pf in e['protected_files']:
            p=Path(pf['path']); sp=Path(pf['sidecar_path'])
            if not p.is_file() or not sp.is_file() or p.stat().st_size!=pf['byte_count'] or sha256_file(p)!=pf['sha256'] or sp.stat().st_size!=pf['sidecar_byte_count'] or sha256_file(sp)!=pf['sidecar_sha256']:
                raise CP0Error('BLOCKED_PROTECTED_INPUT_MUTATION',pf['logical_role'])


def execute(project:Path,rev:Path):
    c=rev/'control'; pre=c/'PREFLIGHT_STATUS.json'
    if (c/'FORMAL_EXECUTION_STARTED.json').exists() or (rev/'TECHNICAL_EXECUTION_STATUS.json').exists() or (rev/'BLOCKED_STATUS.json').exists():
        raise CP0Error('BLOCKED_APPEND_ONLY_VIOLATION','formal execution already recorded; create a new revision')
    if not pre.is_file() or json.loads(pre.read_text(encoding='utf-8'))['status']!='PREFLIGHT_PASS':
        raise CP0Error('BLOCKED_PREFLIGHT_NOT_PASSED','')
    impl_expected=json.loads(pre.read_text(encoding='utf-8'))['implementation_bundle_sha256']
    if sha256_file(ROOT/'IMPLEMENTATION_BUNDLE_MANIFEST.json')!=impl_expected or not verify_manifest_file(ROOT/'IMPLEMENTATION_BUNDLE_MANIFEST.json'):
        raise CP0Error('BLOCKED_IMPLEMENTATION_BUNDLE_DRIFT','implementation changed after preflight')
    write_json(c/'FORMAL_EXECUTION_STARTED.json',{'event':'FORMAL_EXECUTION_STARTED','execution_revision':rev.name,'implementation_bundle_sha256':impl_expected})
    reg=json.loads((c/'RESOLVED_INPUT_ARTIFACT_REGISTRY.json').read_text(encoding='utf-8'))
    for run in ['run_a','run_b']:
        rp=rev/run
        if rp.exists(): raise CP0Error('BLOCKED_NONCLEAN_OUTPUT_DIRECTORY',str(rp))
        for e in reg['entries']:
            out=rp/e['artifact_space']
            cmd=[sys.executable,'-B',str(ROOT/'scripts/cp0_06b_materialize.py'),'--space',e['artifact_space'],'--source',e['source_units_path'],'--output',str(out),'--parent-id',e['parent_snapshot_id'],'--parent-hash',e['source_units_sha256'],'--parent-manifest-hash',e['parent_manifest_sha256'],'--parent-source-inventory-hash',e['parent_source_inventory_sha256'],'--parent-lineage-hash',e['parent_lineage_manifest_sha256'],'--parent-exclusion-hash',e['parent_exclusion_ledger_sha256'],'--policy',str(POLICY)]
            run_materializer(cmd)
    ia=inventory_tree(rev/'run_a'); ib=inventory_tree(rev/'run_b')
    if ia!=ib: raise CP0Error('BLOCKED_NONDETERMINISTIC_LAYER2_REPLAY','initial run inventories differ')
    for run in ['run_a','run_b']:
        for space in ['rgbn','hqan','rgbc']: finalize_space_after_replay(rev/run/space,space)
    ia=inventory_tree(rev/'run_a'); ib=inventory_tree(rev/'run_b')
    if ia!=ib: raise CP0Error('BLOCKED_NONDETERMINISTIC_LAYER2_REPLAY','final run inventories differ')
    comp=rev/'comparison'; comp.mkdir()
    write_json(comp/'RUN_A_FILE_INVENTORY.json',ia); write_json(comp/'RUN_B_FILE_INVENTORY.json',ib)
    write_json(comp/'DETERMINISTIC_REPLAY_COMPARISON.json',{'status':'PASS','exact_file_inventory_equality':True,'file_count':len(ia),'implementation_bundle_sha256':impl_expected})
    verify_protected_inputs(reg)
    write_json(c/'POST_EXECUTION_PROTECTED_INPUT_INVENTORY.json',reg)
    def hashes(space):
        with (rev/'run_a'/space/'canonical_documents.jsonl').open('r',encoding='utf-8') as f: return {json.loads(x)['document_payload_sha256'] for x in f}
    rgbn_h=hashes('rgbn'); rgbc_h=hashes('rgbc'); hqan_h=hashes('hqan')
    rgbc_occ={json.loads(x)['layer1_occurrence_key'] for x in (rev/'run_a'/'rgbc'/'source_occurrence_ledger.jsonl').open('r',encoding='utf-8')}
    crossing=[]
    with (rev/'run_a'/'rgbn'/'source_occurrence_ledger.jsonl').open('r',encoding='utf-8') as f:
        for line in f:
            k=json.loads(line)['layer1_occurrence_key']
            if k in rgbc_occ: crossing.append(k)
    if crossing: raise CP0Error('BLOCKED_CROSS_ARTIFACT_MERGE',f'same upstream occurrence crosses rgbn/rgbc: {len(crossing)}')
    overlap={'rgbn_rgbc_exact_payload_overlap_count':len(rgbn_h & rgbc_h),'rgbn_hqan_exact_payload_overlap_count':len(rgbn_h & hqan_h),'rgbc_hqan_exact_payload_overlap_count':len(rgbc_h & hqan_h),'same_upstream_occurrence_crossing_count':0,'action':'DIAGNOSTIC_ONLY_NO_MERGE','status':'PASS'}
    write_json(comp/'CROSS_SPACE_EXACT_OVERLAP_REPORT.json',overlap)
    write_json(comp/'NATURAL_CONTROLLED_ZERO_CROSSING_REPORT.json',{'status':'PASS','same_upstream_occurrence_crossing_count':0})
    write_json(comp/'CROSS_ARTIFACT_IDENTITY_CONFLICT_REPORT.json',{'status':'PASS','identity_conflict_count':0,'exact_content_overlap_is_diagnostic_only':True})
    finalize(project,rev)


def deterministic_zip(src:Path,dst:Path):
    with zipfile.ZipFile(dst,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in sorted(src.rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc':
                info=zipfile.ZipInfo(p.relative_to(src).as_posix(),(1980,1,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; info.external_attr=0o644<<16; z.writestr(info,p.read_bytes())


def copy_tree_clean(src:Path,dst:Path):
    shutil.copytree(src,dst,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))


def create_package_controls(rtc:Path):
    substantive=inventory_tree(rtc)
    write_json(rtc/'PACKAGE_MANIFEST.json',{'package_schema':'cp0_06b_return_to_chat_v1','files':substantive})
    sidecar(rtc/'PACKAGE_MANIFEST.json')
    sums_entries=inventory_tree(rtc)
    sums=''.join(f"{x['sha256']}  {x['path']}\n" for x in sums_entries if x['path'] not in {'SHA256SUMS.txt','SHA256SUMS.txt.sha256'})
    (rtc/'SHA256SUMS.txt').write_text(sums,encoding='ascii',newline='\n'); sidecar(rtc/'SHA256SUMS.txt')


def finalize(project:Path,rev:Path):
    rtc=rev/'return_to_chat'; rtc.mkdir()
    (rtc/'README_START_HERE.md').write_text('# CP0-06B Return-to-Chat Review Package\n\nThis package reports a TECHNICAL_PASS_CANDIDATE only. It does not approve or freeze CP0-06 and does not authorize chunking. Full authoritative Layer-2 corpora remain in the local run directories.\n',encoding='utf-8',newline='\n')
    copy_tree_clean(rev/'control',rtc/'control'); copy_tree_clean(rev/'comparison',rtc/'comparison')
    for run in ['run_a','run_b']:
        for space in ['rgbn','hqan','rgbc']:
            src=rev/run/space; dst=rtc/run/space; dst.mkdir(parents=True)
            for f in src.iterdir():
                if f.name.startswith('canonical_documents') or f.name.startswith('source_occurrence_ledger') or f.name.startswith('document_lineage_ledger'): continue
                if f.is_file(): shutil.copy2(f,dst/f.name)
    impl=rtc/'implementation'; impl.mkdir()
    copy_tree_clean(ROOT/'scripts',impl/'scripts'); copy_tree_clean(ROOT/'tests',impl/'tests'); copy_tree_clean(ROOT/'config',impl/'config'); copy_tree_clean(ROOT/'schemas',impl/'schemas'); copy_tree_clean(ROOT/'docs',impl/'docs')
    shutil.copy2(ROOT/'IMPLEMENTATION_BUNDLE_MANIFEST.json',impl/'IMPLEMENTATION_BUNDLE_MANIFEST.json')
    status={'status':'TECHNICAL_PASS_CANDIDATE','execution_revision':rev.name,'hard_stops':[],'warnings':[],'approval_authority':'user_after_return_to_chat_review','downstream_authorization':False}
    write_json(rtc/'TECHNICAL_STATUS.json',status)
    write_json(rtc/'WARNING_DEVIATION_HARD_STOP_LEDGER.json',{'warnings':[],'deviations':[],'hard_stops':[],'status':'PASS'})
    (rtc/'TECHNICAL_EXECUTION_REPORT.md').write_text(f'# CP0-06B Technical Execution Report\n\n- Execution revision: `{rev.name}`\n- Technical status: `TECHNICAL_PASS_CANDIDATE`\n- Clean materializations: 2\n- Exact replay comparison: PASS\n- Artifact spaces: rgbn, hqan, rgbc\n- Approval/freeze authority: not granted to Codex\n- Downstream chunking: blocked pending Chat review and explicit user confirmation\n',encoding='utf-8',newline='\n')
    create_package_controls(rtc)
    out=rev/f'CP0-06B_{rev.name}_Return_To_Chat.zip'; deterministic_zip(rtc,out); sidecar(out)
    write_json(rev/'TECHNICAL_EXECUTION_STATUS.json',{'status':'TECHNICAL_PASS_CANDIDATE','return_zip':str(out),'return_zip_sha256':sha256_file(out)})
    print(json.dumps({'status':'TECHNICAL_PASS_CANDIDATE','return_zip':str(out),'sha256':sha256_file(out)},sort_keys=True))


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('mode',choices=['discover','preflight','execute']); ap.add_argument('--project-root',type=Path,required=True); ap.add_argument('--revision',type=Path); a=ap.parse_args()
    rev=a.revision or next_rev(a.project_root)
    try:
        {'discover':discover,'preflight':preflight,'execute':execute}[a.mode](a.project_root,rev)
    except CP0Error as e:
        rev.mkdir(parents=True,exist_ok=True)
        write_json(rev/'BLOCKED_STATUS.json',{'status':'BLOCKED','hard_stops':[{'code':e.code,'message':e.message}],'traceback':traceback.format_exc()})
        print(json.dumps({'status':'BLOCKED','code':e.code,'message':e.message,'revision':str(rev)},sort_keys=True)); sys.exit(2)
    except Exception as e:
        rev.mkdir(parents=True,exist_ok=True)
        write_json(rev/'BLOCKED_STATUS.json',{'status':'BLOCKED','hard_stops':[{'code':'BLOCKED_UNHANDLED_EXECUTION_ERROR','message':str(e)}],'traceback':traceback.format_exc()})
        print(json.dumps({'status':'BLOCKED','code':'BLOCKED_UNHANDLED_EXECUTION_ERROR','message':str(e),'revision':str(rev)},sort_keys=True)); sys.exit(3)
if __name__=='__main__': main()
