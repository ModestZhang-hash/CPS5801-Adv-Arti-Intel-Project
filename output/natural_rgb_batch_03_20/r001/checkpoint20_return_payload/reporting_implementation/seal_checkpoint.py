"""Seal the terminal N20 checkpoint with all original cluster archives intact."""
import hashlib, json, os, shutil, sys, zipfile
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;PROJECT=HERE.parents[2]
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_batch_03_20/r001-f3'))
import batch as b
b.protect_check();out=b.OUT;report=out/'checkpoint20_report';summary=b.read(report/'SUMMARY.json')
assert summary['N_locked']==20 and summary['batch_progression_and_sealing_pass']
worker=b.read(b.BATCH/'network_worker_r001f3/STOPPED.json')
assert worker['stop_marker'] and worker['completion_attempts']==summary['provider_attempts_batch']
assert not (b.BATCH/'clusters/q021').exists()
stage=out/'checkpoint20_return_payload';stage.mkdir(exist_ok=False)
shutil.copytree(report,stage/'report');index=[]
for n in range(1,21):
    if n==1:archive=PROJECT/'output/natural_rgb_first_formal_cluster/r003/Natural_Only_RGB_First_Formal_Cluster_Resume_r003_Return_To_Chat.zip';ex=b.FIRST/'r003'
    elif n==2:archive=PROJECT/'output/natural_rgb_second_formal_cluster/r001/Natural_Only_RGB_Second_Formal_Cluster_r001_Return_To_Chat.zip';ex=b.SECOND
    else:archive=out/'clusters'/f'q{n:03d}'/f'Natural_Only_RGB_Cluster_{n:03d}_Return_To_Chat.zip';ex=b.root(n)
    expected=archive.with_suffix('.zip.sha256').read_text().split()[0];assert b.digest(archive)==expected
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            sha,name=line.split('  ',1);assert hashlib.sha256(z.read(name)).hexdigest()==sha
    dest=stage/'clusters'/f'q{n:03d}';dest.mkdir(parents=True)
    shutil.copyfile(archive,dest/archive.name);shutil.copyfile(archive.with_suffix('.zip.sha256'),dest/(archive.name+'.sha256'))
    if n>=3:shutil.copyfile(archive.parent/'CLUSTER_CROSSCHECK.json',dest/'CLUSTER_CROSSCHECK.json')
    st=b.read(ex/'EXECUTION_STATUS.json')
    index.append({'ordinal':n,'question_id':st['question_id'],'archive':(dest/archive.name).relative_to(stage).as_posix(),'sha256':expected,'execution_complete':st['formal_cluster_execution_complete'],'terminal_status':st['terminal_status']})
for p in b.BATCH.iterdir():
    if p.name=='clusters':continue
    dest=stage/'batch_control'/p.name;dest.parent.mkdir(exist_ok=True)
    if p.is_file():shutil.copyfile(p,dest)
    else:shutil.copytree(p,dest)
for rev in ['r001','r001-f1','r001-f2','r001-f3']:shutil.copytree(PROJECT/'implementation/natural_rgb_batch_03_20'/rev,stage/'implementation'/rev,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copytree(HERE,stage/'reporting_implementation',ignore=shutil.ignore_patterns('__pycache__'))
shutil.copyfile(b.LEDGER,stage/'FINAL_BUDGET_LEDGER.jsonl')
prior=out/'Natural_Only_RGB_Batch_03_20_INTERRUPTED_At_Q006_Return_To_Chat.zip'
(stage/'prior_return').mkdir();shutil.copyfile(prior,stage/'prior_return'/prior.name)
prior16=out/'Natural_Only_RGB_Batch_03_20_External_Key_Limit_Q016_Return_To_Chat.zip'
shutil.copyfile(prior16,stage/'prior_return'/prior16.name)
(stage/'CLUSTER_INDEX.json').write_text(json.dumps(index,indent=2),encoding='utf-8')
shutil.copyfile(report/'README_START_HERE.md',stage/'README_START_HERE.md')
secret=os.environ.get('OPENROUTER_API_KEY','')
for p in stage.rglob('*'):
    if p.is_file() and p.suffix not in ['.zip','.sqlite3']:
        if secret and secret.encode() in p.read_bytes():raise ValueError('secret found; refusing package')
files=sorted(p for p in stage.rglob('*') if p.is_file())
(stage/'SHA256SUMS.txt').write_text(''.join(b.digest(p)+'  '+p.relative_to(stage).as_posix()+'\n' for p in files),encoding='utf-8')
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_first_formal_cluster/r002'))
from continuation_gate import deterministic_zip_bytes
data,names=deterministic_zip_bytes(stage);replay,replay_names=deterministic_zip_bytes(stage)
assert data==replay and names==replay_names
archive=out/'Natural_Only_RGB_Batch_03_20_N20_Checkpoint_Return_To_Chat.zip'
with archive.open('xb') as f:f.write(data)
sha=hashlib.sha256(data).hexdigest();archive.with_suffix('.zip.sha256').write_text(sha+'  '+archive.name+'\n',encoding='utf-8')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    inventory={name:h for h,name in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines())}
    assert set(z.namelist())==set(inventory)|{'SHA256SUMS.txt'}
    for name,h in inventory.items():assert hashlib.sha256(z.read(name)).hexdigest()==h
b.protect_check()
result={'passed':True,'scope':'authorized progression to N_locked=20, settlement, archive integrity, honest complete/failed/pending reporting','archive':str(archive),'sha256':sha,'members':len(names),'bytes':len(data),'deterministic_builds':2,'nested_cluster_archives_verified':20,'protected_sources_unchanged':True,'prior_interrupted_return_preserved':True,'N_locked':20,'N_execution_complete':summary['N_execution_complete'],'N_execution_failed':summary['N_execution_failed'],'all_attempts_booked':True,'all_provider_billing_confirmed':False,'unverified_attempt_count':summary['unverified_attempt_count'],'outstanding_reservations_usd':'0','question_21_selected':False,'all_20_clusters_execution_success':summary['all_20_clusters_execution_success'],'checkpoint_decision':'PAUSE_FOR_PROTOCOL_REVIEW'}
with (out/'N20_RETURN_VERIFICATION.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
print(json.dumps(result))
