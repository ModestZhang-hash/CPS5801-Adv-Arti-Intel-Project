from workflow import *
from structure import Union

structure=read(OUT/'STRUCTURE_BEFORE_SOURCE_LOOKUP.json');eq=Union()
for edge in structure['edges']:
    if edge['type'] in ('EQUIVALENT_FACT','CANONICAL_EQUIVALENCE'):eq.join(edge['left'],edge['right'])
catalogs=[]
for p in BASE.rglob('*SOURCE_CATALOG*.json'):
    if OUT in p.parents:continue
    c=read(p)
    if isinstance(c,dict):catalogs.append((p,c))
for p in [BASE/'source_catalog.json']:
    if p.exists():catalogs.append((p,read(p)))
truths=[]
for b in read(BASE/'consolidated_first250_20261017_r001/CP1_first250_raw_record_processing_list.json')['batches']:
    p=ROOT/b['accepted_truth_ledger']
    for t in read(p):truths.append((p,t))
out=[]
for u in structure['components']:
    if u['assistant_disposition']!='NEEDS_SOURCE_RESEARCH':continue
    ts=[(p,t) for p,t in truths if eq.find(t['unit_id'])==eq.find(u['unit_id'])]
    if not ts:continue
    p,t=ts[0];sources=list(t.get('sources') or [])
    if not sources:
        for key in t.get('source_keys',[]):
            variants=[key,key.split(':',1)[-1]]
            for cp,cat in catalogs:
                found=next((cat[k] for k in variants if k in cat and isinstance(cat[k],dict) and cat[k].get('url')),None)
                if found:
                    sources.append({**found,'catalog_provenance':str(cp),'catalog_sha256':sha(cp)})
                    break
    out.append({'global_rank':u['global_rank'],'unit_id':u['unit_id'],'independent_answer':t.get('independent_answer',t.get('canonical_answer')),'scope':t.get('scope',t.get('required_proposition')),'sources':sources,'inherited_truth_record':str(p),'inherited_truth_record_sha256':sha(p),'inherited_unit_id':t['unit_id'],'new_raw_benchmark_read':False,'prior_screening_benchmark_exposure_disclosed':True,'new_human_approval_inherited':False,'status':'CANDIDATE_REQUIRES_BODY_REEXAMINATION'})
save(OUT/'REUSE_CANDIDATES.json',out)
for t in out:
    print(json.dumps({'rank':t['global_rank'],'unit':t['unit_id'],'answer':t['independent_answer'],'scope':t['scope'],'sources':[{k:s.get(k) for k in ['key','url','extracted_text_path','text_snapshot','snapshot_path','web_trace']} for s in t['sources']]},ensure_ascii=True))
