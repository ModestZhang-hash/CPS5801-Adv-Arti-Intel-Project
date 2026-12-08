"""Read-only source projection and append-only CP1 screening setup."""
import hashlib, json, unicodedata, csv
from collections import defaultdict, Counter
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
RAW = ROOT / 'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
PROTOCOL = ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md'
MANIFEST = ROOT / 'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/h1/manifests/rgb_raw_dataset_manifest.json'
def sha(b): return hashlib.sha256(b).hexdigest()
def norm(q): return ' '.join(unicodedata.normalize('NFKC',q).casefold().split())
def save(name,obj):
    p=OUT/name
    with p.open('x',encoding='utf-8',newline='\n') as f: json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def jsonl(name,rows):
    with (OUT/name).open('x',encoding='utf-8',newline='\n') as f:
        for row in rows:f.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n')
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    if (OUT/'activation.json').exists(): raise RuntimeError('Setup already frozen. Do not replace.')
    now=datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
    manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
    sources=[]; rows=[]
    for source in manifest['included_files']:
        filename=Path(source['local_raw_path']).name
        b=(RAW/filename).read_bytes()
        assert sha(b)==source['sha256']
        lines=b.splitlines(keepends=True)
        assert len(lines)==source['record_count']
        sources.append({'filename':filename,'records':len(lines),'sha256':sha(b),'bytes':len(b),'path':str(RAW/filename),'official_url':source['authoritative_source']})
        seen=set()
        for pos,line in enumerate(lines,1):
            r=json.loads(line)
            sid=f"rgb:{Path(filename).stem}:{r['id']}"
            assert sid not in seen;seen.add(sid)
            # Only the allowed projection leaves the source parser. No answer/evidence fields.
            rows.append({'source_id':sid,'source_file':filename,'raw_id':str(r['id']),'raw_position':pos,'raw_line_sha256_including_delimiter':sha(line),'raw_file_sha256':sha(b),'original_query':r['query'],'normalized_query':norm(r['query'])})
    assert len(rows)==500 and len({r['source_id'] for r in rows})==500
    inputs=[PROTOCOL,MANIFEST,ROOT/'email/reply_to_Joe_update5.md',ROOT/'email/Screenshot 2026-10-01 092426.png',ROOT/'outputs/rgb30_report_20260905/report_data.json']
    prior={}; reserved={'rgb:en_fact:0'}; evidence=[]
    for name in ['natural_rgb_first_formal_cluster','natural_rgb_second_formal_cluster','natural_rgb_batch_03_20','natural_rgb_batch_21_30']:
        directory=ROOT/'execution'/name
        for p in sorted(directory.rglob('QUESTION_RECORD_PUBLIC.json')):
            if 'tests' in p.parts:continue
            obj=json.loads(p.read_text(encoding='utf-8-sig'))
            sid=obj.get('question_id')
            if sid and sid.startswith('rgb:'):
                prior[sid]={'source_id':sid,'query':obj.get('question_text',obj.get('question','')),'public_record':str(p.relative_to(ROOT)),'sha256':sha(p.read_bytes())}
                inputs.append(p)
        for p in sorted(directory.rglob('SELECTION_MANIFEST.json')):
            if 'tests' in p.parts:continue
            obj=json.loads(p.read_text(encoding='utf-8-sig'))
            reserved.update(obj.get('reserved_exclusion_ids',[]))
            inputs.append(p)
    assert len(prior)==30,len(prior)
    source_by_id={r['source_id']:r for r in rows}
    for sid,p in prior.items():
        p['query']=source_by_id[sid]['original_query']
    groups=defaultdict(list)
    for r in rows:groups[r['normalized_query']].append(r['source_id'])
    duplicates=[]
    for q,ids in groups.items():
        ids.sort(key=lambda v:v.encode('utf-8'))
        if len(ids)>1:duplicates.append({'canonical_parent':ids[0],'parent_ids':ids,'relation':'NORMALIZED_QUERY_MATCH','status':'ATOMIC_SCOPE_REVIEW_REQUIRED'})
    selector='cp1_v25_batch50_processing_order_v1'
    queues={}
    for filename in ['en_fact.json','en_int.json','en_refine.json']:
        pool=[r for r in rows if r['source_file']==filename]
        queues[filename]=sorted(pool,key=lambda r:(sha((selector+'\0'+'5801'+'\0'+r['source_id']).encode()),r['source_id'].encode()))
    # Processing quotas reflect 100:100:300 source size. They do not constrain final eligibility/draw.
    order=[]
    for i in range(100):
        for filename,j in [('en_fact.json',i),('en_int.json',i),('en_refine.json',3*i),('en_refine.json',3*i+1),('en_refine.json',3*i+2)]:
            order.append(queues[filename][j]['source_id'])
    assert len(set(order))==500
    selected=order[:50]
    exclusion={'prior_executed':list(prior.values()),'reserved_ids':sorted(reserved),'reserved_source':'Existing accepted selection manifests; public identity only. No reserved truth/evidence copied.','known_additional_real_runs':'Nine historical reruns retain the same 30 pilot identities. CP0 real-fixture exclusion is rgb:en_fact:0.','semantic_family_check_status':'PENDING_COMPONENT_REVIEW','input_hashes':[{'path':str(p.relative_to(ROOT)),'sha256':sha(p.read_bytes())} for p in dict.fromkeys(inputs)]}
    save('exclusion_register.json',exclusion)
    save('activation.json',{'owner':'Joe (display name inferred from correspondence; human review entries remain blank)','authorization':'User explicit /goal authorization in chat 01a1009e-37b2-77a0-ae7b-b06efb8e3eff on 2026-10-03','previous_plan_chat':'01a0f25b-ce92-7bd1-9c2e-7623394842ef','protocol_path':str(PROTOCOL.relative_to(ROOT)),'protocol_sha256':sha(PROTOCOL.read_bytes()),'instructor_approval':{'path':'email/reply_to_Joe_update5.md','sha256':sha((ROOT/'email/reply_to_Joe_update5.md').read_bytes())},'second_annotator':{'name':'Dr. Omar Dib','confirmation':'email/Screenshot 2026-10-01 092426.png','sha256':sha((ROOT/'email/Screenshot 2026-10-01 092426.png').read_bytes()),'role':'Eight experimental questions, independent and blind after outputs. Not the 500-record screener.'},'T0_utc':now,'T0_frozen_before_batch_query_review':True,'scope':'Register 500 parents and assist processing first 50. Human primary-source review and PASS remain pending.','model_experiment_authorized':False,'selection_authorized_now':False,'original_protocol_unchanged':True})
    save('source_verification.json',{'timestamp_utc':now,'raw_manifest_sha256':sha(MANIFEST.read_bytes()),'files':sources,'total_records':500,'normalized_unique_queries':len(groups),'result':'PASS'})
    save('processing_order.json',{'frozen_utc':now,'selector_id':selector,'seed':5801,'formula':'SHA256(UTF8(selector_id) NUL UTF8(5801) NUL UTF8(source_id)); lowercase digest ascending; ID UTF8 tie break','interleave':'fact[i], int[i], refine[3i], refine[3i+1], refine[3i+2], for i=0..99','basis':'Source IDs and file sizes only; no answers, truth, difficulty, outputs, or FC used.','batch_count':50,'batch_source_counts':{'en_fact.json':10,'en_int.json':10,'en_refine.json':30},'all_500_in_order':order})
    save('exact_query_duplicate_groups.json',duplicates)
    for r in rows:
        r['processing_rank']=order.index(r['source_id'])+1
        r['batch']=1 if r['source_id'] in selected else None
        r['prior_id_overlap']=r['source_id'] in prior
        r['reserved_id_overlap']=r['source_id'] in reserved
        r['structural_status']='REGISTERED_PENDING_BATCH_REVIEW'
        r['screening_status']='PENDING_SCREEN'
    jsonl('parent_frame_500.jsonl',rows)
    for rank,sid in enumerate(selected,1):
        r=source_by_id[sid]
        print(f"{rank:02d} {sid} | {r['original_query']} | prior={r['prior_id_overlap']} reserved={r['reserved_id_overlap']}")
    print('Sources verified. Distinct normalized queries:',len(groups),'prior IDs:',len(prior),'reserved IDs:',sorted(reserved))
if __name__=='__main__':main()
