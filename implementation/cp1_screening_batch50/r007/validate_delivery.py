"""Read-only artifact validation, followed by a new delivery evidence record."""
import json,hashlib,re,sys
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=read(OUT/'PARENT_PROJECTION.json');r=read(OUT/'INDEPENDENT_COMPONENT_LEDGER.json')['components'];c=read(OUT/'SOURCE_CATALOG.json');form=(OUT/'CP1_batch150_screening.md').read_text(encoding='utf8')
 for x in read(OUT/'PRESERVATION_BASELINE.json'):assert sha(ROOT/x['path'])==x['sha256'],x['path']
 order=read(OUT.parent/'processing_order.json');expected=order['all_500_in_order']
 assert expected is not None, list(order)
 assert [x['source_id'] for x in p]==expected[50:200]
 assert [x['processing_rank'] for x in p]==list(range(51,201))
 rawroot=ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
 for filename in {x['source_file'] for x in p}:
  assert sha(rawroot/filename)==next(x['raw_file_sha256'] for x in p if x['source_file']==filename)
 units=[u for x in p for u in x['component_ids']];assert units==[x['unit_id'] for x in r] and len(set(units))==180
 sys.path.insert(0,str(ROOT/'implementation/cp1_screening_batch50/r003'))
 from review_workflow import parse_form
 session,values,contexts=parse_form(form,units)
 assert all(not v for v in session.values()) and all(not v['decision'] and not v['note'] for v in values.values())
 assert re.findall(r'<!-- cp1-parent: ([^\n]+) -->',form)==[x['source_id'] for x in p]
 assert sum(x['assistant_disposition']=='SOURCE_UNRESOLVED' for x in r)==8
 assert all(x['assistant_processing_complete'] and x['human_decision'] is None and x['human_screener'] is None and x['human_review_date'] is None and x['human_primary_examination'] is None and x['formal_status']!='PASS' for x in r)
 checked=set()
 for row in r:
  for key in row['evidence_keys']:
   if key in checked:continue
   checked.add(key);meta=c[key]
   for pathkey,hashkey in [('extracted_text_path','extracted_text_sha256'),('web_trace','web_trace_sha256'),('snapshot_path','snapshot_sha256'),('reused_snapshot_path','snapshot_sha256')]:
    if not meta.get(pathkey):continue
    if key=='DIGGINS_REUSED' and pathkey=='snapshot_path':continue
    path=OUT/meta[pathkey] if pathkey=='web_trace' else ROOT/meta[pathkey]
    assert path.is_file(),(key,pathkey,str(path))
    assert sha(path)==meta[hashkey],(key,pathkey,'hash')
 for stage in [1,2,3]:
  checkpoint=read(OUT/f'CHECKPOINT_{stage:02d}_INDEPENDENT.json')
  assert checkpoint['parents']==50 and checkpoint['records']==[x for x in r if (x['rank']-51)//50+1==stage]
 comparison=read(OUT/'BENCHMARK_COMPARISON_REVISION.json')
 assert comparison['initial_file_sha256']==sha(OUT/'BENCHMARK_COMPARISON.json')
 assert len(comparison['components'])==81 and {x['unit_id'] for x in comparison['components']}=={x['unit_id'] for x in r if x['assistant_disposition']=='FACT_VERIFIED'}
 assert all(not x['eligibility_changed_by_benchmark'] for x in comparison['components'])
 report={'validated_utc':datetime.now(timezone.utc).isoformat(),'result':'PASS_ARTIFACT_VALIDATION_ONLY','parents':150,'components':180,'fixed_original_order_51_200':True,'existing_review_and_protocol_preserved':True,'all_raw_files_unchanged':True,'single_simplified_blank_form_validated':True,'source_keys_hash_verified':len(checked),'three_independent_checkpoints_consistent':True,'independent_truth_before_benchmark_seal_preserved':True,'formal_human_PASS':0,'human_review_complete':False,'real_dispatch_enabled':False,'fresh_actual_isolation_gate_required_separately':True}
 with (OUT/'ARTIFACT_VALIDATION.json').open('x',encoding='utf8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
 print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
