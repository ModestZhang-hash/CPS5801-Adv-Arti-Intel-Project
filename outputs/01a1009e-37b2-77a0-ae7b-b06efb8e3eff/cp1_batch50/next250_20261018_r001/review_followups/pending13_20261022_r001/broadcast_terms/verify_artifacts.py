from pathlib import Path
import json,hashlib,datetime
r=Path(__file__).resolve().parent
findings=json.loads((r/'FINDINGS.json').read_text(encoding='utf-8'))
errors=[]
for x in findings['findings']:
    for s in x.get('direct_primary_sources',[])+x.get('access_failures',[]):
        for pfield,hfield in [('response_path','response_sha256'),('text_path','text_sha256'),('access_record_path','access_record_sha256')]:
            if pfield in s:
                p=r/s[pfield].split('/broadcast_terms/',1)[1]
                if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=s[hfield]:errors.append(str(p))
records=list((r/'tool_records').glob('*.json'))
for p in records:
    v=json.loads(p.read_text(encoding='utf-8'))
    if not all(k in v for k in ['access_utc','request','response']):errors.append(str(p))
assert len(findings['findings'])==3
assert len(records)==10
assert not errors,errors
manifest={'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'All worker files except this self-manifest; hashes bind captured evidence, do not imply source facts or human approval.','files':[]}
for p in sorted(r.rglob('*')):
    if p.is_file() and p.name!='MANIFEST.json':
        manifest['files'].append({'path':p.relative_to(r).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(r/'MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'findings':len(findings['findings']),'web_tool_records':len(records),'manifest_files':len(manifest['files']),'errors':errors,'manifest_sha256':hashlib.sha256((r/'MANIFEST.json').read_bytes()).hexdigest()},ensure_ascii=False))

