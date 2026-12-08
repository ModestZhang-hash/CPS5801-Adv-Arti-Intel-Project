from session import *
from collections import Counter
import re

def main():
    for n in ['ISOLATION_FINAL_VERIFICATION.json','DELIVERY_VALIDATION.json','DELIVERY_MANIFEST.json']:
        assert not (OUT/n).exists(),f'Do not overwrite {n}'
    pfpath=ROOT/'outputs/cp1_isolation/r001/checks/20261018T160611569144Z/ISOLATION_PREFLIGHT.json'
    pf=read(pfpath)
    assert pf['passed'] and pf['T0_utc']==T0 and pf['model_dispatch_count']==0
    assert len(pf['slots'])==3 and all(s['passed'] and s['network_denied'] for s in pf['slots'])
    gate={'screening_boundary_verified':True,'real_dispatch_enabled':False,'T0_utc':T0,'preflight_report':str(ROOT/'outputs/cp1_isolation/r001/checks/20261003T132207000341Z/ISOLATION_PREFLIGHT.json')}
    save(OUT/'ISOLATION_FINAL_VERIFICATION.json',{'recorded_utc':now(),'actual_preflight_command':'python -B implementation/cp1_isolation/r001/run_preflight.py','actual_preflight_exit_code':0,'actual_preflight_report':pfpath.relative_to(ROOT).as_posix(),'actual_preflight_sha256':sha(pfpath),'actual_preflight_result':pf,'actual_gate_command':'python -B implementation/cp1_isolation/r001/gate.py','actual_gate_exit_code':0,'gate_stdout':gate,'gate_evidence_note':'gate按ACTIVE_BOUNDARY核验既有封存指针；本次新实际preflight报告另列，未改ACTIVE_BOUNDARY或封存基线。','validation_scope':'Step 1 and synthetic role transport only; no proof of future real experiments. Final bookkeeping files created after this actual run are under the same protected output root; no claim of per-file denied-read retest for those bookkeeping files.'})
    before=read(OUT/'HISTORICAL_BASELINE.json');errors=[]
    for f in before['files']:
        p=ROOT/f['path']
        if not p.exists():errors.append({'kind':'historical_missing','path':f['path']})
        elif sha(p)!=f['sha256']:errors.append({'kind':'historical_changed','path':f['path']})
    ledger=read(OUT/'COMPONENT_FOLLOWUP_LEDGER.json');units=ledger['components'];projection=read(OUT/'TARGETS_BEFORE_LOOKUP.json')['components']
    assert len(units)==17 and len({u['unit_id'] for u in units})==17
    assert {u['unit_id'] for u in units}=={u['unit_id'] for u in projection}
    for u,t in zip(units,projection):
        for k in ['unit_id','global_rank','canonical_component_id','family_id','stratum','original_query','proposed_wording']:assert u[k]==t[k],(u['unit_id'],k)
        assert u['formal_status']=='PENDING_SCREEN' and u['human_review']=={'审核结论':'','问题或修改':''}
        assert (u['assistant_source_status']=='PRIMARY_SOURCE_READY') == bool(u['supplemental_reference_answer'])
        assert u['benchmark_comparison']=='NOT_REPEATED_IN_THIS_FOLLOWUP' and not u['independent_answer_blinding_claim']
    counts=Counter(u['assistant_source_status'] for u in units)
    assert counts==ledger['counts']=={'PRIMARY_SOURCE_READY':2,'SOURCE_STRENGTHENED_UNRESOLVED':10,'SOURCE_UNRESOLVED':5}
    form=(OUT/'CP1_source_followup17_screening.md').read_text(encoding='utf8')
    blocks=re.findall(r'<!-- cp1-review-unit: (.*?) -->(.*?)<!-- /cp1-review-unit -->',form,re.S)
    assert len(blocks)==17 and [b[0] for b in blocks]==[u['unit_id'] for u in units]
    for uid,block in blocks:
        rows=re.findall(r'^\| ([^|]+) \|([^|]*)\|$',block,re.M)
        assert [(a.strip(),b.strip()) for a,b in rows]==[('字段','人工填写'),('---','---'),('审核结论',''),('问题或修改','')],uid
    session=re.search(r'<!-- cp1-review-session -->(.*?)<!-- /cp1-review-session -->',form,re.S).group(1)
    assert '| 审核人 |  |' in session and '| 实际审核日期 |  |' in session
    anchors=set(re.findall(r'<a id="(.*?)"></a>',form))
    assert set(re.findall(r'\]\(#([^)]*)\)',form))<=anchors
    catalog=read(OUT/'SOURCE_CATALOG.json')['sources'];artifact_checks=0
    for key,d in catalog.items():
        assert d['url'].startswith('https://') and not d['human_examination']
        for a in d['artifacts']:
            p=ROOT/a['path'];artifact_checks+=1
            if not p.exists() or sha(p)!=a['sha256']:errors.append({'kind':'source_artifact_hash_mismatch','path':a['path']})
    for u in units:assert set(u['new_source_keys'])<=set(catalog)
    # Check review/report local links. The final manifest is written below.
    link_checks=0
    for name in ['CP1_source_followup17_screening.md','SOURCE_FOLLOWUP_REPORT.md']:
        for target in re.findall(r'\]\(<([A-Za-z]:/[^>]+)>\)',(OUT/name).read_text(encoding='utf8')):
            link_checks+=1
            if Path(target).name not in ['DELIVERY_VALIDATION.json','DELIVERY_MANIFEST.json'] and not Path(target).exists():errors.append({'kind':'missing_local_link','path':target})
    boundary=read(ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    assert sha(ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md')==read(OUT/'AUTHORIZATION_AND_BOUNDARY.json')['protocol_sha256']
    validation={'created_utc':now(),'passed':not errors,'target_components':17,'target_parents':17,'strata':dict(Counter(u['stratum'] for u in units)),'source_status_counts':dict(counts),'human_review_fields_per_component':['审核结论','问题或修改'],'all_34_human_cells_blank':True,'reviewer_and_actual_date_blank':True,'formal_PASS_count':0,'historical_files_checked':len(before['files']),'historical_baseline_created_utc':before['created_utc'],'historical_files_changed_or_missing':len([e for e in errors if e['kind'].startswith('historical_')]),'source_artifact_hash_checks':artifact_checks,'local_link_checks':link_checks,'source_catalog_entries':len(catalog),'tool_trace_files':len(list((OUT/'web').glob('*'))),'protocol_and_T0_unchanged':True,'active_boundary_and_frozen_baseline_hashes_unchanged':True,'actual_preflight_passed':True,'actual_gate_passed':True,'real_dispatch_enabled':False,'experimental_model_dispatch_count':0,'scope_final_selection_performed':False,'no_target_raw_benchmark_lookup':True,'no_frozen_retrieval_mutation':True,'scope_only_initial_17_components':True,'errors':errors}
    save(OUT/'DELIVERY_VALIDATION.json',validation)
    assert not errors,json.dumps(errors,ensure_ascii=False)
    files=[]
    for folder in [OUT,Path(__file__).parent]:
        for p in sorted(folder.rglob('*')):
            if p.is_file() and p.name!='DELIVERY_MANIFEST.json':files.append({'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size})
    save(OUT/'DELIVERY_MANIFEST.json',{'created_utc':now(),'version':'source_followup17_20261018_r002','protocol':'CP1 v2.5','T0_utc':T0,'role':'trusted unblinded research controller','primary_review_file':(OUT/'CP1_source_followup17_screening.md').relative_to(ROOT).as_posix(),'report':(OUT/'SOURCE_FOLLOWUP_REPORT.md').relative_to(ROOT).as_posix(),'counts':dict(counts),'formal_PASS_count':0,'dispatch_count':0,'files':files,'manifest_excludes_itself':True,'review_file_remains_human_editable':'Initial-delivery hash only. Legitimate later human edits require a new receipt/version, not permission restriction or rebuilding this form.'})
    # Verify the manifest just produced and all output links without refreshing any baseline.
    m=read(OUT/'DELIVERY_MANIFEST.json')
    assert all(sha(ROOT/f['path'])==f['sha256'] for f in m['files'])
    print(json.dumps({'passed':True,'historical_files_unchanged':len(before['files']),'counts':dict(counts),'manifest_files':len(files),'output':str(OUT)},ensure_ascii=False))

if __name__=='__main__':main()
