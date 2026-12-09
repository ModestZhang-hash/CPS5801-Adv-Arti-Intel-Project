"""Seal all six cluster archives and the partial report; do not claim N=20 completion."""
import hashlib
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;PROJECT=HERE.parents[2]
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_batch_03_20/r001-f1'))
import batch as b
b.protect_check()
out=b.OUT;report=out/'interruption_report'
summary=b.read(report/'SUMMARY.json')
assert summary['N_locked']==6 and summary['N_execution_complete']==5 and not summary['execution_PASS_for_whole_batch']
assert not b.root(7).exists()
assert b.read(b.BATCH/'network_worker_r001f1/STOPPED.json')['stop_marker']
assert b.read(b.BATCH/'network_worker_r001f1/STOPPED.json')['completion_attempts']==summary['provider_attempts_batch']
qa={'validation':'passed','package':'passed','verification':'structural_only','reason':'Portable builder reported no compatible installed Chromium headless-shell. No browser installed and no visual QA claimed.','report_payload_matches_artifact':True}
with (report/'REPORT_DELIVERY_QA.json').open('x',encoding='utf-8') as f:json.dump(qa,f,indent=2)
stage=out/'return_payload';stage.mkdir(exist_ok=False)
shutil.copytree(report,stage/'report')
index=[]
for n in range(1,7):
    if n==1:archive=PROJECT/'output/natural_rgb_first_formal_cluster/r003/Natural_Only_RGB_First_Formal_Cluster_Resume_r003_Return_To_Chat.zip'
    elif n==2:archive=PROJECT/'output/natural_rgb_second_formal_cluster/r001/Natural_Only_RGB_Second_Formal_Cluster_r001_Return_To_Chat.zip'
    else:archive=out/'clusters'/f'q{n:03d}'/f'Natural_Only_RGB_Cluster_{n:03d}_Return_To_Chat.zip'
    expected=archive.with_suffix('.zip.sha256').read_text().split()[0];assert b.digest(archive)==expected
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            sha,name=line.split('  ',1);assert hashlib.sha256(z.read(name)).hexdigest()==sha
    dest=stage/'clusters'/f'q{n:03d}';dest.mkdir(parents=True)
    shutil.copyfile(archive,dest/archive.name);shutil.copyfile(archive.with_suffix('.zip.sha256'),dest/(archive.name+'.sha256'))
    if n>=3:shutil.copyfile(archive.parent/'CLUSTER_CROSSCHECK.json',dest/'CLUSTER_CROSSCHECK.json')
    index.append({'ordinal':n,'archive':(dest/archive.name).relative_to(stage).as_posix(),'sha256':expected,'execution_complete':n<6})
for p in b.BATCH.iterdir():
    if p.name=='clusters':continue
    dest=stage/'batch_control'/p.name;dest.parent.mkdir(exist_ok=True)
    if p.is_file():shutil.copyfile(p,dest)
    else:shutil.copytree(p,dest)
for rev in ['r001','r001-f1']:
    shutil.copytree(PROJECT/'implementation/natural_rgb_batch_03_20'/rev,stage/'implementation'/rev,ignore=shutil.ignore_patterns('__pycache__'))
shutil.copytree(HERE,stage/'reporting_implementation',ignore=shutil.ignore_patterns('__pycache__'))
(stage/'CLUSTER_INDEX.json').write_text(json.dumps(index,indent=2),encoding='utf-8')
(stage/'README_START_HERE.md').write_text('''# Natural-only RGB batch 3–20: interrupted return

This batch did not reach 20. N_locked=6, N_execution_complete=5. New q003/q004/q005 completed; q006 failed its first generator after two semantic-rule violations. q007–q020 were not selected. No experimental calls remain running; all attempts were settled and unused reservations released.

Read report/report.html, report/SUMMARY.json and report/FAILURE_DIAGNOSIS.json. report/CLUSTER_METRICS.csv includes the failed cluster. report/restricted/ADJUDICATION_QUEUE.json contains five pending human reviews, not completed labels. No null has been converted to a negative.

clusters/ contains byte-identical first/second accepted archives and the new completed/failed archives. CLUSTER_INDEX.json identifies all six. batch_control/ retains authorization, amendment source binding, original interruption, successful audit repair, per-stage logs and network worker stop records. implementation/ preserves original r001 plus r001-f1 audit repair. No completed question was repeated.

The failing q006 output had insufficient_evidence=true and empty final_answer, but nonempty cited_evidence_ids in both attempts, contrary to frozen CP0-13. The existing per-call attempt ceiling prohibits automatic third dispatch or result cleaning. Automatic inter-question approval does not change frozen validity/retry rules. This is a genuine protocol-output stop, not a Codex quota stop.

Next: review the failure and explicitly govern any continuation or protocol amendment. Do not call this whole-batch PASS, N=20 checkpoint, or pre-pilot completion. The human annotation burden and reliability remain unmeasured. The 20-question report generator is included as unexecuted future tooling; only the interruption report was produced.

Portable HTML passed canonical payload/structural verification; browser visual QA was unavailable and is not claimed (see REPORT_DELIVERY_QA.json).
''',encoding='utf-8')
secret=os.environ.get('OPENROUTER_API_KEY','')
for p in stage.rglob('*'):
    if p.is_file() and p.suffix not in ['.zip','.sqlite3']:
        data=p.read_bytes()
        if secret and secret.encode() in data:raise ValueError('secret found; refusing package')
files=sorted(p for p in stage.rglob('*') if p.is_file())
(stage/'SHA256SUMS.txt').write_text(''.join(b.digest(p)+'  '+p.relative_to(stage).as_posix()+'\n' for p in files),encoding='utf-8')
sys.path.insert(0,str(PROJECT/'implementation/natural_rgb_first_formal_cluster/r002'))
from continuation_gate import deterministic_zip_bytes
data,names=deterministic_zip_bytes(stage);replay,replay_names=deterministic_zip_bytes(stage)
assert data==replay and names==replay_names
archive=out/'Natural_Only_RGB_Batch_03_20_INTERRUPTED_At_Q006_Return_To_Chat.zip'
with archive.open('xb') as f:f.write(data)
sha=hashlib.sha256(data).hexdigest()
archive.with_suffix('.zip.sha256').write_text(sha+'  '+archive.name+'\n',encoding='utf-8')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    inventory={name:h for h,name in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines())}
    assert set(z.namelist())==set(inventory)|{'SHA256SUMS.txt'}
    for name,h in inventory.items():assert hashlib.sha256(z.read(name)).hexdigest()==h
b.protect_check()
result={'passed':True,'scope':'integrity, settlement and honest interrupted-state reporting; batch target not completed','archive':str(archive),'sha256':sha,'members':len(names),'bytes':len(data),'deterministic_builds':2,'nested_cluster_archives_verified':6,'protected_sources_unchanged':True,'N_locked':6,'N_complete':5,'all_costs_settled':True,'outstanding_reservations_usd':'0','q007_selected':False,'whole_batch_execution_pass':False}
with (out/'INTERRUPTED_RETURN_VERIFICATION.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
print(json.dumps(result))
