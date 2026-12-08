from workflow import *
seal=read(OUT/'INDEPENDENT_DECISION_SEAL.json')
for f in seal['files']:assert sha(ROOT/f['path'])==f['sha256'],f['path']
units=read(OUT/'INDEPENDENT_SCREENING.json')['components'];parents=read(OUT/'PARENT_LEDGER.json');pp={p['source_id']:p for p in parents}
verified=[u for u in units if u['assistant_disposition']=='FACT_VERIFIED']
assert all(not u['prior_or_reserved_family_overlap'] and u['unit_id']==u['canonical_component_id'] for u in verified)
rawroot=ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
manifest=read(ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/h1/manifests/rgb_raw_dataset_manifest.json')
expected={Path(f['relative_filename']).name:f['sha256'] for f in manifest['included_files']}
records={};provenance=[]
for fn in sorted({pp[u['source_id']]['source_file'] for u in verified}):
    p=rawroot/fn;assert sha(p)==expected[fn]
    lines=p.read_bytes().splitlines(keepends=True)
    for sid in dict.fromkeys(u['source_id'] for u in verified if pp[u['source_id']]['source_file']==fn):
        pr=pp[sid];line=lines[pr['raw_position']-1]
        assert hashlib.sha256(line).hexdigest()==pr['raw_line_sha256_including_delimiter']
        r=json.loads(line);assert str(r['id'])==str(pr['raw_id']) and r['query']==pr['original_query']
        records[sid]=r['answer'] # Only answer is retained; fake/evidence fields never exposed.
    provenance.append({'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p)})
rows=[]
for u in verified:
    r={'id':f"{u['global_rank']}.{u['component_ordinal']}",'unit_id':u['unit_id'],'source_id':u['source_id'],'parent_benchmark_answer':records[u['source_id']],'independent_answer_sealed':u['independent_answer'],'independent_scope_sealed':u['scope'],'component_ordinal':u['component_ordinal'],'status':'AWAITING_COMPONENT_MAPPING_AND_COMPARISON'};rows.append(r)
    print(json.dumps(r,ensure_ascii=True))
save(OUT/'BENCHMARKS_AFTER_INDEPENDENT_SEAL.json',{'created_utc':now(),'independent_seal_sha256':sha(OUT/'INDEPENDENT_DECISION_SEAL.json'),'inputs':provenance,'parent_answers_opened':len(records),'component_records':rows,'protected_or_structurally_excluded_answers_opened':False,'independent_answers_modified':False})
