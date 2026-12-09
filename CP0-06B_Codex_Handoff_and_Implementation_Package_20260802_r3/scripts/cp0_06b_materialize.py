from __future__ import annotations
import argparse, hashlib, heapq, json, sqlite3, sys, traceback
from pathlib import Path
from cp0_06b_core import *
from cp0_06b_layer1_adapter import iter_adapted_records


def stream_array_hash(rows):
    h=hashlib.sha256(); h.update(b'['); first=True
    for obj in rows:
        if not first: h.update(b',')
        h.update(canonical_json_bytes(obj)); first=False
    h.update(b']'); return h.hexdigest()


def write_query_jsonl(path:Path,cursor,transform=lambda x:x):
    count=0
    with path.open('wb') as f:
        for row in cursor: f.write(canonical_json_bytes(transform(row))+b'\n'); count+=1
    return count


def line_count(path:Path)->int:
    with path.open('rb') as stream:
        return sum(1 for _ in stream)


def add_sample(store:dict[str,list],category:str,record:dict,authoritative_id:str,limit:int):
    score=sha256_bytes(authoritative_id.encode('utf-8'))
    arr=store.setdefault(category,[]); arr.append((score,record)); arr.sort(key=lambda x:x[0]); del arr[limit:]


def materialize(space:str,source:Path,source_inventory:Path,lineage_manifest:Path,registry_entry:dict,out:Path,parent_id:str,parent_hash:str,parent_manifest_hash:str,parent_source_inventory_hash:str,parent_lineage_hash:str,parent_exclusion_hash:str,policy:dict):
    out.mkdir(parents=True,exist_ok=False)
    db=sqlite3.connect(out/'_working.sqlite3')
    db.execute('pragma journal_mode=DELETE'); db.execute('pragma synchronous=FULL'); db.execute('pragma temp_store=FILE')
    db.execute('create table occ (occ_key text primary key, source_id text unique, disposition text, payload_hash text, payload blob, rec text, mapped_doc_id text, canonical_source_id text, group_size integer, is_canonical integer, final_disposition text)')
    db.execute('create index occ_payload on occ(payload_hash)'); db.execute('create index occ_source on occ(source_id)')
    db.execute('create table docs (document_id text primary key, payload_hash text, canonical_json text, lineage_json text, parent_count integer, title_normalized text)')
    total=0
    for rec in iter_adapted_records(space,source,source_inventory,lineage_manifest,registry_entry):
        total+=1; n=normalize_record(space,rec,parent_id,parent_hash); payload=n.pop('document_payload_bytes',None)
        db.execute('insert into occ(occ_key,source_id,disposition,payload_hash,payload,rec) values (?,?,?,?,?,?)',(n['layer1_occurrence_key'],n['source_id'],n['disposition'],n.get('document_payload_sha256'),payload,json.dumps(n,ensure_ascii=False,sort_keys=True,separators=(',',':'))))
        if total%10000==0: db.commit()
    db.commit()
    expected=policy['artifact_spaces'][space]['expected_records']
    if total!=expected: raise CP0Error('BLOCKED_SOURCE_COUNT_RECONCILIATION_FAILURE',f'{space}: {total} != {expected}')
    active=db.execute("select count(*) from occ where disposition='ACTIVE_PENDING_DEDUP'").fetchone()[0]
    excluded=db.execute("select count(*) from occ where disposition like 'EXCLUDED_%'").fetchone()[0]
    quarantined=db.execute("select count(*) from occ where disposition like 'QUARANTINED_%'").fetchone()[0]
    dg=out/'exact_duplicate_groups.jsonl'; dgf=dg.open('wb')
    group_count=0; non_singleton=0; max_group=0; collapsed=0
    groups=db.execute("select payload_hash,count(*) from occ where disposition='ACTIVE_PENDING_DEDUP' group by payload_hash order by payload_hash")
    for ph,count in groups:
        rows=db.execute("select occ_key,source_id,payload,rec from occ where payload_hash=? order by occ_key",(ph,)).fetchall()
        if any(r[2]!=rows[0][2] for r in rows): raise CP0Error('BLOCKED_EXACT_DEDUP_HASH_COLLISION_OR_IMPLEMENTATION_FAILURE',ph)
        group_count+=1; max_group=max(max_group,count)
        if count>1: non_singleton+=1; collapsed+=count-1
        canon_occ,canon_sid=rows[0][0],rows[0][1]; doc_id=f'doc-{space}-{ph}'; parent_sids=sorted({r[1] for r in rows})
        if len(parent_sids)!=count: raise CP0Error('BLOCKED_LINEAGE_RECONCILIATION_FAILURE',f'duplicate source_id in {ph}')
        lin_obj={'artifact_space':space,'document_id':doc_id,'identifier_schema':'cp0_06a_06_v1','canonical_parent_source_id':canon_sid,'parent_source_ids':parent_sids}
        lin_hash=sha256_bytes(canonical_json_bytes(lin_obj))
        cn=json.loads(rows[0][3]); cn['document_id']=doc_id; cn['mapped_document_id']=doc_id; cn['exact_duplicate_group_size']=count; cn['canonical_parent_source_id']=canon_sid; cn['is_canonical_parent']=True
        canonical={k:v for k,v in cn.items() if k in {'artifact_space','document_id','document_payload_schema','document_payload_sha256','title_presence','title_normalized','title_text_sha256','body_normalized','sentences_normalized','body_text_sha256'}}
        lineage={'artifact_space':space,'document_id':doc_id,'document_lineage_sha256':lin_hash,'canonical_parent_source_id':canon_sid,'parent_source_ids':parent_sids,'parent_source_count':count}
        db.execute('insert into docs values (?,?,?,?,?,?)',(doc_id,ph,json.dumps(canonical,ensure_ascii=False,sort_keys=True,separators=(',',':')),json.dumps(lineage,ensure_ascii=False,sort_keys=True,separators=(',',':')),count,canonical.get('title_normalized')))
        disp0='RETAINED_AS_SINGLETON_CANONICAL' if count==1 else 'RETAINED_AS_GROUP_CANONICAL'
        for i,r in enumerate(rows):
            db.execute('update occ set mapped_doc_id=?,canonical_source_id=?,group_size=?,is_canonical=?,final_disposition=? where occ_key=?',(doc_id,canon_sid,count,1 if i==0 else 0,disp0 if i==0 else 'COLLAPSED_TO_CANONICAL',r[0]))
        if count>1: dgf.write(canonical_json_bytes({'document_payload_sha256':ph,'canonical_parent_occurrence_key':canon_occ,'group_size':count,'parent_occurrence_keys':[r[0] for r in rows]})+b'\n')
        if group_count%5000==0: db.commit()
    dgf.close(); db.commit()
    canonical_path=out/'canonical_documents.jsonl'; lineage_path=out/'document_lineage_ledger.jsonl'; occurrence_path=out/'source_occurrence_ledger.jsonl'
    canonical_count=write_query_jsonl(canonical_path,db.execute('select canonical_json from docs order by document_id'),lambda r:json.loads(r[0]))
    lineage_count=write_query_jsonl(lineage_path,db.execute('select lineage_json from docs order by document_id'),lambda r:json.loads(r[0]))
    def occ_transform(r):
        x=json.loads(r[0]); x['mapped_document_id']=r[1]; x['canonical_parent_source_id']=r[2]; x['exact_duplicate_group_size']=r[3] or 0; x['is_canonical_parent']=bool(r[4]); x['disposition']=r[5] or x['disposition']; return x
    occurrence_count=write_query_jsonl(occurrence_path,db.execute('select rec,mapped_doc_id,canonical_source_id,group_size,is_canonical,final_disposition from occ order by source_id'),occ_transform)
    content_hash=stream_array_hash(({'document_id':r[0],'document_payload_sha256':r[1]} for r in db.execute('select document_id,payload_hash from docs order by document_id')))
    lineage_hash=stream_array_hash(({'document_id':r[0],'document_lineage_sha256':json.loads(r[1])['document_lineage_sha256']} for r in db.execute('select document_id,lineage_json from docs order by document_id')))
    ident={'processed_identity_schema':'processed_corpus_identity_v1','artifact_space':space,'parent_snapshot_id':parent_id,'parent_snapshot_content_sha256':parent_hash,'normalization_policy_version':'cp0_06a_02_v1','exclusion_policy_version':'cp0_06a_03_v1','deduplication_policy_version':'cp0_06a_04_v1','near_duplicate_policy_version':'cp0_06a_05_v1','identifier_policy_version':'cp0_06a_06_v1','active_document_count':canonical_count,'processed_corpus_content_sha256':content_hash,'processed_corpus_lineage_sha256':lineage_hash}
    identity_hash=sha256_bytes(canonical_json_bytes(ident)); pcid=f'pc-{space}-{identity_hash}'
    parent_total=sum(r[0] for r in db.execute('select parent_count from docs'))
    rec_report={'source_occurrence_count':total,'active_input_occurrence_count':active,'excluded_source_count':excluded,'quarantined_source_count':quarantined,'canonical_document_count':canonical_count,'collapsed_noncanonical_occurrence_count':collapsed,'document_lineage_total_parent_count':parent_total,'status':'PASS'}
    if active!=canonical_count+collapsed or parent_total!=active or occurrence_count!=total or lineage_count!=canonical_count:
        raise CP0Error('BLOCKED_PROCESSED_MANIFEST_RECONCILIATION_FAILURE',space)
    write_json(out/'reconciliation_report.json',rec_report)
    write_json(out/'exact_duplicate_report.json',{'singleton_group_count':group_count-non_singleton,'non_singleton_group_count':non_singleton,'maximum_group_size':max_group,'collapsed_occurrence_count':collapsed,'hash_candidate_group_count':non_singleton,'bytewise_verified_group_count':non_singleton,'collision_count':0,'group_membership_file':'exact_duplicate_groups.jsonl'})
    same_title_count=0
    if space=='hqan':
        st=out/'same_title_different_body.jsonl'
        with st.open('wb') as f:
            for title,c in db.execute("select title_normalized,count(distinct payload_hash) from docs group by title_normalized having count(distinct payload_hash)>1 order by title_normalized"):
                hs=[r[0] for r in db.execute('select payload_hash from docs where title_normalized=? order by payload_hash',(title,))]
                f.write(canonical_json_bytes({'diagnostic':'SAME_TITLE_DIFFERENT_BODY','title_normalized':title,'document_payload_sha256_values':hs})+b'\n'); same_title_count+=1
    write_json(out/'near_duplicate_policy_report.json',{'policy_version':'cp0_06a_05_v1','automatic_merge_count':0,'automatic_exclusion_count':0,'ranking_adjustment_count':0,'sampling_adjustment_count':0,'identity_change_count':0,'global_pair_enumeration_status':'NOT_EXECUTED_BY_POLICY','retrieval_local_diagnostic_status':'DEFERRED_UNTIL_TOP_M_EXISTS','same_title_different_body_group_count':same_title_count,'claim_of_no_near_duplicates':False})
    # Bounded deterministic samples for review only.
    limit=int(policy['bounded_samples']['per_disposition']); samples={}
    for r in db.execute('select rec,mapped_doc_id,canonical_source_id,group_size,is_canonical,final_disposition from occ'):
        x=occ_transform(r); cat=x['disposition']; visible={k:x.get(k) for k in ['artifact_space','source_id','layer1_occurrence_key','disposition','mapped_document_id','canonical_parent_source_id','exact_duplicate_group_size','title_presence','title_normalized','body_normalized','sentences_normalized']}
        add_sample(samples,cat,visible,x['source_id'],limit)
    canonical_samples=[]
    for r in db.execute('select canonical_json from docs'):
        x=json.loads(r[0]); canonical_samples.append((sha256_bytes(x['document_id'].encode()),x))
    canonical_samples=sorted(canonical_samples,key=lambda x:x[0])[:int(policy['bounded_samples']['canonical_documents'])]
    write_json(out/'bounded_audit_samples.json',{'selection_policy':'lowest_sha256_of_authoritative_id','occurrence_samples':{k:[r for _,r in v] for k,v in sorted(samples.items())},'canonical_document_samples':[r for _,r in canonical_samples]})
    write_json(out/'warning_deviation_ledger.json',{'warnings':[],'deviations':[],'hard_stops':[],'status':'PASS'})
    write_json(out/'technical_validation_report.json',{'normalization_policy':'PASS','exact_dedup_byte_verification':'PASS','identifier_collision_status':'PASS','lineage_reconciliation_status':'PASS','near_duplicate_no_action_status':'PASS','passage_id_count':0,'generator_visible_internal_ids':'PROHIBITED_NOT_GENERATED','deterministic_replay_status':'PENDING_CROSS_RUN_COMPARISON','technical_gate_status':'RUN_COMPLETE_PENDING_COMPARISON'})
    db.close(); (out/'_working.sqlite3').unlink()
    arts=[]
    for p in sorted(out.iterdir()):
        if p.is_file() and not p.name.startswith('processed_manifest__') and not p.name.endswith('.sha256'):
            arts.append({'logical_role':p.stem,'relative_name':p.name,'byte_count':p.stat().st_size,'file_sha256':sha256_file(p),'record_count':line_count(p) if p.suffix=='.jsonl' else None})
    manifest={'manifest_metadata':{'manifest_schema':'processed_corpus_manifest_v1','manifest_policy_version':'cp0_06a_07_v1','artifact_space':space,'change_classification':'CORPUS_IDENTITY_REVISION','corpus_revision_label':'c001','manifest_revision_label':'m001','supersedes_manifest_sha256':None},'identity':ident|{'processed_corpus_identity_sha256':identity_hash,'processed_corpus_id':pcid},'parent_artifacts':{'parent_snapshot_manifest_sha256':parent_manifest_hash,'parent_source_inventory_sha256':parent_source_inventory_hash,'parent_lineage_manifest_sha256':parent_lineage_hash,'parent_exclusion_ledger_sha256':parent_exclusion_hash},'counts_and_reconciliation':rec_report,'artifact_registry':{'registry_schema':'processed_artifact_registry_v1','artifacts':arts},'technical_validation':{'deterministic_replay_status':'PENDING_CROSS_RUN_COMPARISON','collision_check_status':'PASS','technical_gate_status':'RUN_COMPLETE_PENDING_COMPARISON'}}
    assert_manifest_no_self_reference(manifest)
    mp=out/f'processed_manifest__{space}.json'; write_json(mp,manifest)
    for p in list(out.iterdir()):
        if p.is_file() and not p.name.endswith('.sha256'): sidecar(p)
    return {'space':space,'processed_corpus_id':pcid,'manifest_sha256':sha256_file(mp),'counts':rec_report}


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--space',required=True); ap.add_argument('--source',type=Path,required=True); ap.add_argument('--source-inventory',type=Path,required=True); ap.add_argument('--lineage-manifest',type=Path,required=True); ap.add_argument('--registry',type=Path,required=True); ap.add_argument('--output',type=Path,required=True); ap.add_argument('--parent-id',required=True); ap.add_argument('--parent-hash',required=True); ap.add_argument('--parent-manifest-hash',required=True); ap.add_argument('--parent-source-inventory-hash',required=True); ap.add_argument('--parent-lineage-hash',required=True); ap.add_argument('--parent-exclusion-hash',required=True); ap.add_argument('--policy',type=Path,required=True); a=ap.parse_args()
    try:
        policy=json.loads(a.policy.read_text(encoding='utf-8'))
        registry=json.loads(a.registry.read_text(encoding='utf-8'))
        entries=[entry for entry in registry.get('entries',[]) if entry.get('artifact_space')==a.space]
        if len(entries)!=1: raise CP0Error('BLOCKED_LAYER1_ARTIFACT_METADATA_MISMATCH',f'{a.space}: static registry entry closure')
        print(json.dumps(materialize(a.space,a.source,a.source_inventory,a.lineage_manifest,entries[0],a.output,a.parent_id,a.parent_hash,a.parent_manifest_hash,a.parent_source_inventory_hash,a.parent_lineage_hash,a.parent_exclusion_hash,policy),sort_keys=True))
    except CP0Error as e:
        print(json.dumps({'status':'BLOCKED','code':e.code,'message':e.message},sort_keys=True)); sys.exit(2)
    except Exception as e:
        print(json.dumps({'status':'BLOCKED','code':'BLOCKED_UNHANDLED_MATERIALIZATION_ERROR','message':str(e),'traceback':traceback.format_exc()},sort_keys=True)); sys.exit(3)
if __name__=='__main__': main()
