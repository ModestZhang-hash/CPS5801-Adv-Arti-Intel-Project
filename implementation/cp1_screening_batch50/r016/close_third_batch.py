"""Versioned closeout of ranks201-250 under the owner's explicit authorization."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone, timedelta
import hashlib
import itertools
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
BATCH=BASE/'next50_20261014_r001'
OUT=BATCH/'closeout_20261015_r001'
FORM=BATCH/'CP1_batch50_screening.md'
FOLLOW=BATCH/'review_followups/targeted_234_238_245_20261015_r001'
RECEIPT=BATCH/'review_followups/receipt_20261015_r001/HUMAN_REVIEW_RECEIPT.json'
PRE=ROOT/'outputs/cp1_isolation/r001/checks/20261015T154103640530Z/ISOLATION_PREFLIGHT.json'
AUTH='现在我正式确认并授权你开始执行第三批原始记录处理的最后收口工作'
DECISION='经过我对234，238， 245这三个原始记录的进一步人工核查，我决定这三个都为"可采纳"。现在收口前需要处理的问题已经全部解决，是否可以开始正式的收口工作？当前仍然是一个问题，而非对你接下来的收口工作的正式授权'
T0='2026-10-03T07:18:08.027012Z'


def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p): return p.relative_to(ROOT).as_posix()
def now(): return datetime.now(timezone.utc).isoformat()
def rh(x): return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def save(name,x):
    with (OUT/name).open('x',encoding='utf-8',newline='\n') as f: json.dump(x,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def sealed(x): x['record_sha256']=rh(x);return x


def gate(name):
    r=subprocess.run([sys.executable,'-B',str(ROOT/'implementation/cp1_isolation/r001/gate.py')],capture_output=True)
    (OUT/(name+'.stdout.txt')).write_bytes(r.stdout);(OUT/(name+'.stderr.txt')).write_bytes(r.stderr)
    assert r.returncode==0
    x=json.loads(r.stdout.decode());assert x['screening_boundary_verified'] and not x['real_dispatch_enabled']
    save(name+'.json',x)
    return x


def source_artifacts(s):
    artifacts={}
    for row in s.get('artifacts',[]):
        p=ROOT/row['path'];assert p.is_file() and sha(p)==row['sha256'],row
        artifacts[rel(p)]=row['sha256']
    for key,hkey in [('extracted_text_path','extracted_text_sha256'),('snapshot_path','snapshot_sha256'),
        ('access_metadata','access_metadata_sha256'),('html_snapshot','html_sha256'),('text_snapshot','text_sha256'),
        ('response_path','response_sha256'),('text_path','text_sha256'),('tool_read_path','tool_read_sha256')]:
        if s.get(key):
            p=ROOT/s[key];assert p.is_file(),s[key]
            if s.get(hkey): assert sha(p)==s[hkey],s[key]
            artifacts[rel(p)]=sha(p)
    return artifacts


def extract_form(text):
    result=[]
    for uid,fields in re.findall(r'<!-- cp1-review-unit: (.*?) -->(.*?)<!-- /cp1-review-unit -->',text,re.S):
        result.append({'unit_id':uid,'human_decision':re.search(r'^\| 审核结论 \| (.*?) \|',fields,re.M).group(1),
            'note':re.search(r'^\| 问题或修改 \| (.*?) \|',fields,re.M).group(1)})
    return result


def replace_once(text,a,b):
    assert text.count(a)==1,a[:100]
    return text.replace(a,b,1)


def prepare():
    assert not OUT.exists(),'Use a new closeout version.'
    assert read(PRE)['passed'] is True
    original_files=sorted(p for p in BASE.rglob('*') if p.is_file())
    fixed=[ROOT/'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md',
           ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json',ROOT/'outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json']
    OUT.mkdir()
    save('PRESERVATION_BASELINE.json',[{'path':rel(p),'sha256':sha(p)} for p in original_files+fixed])
    shutil.copyfile(FORM,OUT/'HUMAN_FORM_BEFORE.md')
    gate('START_GATE')
    save('AUTHORIZATION.json',{'recorded_utc':now(),'user_message_verbatim':AUTH,'formal_batch_closeout_authorized':True,
        'scope':{'global_ranks':[201,250],'parents':50,'components':60},'full_frame_freeze_authorized':False,
        'selection_authorized':False,'next_batch_processing_authorized':False,'real_dispatch_enabled':False,
        'full_preflight_before':rel(PRE),'full_preflight_sha256':sha(PRE),'new_online_source_lookup_performed':False})
    old=read(RECEIPT);assert old['reviewer']=='Xiaoqian Zhang (Joe)' and old['actual_review_date']=='2026-10-15'
    human=deepcopy(old['units_received']);latest={u['unit_id']:u for u in human}
    initial=read(BATCH/'DELIVERED_COMPONENT_LEDGER.json')['components']
    projection=read(BATCH/'PARENT_PROJECTION.json')
    assert isinstance(projection,list) and [p['processing_rank'] for p in projection]==list(range(201,251))
    assert [u['unit_id'] for u in initial]==[u['unit_id'] for u in human]
    special={234:'rgb:en_refine:82#c001',238:'rgb:en_refine:123#c001',245:'rgb:en_refine:113#c001'}
    statements={234:'用户进一步人工核查后确认可采纳；接受已展示的首次公开免费运营上线口径及2022-10-04参考日期，保留early access形态。',
        238:'用户进一步人工核查后确认可采纳；按已展示的Apple完整专辑记录候选日期2022-09-09登记。厂牌新闻列表日期疑点和原助手意见保留为历史；用户未提供额外原文或详细解释，不补造其内容。',
        245:'用户进一步人工核查后确认可采纳；按已展示候选Katie Sinclair及原T0最近任命范围登记。原助手对职衔、时点和接任链的证据限制留存；未补造新任命日期、接任者或来源。'}
    final_decision=sealed({'version':'cp1-third-batch-final-human-decision-r016','recorded_utc':now(),
        'reviewer':old['reviewer'],'actual_review_date':old['actual_review_date'],
        'actual_review_date_basis':'Owner explicitly supplied10/15/2026for this batch; further-check statement was received in the same dated conversation. No time of human reading is supplied or fabricated.',
        'further_review_statement_verbatim':DECISION,'statement_scope':[234,238,245],
        'interpretation':'Owner explicitly says further human examination is complete, all three are acceptable, and precloseout issues are resolved. This records human adjudication of the previously displayed candidates/scopes; it is not a claim that Codex independently found new resolving source text.',
        'new_human_source_artifacts_supplied':False,'new_source_quotes_or_dates_fabricated':False,
        'previous_assistant_scientific_limitations_preserved':True,
        'decisions':[{'global_rank':r,'unit_id':uid,'decision':'可采纳','recorded_basis':statements[r]} for r,uid in special.items()]})
    save('FINAL_HUMAN_ADJUDICATION.json',final_decision)
    for rank,uid in special.items():
        latest[uid].update(human_decision='可采纳',note=statements[rank],
            final_decision_reference=rel(OUT/'FINAL_HUMAN_ADJUDICATION.json'),
            note_authorship='Codex records owner final further-review decision',formal_PASS_created=False)
    assert Counter(u['human_decision'] for u in human)=={'可采纳':27,'不采纳':33}
    save('HUMAN_REVIEW_RECEIPT.json',{'reviewer':old['reviewer'],'actual_review_date':old['actual_review_date'],
        'initial_receipt':rel(RECEIPT),'initial_receipt_sha256':sha(RECEIPT),'latest_adjudication_sha256':final_decision['record_sha256'],
        'units_received':human,'counts':dict(Counter(u['human_decision'] for u in human)),
        'human_date_precision':'day','human_reading_time':None,'recorded_utc':now()})
    # Preserve sources as originally captured; new records bind their actual bytes.
    catalog={k:{**deepcopy(v),'source_key':k} for k,v in read(BATCH/'SOURCE_CATALOG.json').items()}
    new_catalog=read(FOLLOW/'SOURCE_CATALOG_SUPPLEMENT.json')
    for source in new_catalog: catalog['FOLLOW:'+source['key']]={**source,'source_key':'FOLLOW:'+source['key']}
    prior234=read(BATCH/'review_followups/receipt_20261015_r001/234_REFERENCE_SUPPLEMENT.json')
    for source in prior234['sources']:
        if source['key']=='OW2_ACTUAL_LAUNCH_WEB':catalog['FOLLOW:234_ACTUAL_WEB']={**source,'source_key':'FOLLOW:234_ACTUAL_WEB',
            'title':'Issuer actual worldwide launch release2022-10-04','publication_date':'2022-10-04'}
    used_artifacts={}
    for k,s in catalog.items():
        used_artifacts.update(source_artifacts(s))
        s['url']=s.get('url',s.get('requested_url'))
        s['access_utc']=s.get('access_utc',s.get('accessed_utc',s.get('assistant_recorded_utc')))
        s['examined_locator']=s.get('examined_locator',s.get('locator'))
    save('SOURCE_CATALOG.json',catalog)
    save('SOURCE_ARTIFACT_HASH_AUDIT.json',{'verified_file_count':len(used_artifacts),'artifacts':used_artifacts})
    # Owner source-based adjudication is sealed before newly opening238/245raw answers.
    source_refs=[]
    for u in initial:
        if latest[u['unit_id']]['human_decision']!='可采纳':continue
        rank=u['global_rank'];truth=deepcopy(u.get('truth_record'))
        wording=u['proposed_wording'];keys=list(dict.fromkeys(u['source_keys']))
        if rank==234:
            wording=prior234['proposed_wording'];keys=['B_234_early','FOLLOW:234_ACTUAL_WEB','FOLLOW:234_STEAM']
            truth={'independent_answer':'2022-10-04','scope':prior234['required_proposition'],'required_proposition':prior234['required_proposition'],
                   'answer_type':'DATE','aliases_and_precision':'2022-10-04; issuer calendar day; initial public live-game launch inearlyaccess.'}
        elif rank==238:
            keys=['B_238_catalog','FOLLOW:238_ITUNES','FOLLOW:238_APPLE_DATE_GUIDE','FOLLOW:238_LABEL_NEWS']
            truth={'independent_answer':'2022-09-09','scope':'Original complete10trackCarouselofTimealbum byJackieEvancho; album-level original release, not a single, a news-list date or a later territorial physical arrival.',
                'required_proposition':'Original complete album release date forJackieEvanchoCarouselofTime.',
                'answer_type':'DATE','aliases_and_precision':'2022-09-09; day precision; keep album and track dates separate.'}
        elif rank==245:
            keys=['D_RIFF_HOME','D_NFTS_2023','D_SXSW_2026','FOLLOW:245_NEWEN_PARTNER']
            truth={'independent_answer':'Katie Sinclair','scope':'Most recently appointedHeadOfDevelopmentatRiffRaffEntertainmentasof'+T0,
                'required_proposition':'Name of the most recently appointedHeadOfDevelopmentatRiffRaffEntertainmentthroughretainedT0.',
                'answer_type':'PERSON','aliases_and_precision':'Katie Sinclair; exact person; no appointment-effective day inferred.'}
        assert truth and truth['independent_answer'] is not None
        source_refs.append({'unit_id':u['unit_id'],'global_rank':rank,'wording':wording,'truth':truth,'source_keys':keys,
            'owner_adjudication_required':rank in special,'adjudication_record':final_decision['record_sha256'] if rank in special else None,
            'context_is_trusted_unblinded_controller':True,'new_source_discovery_not_claimed':True})
    assert len(source_refs)==27
    save('SOURCE_DERIVED_REFERENCES.json',source_refs)
    save('SOURCE_DERIVED_REFERENCES_SEAL.json',{'created_utc':now(),'references_sha256':sha(OUT/'SOURCE_DERIVED_REFERENCES.json'),
        'new_raw_lookup_not_yet_performed':[238,245],'original24truths_reused_with_initial_seal':sha(BATCH/'INDEPENDENT_DECISION_SEAL.json'),
        '234_existing_comparison_reference':rel(FOLLOW/'234_BENCHMARK_COMPARISON.json'),
        'source_based_human_adjudication_record_sha256':final_decision['record_sha256']})
    bench={b['unit_id']:deepcopy(b) for b in read(BATCH/'BENCHMARK_COMPARISON_REVIEWED.json')['components']}
    bench[special[234]]=read(FOLLOW/'234_BENCHMARK_COMPARISON.json')
    raw_root=ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
    raw_reads=[]
    for rank in (238,245):
        p=next(p for p in projection if p['processing_rank']==rank); raw=raw_root/p['source_file']
        assert sha(raw)==p['raw_file_sha256']
        with raw.open('rb') as f:line=next(itertools.islice(f,p['raw_position']-1,p['raw_position']))
        assert hashlib.sha256(line).hexdigest()==p['raw_line_sha256_including_delimiter']
        record=json.loads(line);assert str(record['id'])==p['raw_id']
        answer=record['answer'];flat=[]
        def flatten(v):
            if isinstance(v,list):
                for a in v:flatten(a)
            else:flat.append(str(v))
        flatten(answer)
        if rank==238:
            full=any('2022' in a and (('Sep' in a or 'September' in a) and '9' in a or '2022-09-09' in a) for a in flat)
            comparison='BENCHMARK_MATCH' if full else 'BENCHMARK_UNCLEAR'
            why='Complete original year/month/day variant matches2022-09-09.' if full else 'Raw variants omit the year or do not fully specify the source-confirmed date; no year is added to benchmark.'
        else:
            match=any(' '.join(a.casefold().split())=='katie sinclair' for a in flat)
            comparison='BENCHMARK_MATCH' if match else 'BENCHMARK_UNCLEAR'
            why='Exact person-name variant matchesKatieSinclair; matching does not establishT0temporal scope.' if match else 'No complete exact identity equivalence established from preserved variants.'
        row={'unit_id':special[rank],'global_rank':rank,'raw_parent_answer':answer,'comparison':comparison,'explanation':why,
            'compared_utc':now(),'source_references_sha256':sha(OUT/'SOURCE_DERIVED_REFERENCES.json'),'eligibility_changed_by_benchmark':False}
        bench[special[rank]]=row
        raw_reads.append({'unit_id':special[rank],'source_file':p['source_file'],'raw_position':p['raw_position'],
            'raw_line_sha256':p['raw_line_sha256_including_delimiter'],'projection':{k:record[k] for k in ('id','query','answer')}})
    save('NEW_BENCHMARK_PROJECTIONS.json',{'records':raw_reads,'other_raw_record_fields_exported':False,
        'references_seal_sha256':sha(OUT/'SOURCE_DERIVED_REFERENCES_SEAL.json')})
    save('BENCHMARK_COMPARISON.json',[bench[r['unit_id']] for r in source_refs])
    register=read(BATCH/'FAMILY_AND_EXPOSURE_REGISTER.json');reg={r['unit_id']:r for r in register['components']}
    refs={r['unit_id']:r for r in source_refs};units=[];truths=[];approvals=[]
    for oldunit in initial:
        u=deepcopy(oldunit);uid=u['unit_id'];h=latest[uid];accepted=h['human_decision']=='可采纳';rank=u['global_rank']
        u.update(human_review=deepcopy(h),final_review_conclusion=h['human_decision'],processing_closed=True,
            T0_utc=T0,formal_status='PASS' if accepted else 'EXCLUDED_PRE_RUN',
            canonical_component_id=reg[uid]['canonical_component_id'],family_id=reg[uid]['family_id'],
            prior_or_reserved_family_overlap=reg[uid]['prior_or_reserved_family_overlap'],
            original_delivery_record_retained=True,truth_record_sha256=None)
        u.pop('truth_record',None)
        if accepted:
            assert uid==u['canonical_component_id'] and not u['prior_or_reserved_family_overlap']
            r=refs[uid];t=r['truth'];sources=[]
            for key in r['source_keys']:
                s=deepcopy(catalog[key]);assert s['url'] and s['publisher'] and s['access_utc']
                s['effective_scope']=t['scope'];sources.append(s)
            proof={'reviewer':old['reviewer'],'actual_review_date':old['actual_review_date'],'time_of_day':None,
                'statement':DECISION if rank in special else '可采纳：本人查阅原始来源，确认题意、时间范围、参考答案及已列明的资格说明。',
                'evidence_reference':rel(OUT/'FINAL_HUMAN_ADJUDICATION.json') if rank in special else rel(OUT/'HUMAN_FORM_BEFORE.md'),
                'evidence_sha256':sha(OUT/'FINAL_HUMAN_ADJUDICATION.json') if rank in special else sha(OUT/'HUMAN_FORM_BEFORE.md'),
                'basis':'Owner explicit further human check and final adoption of displayed candidate/scope.' if rank in special else 'Owner-filled completed form under its stated adoption attestation.',
                'new_source_artifacts_supplied':False,'new_source_examination_invented':False}
            tr=sealed({'unit_id':uid,'formal_status':'PASS','confirmed_wording':r['wording'],
                'confirmed_wording_sha256':hashlib.sha256(r['wording'].encode()).hexdigest(),
                'canonical_answer':t['independent_answer'],'required_proposition':t['required_proposition'],
                'scope':t['scope'],'answer_type':t['answer_type'],'aliases_and_precision':t['aliases_and_precision'],
                'T0_utc':T0,'stratum':u['stratum'],'sources':sources,'human_primary_examination':proof,
                'benchmark_comparison':bench[uid],
                'adjudication':{'type':'explicit_owner_further_human_review' if rank in special else 'completed_human_form',
                    'owner_final_decision_received':True,'previous_assistant_limitations_preserved':rank in special,
                    'owner_detailed_additional_resolution_or_new_sources_supplied':False if rank in (238,245) else None,
                    'unresolved_in_assistant_source_assessment_superseded_by_owner_adjudication':rank in (238,245),
                    'prior_assessment_reference':rel(FOLLOW/'SOURCE_ASSESSMENT_PRE_BENCHMARK.json') if rank in special else None},
                'reference_created_utc':now(),'protocol_sha256':read(ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')['protocol_sha256']})
            truths.append(tr);u.update(closeout_wording=r['wording'],truth_record_sha256=tr['record_sha256'],
                human_primary_examination=proof,primary_reason=None,all_reasons=[],closeout_explanation=h['note'] or oldunit['assistant_explanation'])
            approvals.append({'unit_id':uid,**proof,'truth_record_sha256':tr['record_sha256']})
        else:
            reason={'PRIOR_FAMILY_OVERLAP':'PRIOR_EXPOSURE','DUPLICATE_ALIAS':'DUPLICATE_ALIAS',
                    'SOURCE_UNRESOLVED':'NO_AUTHORITATIVE_TRUTH'}.get(oldunit['assistant_disposition'],'AMBIGUOUS_SCOPE')
            if u['prior_or_reserved_family_overlap']:reason='PRIOR_EXPOSURE'
            u.update(closeout_wording=oldunit['proposed_wording'],primary_reason=reason,all_reasons=[reason],
                human_primary_examination=None,closeout_explanation=h['note'] or oldunit['assistant_explanation'])
        units.append(sealed(u))
    assert Counter(u['formal_status'] for u in units)=={'PASS':27,'EXCLUDED_PRE_RUN':33}
    umap={u['unit_id']:u for u in units};parents=[]
    for p in projection:
        p=deepcopy(p);children=[umap[uid] for uid in p['component_ids']]
        p.update(components=children,formal_status_counts=dict(Counter(u['formal_status'] for u in children)),processing_closed=True,
            screening_status='PASS' if any(u['formal_status']=='PASS' for u in children) else 'EXCLUDED_PRE_RUN')
        parents.append(sealed(p))
    save('UNIT_LEDGER.json',units);save('PARENT_LEDGER.json',parents);save('TRUTH_RECORDS.json',truths);save('HUMAN_APPROVAL_RECEIPTS.json',approvals)
    save('ANSWER_FREE_WORDING.json',{'restricted_administrative_artifact_not_agent_payload':True,
        'questions':[{'unit_id':t['unit_id'],'question_text':t['confirmed_wording'],'question_text_sha256':t['confirmed_wording_sha256']} for t in truths]})
    save('FAMILY_AND_EXPOSURE_AUDIT.json',{'register_reference':rel(BATCH/'FAMILY_AND_EXPOSURE_REGISTER.json'),
        'register_sha256':sha(BATCH/'FAMILY_AND_EXPOSURE_REGISTER.json'),'scope':register['scope'],
        'components':[reg[u['unit_id']] for u in units], 'full_500_frame_frozen':False,'selection_or_representative_ranking_performed':False})
    previous=BASE/'next150_20261008_r001/closeout_20261014_r002/CUMULATIVE_FIRST200_OVERLAY.json'
    cumulative=deepcopy(read(previous))
    assert len(cumulative)==239
    for u in units:cumulative.append({'unit_id':u['unit_id'],'batch':'THIRD50','formal_status':u['formal_status'],
        'zero_component':False,'source_record_sha256':u['record_sha256'],'current_family_overlay':reg[u['unit_id']]})
    save('CUMULATIVE_FIRST250_OVERLAY.json',cumulative)
    save('CUMULATIVE_PROVENANCE.json',{'first200_overlay':rel(previous),'first200_overlay_sha256':sha(previous),
        'first200_rows_unchanged':True,'previously_pending_first50_component_retained':True,'historical_batches_modified':False})
    counts=dict(Counter(u['stratum'] for u in units if u['formal_status']=='PASS'))
    state={'version':'cp1-third50-formal-closeout-r016','created_utc':now(),'publication_stage':'PREPARED',
        'formal_batch_closeout_authorized':True,'formal_batch_closeout_performed':False,
        'parents':50,'components':60,'global_rank_range':[201,250],
        'formal_status_counts':{'PASS':27,'EXCLUDED_PRE_RUN':33,'PENDING_SCREEN':0},
        'human_decision_counts':{'可采纳':27,'不采纳':33,'待核实':0},'qualified_strata':counts,
        'qualified_parent_count':sum(p['screening_status']=='PASS' for p in parents),
        'qualified_family_count_current_registered_scope':len({u['family_id'] for u in units if u['formal_status']=='PASS'}),
        'exclusion_reason_counts':dict(Counter(u['primary_reason'] for u in units if u['formal_status']!='PASS')),
        'cumulative_first250_counts':dict(Counter(u['formal_status'] for u in cumulative if not u['zero_component'])),
        'cumulative_pending_is_historical_first50':True,'T0_utc':T0,
        'protocol_sha256':read(ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')['protocol_sha256'],
        'owner_adjudicated_special_units':[234,238,245],'owner_adjudication_without_new_source_artifacts':[238,245],
        'full_frame_frozen':False,'selection_authorized':False,'ranking_performed':False,'real_dispatch_enabled':False,
        'real_retrieval_performed':False,'model_dispatch_count':0,'next_batch_processed':False,'formal_scope':'Third batch only.'}
    save('RECONCILED_STATE.json',state)
    # Edit the owner-readable form surgically, preserving its previous bytes.
    before=FORM.read_text(encoding='utf-8');text=before
    for rank,uid in special.items():
        pat=re.compile(r'(<!-- cp1-review-unit: '+re.escape(uid)+r' -->)(.*?)(<!-- /cp1-review-unit -->)',re.S)
        m=pat.search(text);assert m
        fields=re.sub(r'(?m)^\| 审核结论 \| .*? \|$','| 审核结论 | 可采纳 |',m.group(2))
        fields=re.sub(r'(?m)^\| 问题或修改 \| .*? \|$','| 问题或修改 | '+statements[rank]+' |',fields)
        text=text[:m.start()]+m.group(1)+fields+m.group(3)+text[m.end():]
    text=replace_once(text,'2026-10-15人工审核已填写：可采纳25个、不采纳33个、待核实2个，共60个组件。',
        '2026-10-15人工审核最终结论：可采纳27个、不采纳33个、待核实0个，共60个组件。234、238、245已收到用户进一步人工核查后的明确采纳裁定。')
    text=replace_once(text,'本次交付人工审核材料，尚未执行正式收口、最终选题或真实实验调度。',
        '本批已授权执行正式收口，当前结果及验收以[LATEST_CLOSEOUT.json](LATEST_CLOSEOUT.json)指向的新版本为准；最终选题和真实实验仍未启动。')
    assert FORM.read_bytes()==(OUT/'HUMAN_FORM_BEFORE.md').read_bytes()
    FORM.write_text(text,encoding='utf-8',newline='\n');shutil.copyfile(FORM,OUT/'HUMAN_FORM_AFTER.md')
    assert Counter(u['human_decision'] for u in extract_form(text))=={'可采纳':27,'不采纳':33}
    rows=['# CP1 第三批50条原始记录正式收口报告','',
        '本批范围为原始总序201至250，共50条父记录、60个组件。已按用户明确授权完成结论整合和逐项核对，待最终隔离复验通过后发布收口状态。','',
        '| 指标 | 本批结果 |','| --- | --- |','| 人工可采纳及正式PASS | 27 |','| 不采纳及EXCLUDED_PRE_RUN | 33 |','| 待核实及PENDING_SCREEN | 0 |',
        '| 合格分层 | '+str(counts)+' |','| 含合格组件的父记录 | '+str(state['qualified_parent_count'])+' |',
        '| 本批合格组件涉及的已登记family | '+str(state['qualified_family_count_current_registered_scope'])+' |','',
        '## 最终人工裁定与证据边界','',
        '审核人为Xiaoqian Zhang (Joe)，实际审核日期沿用本人明确提供的2026-10-15；不补造阅读时分秒。234、238、245以本轮进一步人工核查后“三个都为可采纳、收口前问题全部解决”的明确裁定接收。','',
        '234登记首次公开免费运营上线日2022-10-04，保留early access形态。238按已展示的完整专辑候选日期2022-09-09登记；245按已展示候选Katie Sinclair及原T0最近开发主管任命范围登记。三项来源判断先于新增benchmark核对封存。','',
        '238、245的最终接收依据包含用户本轮人工裁定。用户没有提交额外来源原文、截图或详细解释，原助手关于厂牌新闻日期及T0职衔接任链的限制仍完整保存；本报告不宣称助手独立找到了解释这些限制的新证据。两题的原候选答案、原问题与T0均保留，未根据benchmark选择事实范围。','',
        '## 排除记录','',
        '33个不采纳组件均保留来源与人工理由：既往family重叠、等价别名、题意范围不明确，或未取得对应实际事件的权威事实证据。235及247采用已经追溯的历史修订意见；225保留“仅支持计划日期、实际开始日未闭合”的排除理由。','',
        '## 逐组件结果','', '| 总序 | 组件 | 人工结论 | 正式状态 | 主因或参考答案 |','| --- | --- | --- | --- | --- |']
    tmap={t['unit_id']:t for t in truths}
    for u in units:
        value=tmap[u['unit_id']]['canonical_answer'] if u['formal_status']=='PASS' else u['primary_reason']
        rows.append('| '+str(u['global_rank'])+' | '+u['unit_id']+' | '+u['final_review_conclusion']+' | '+u['formal_status']+' | '+str(value).replace('|','/')+' |')
    rows+=['','## 累计状态与授权范围','',
        '累计总序1至250的派生视图为'+str(state['cumulative_first250_counts'])+'。其中1个历史待定组件属于首批，保持原状态，本次未修改历史批次。完整500条框架及跨批family尚未冻结，本批family数量不等于最终选题数量。','',
        '协议v2.5与T0 '+T0+'保持不变。本次没有进行选题、候选专用自然检索、模型调用或下一批处理。未来执行仍须按既有协议完成完整框架、选题、参考复验和独立运行授权。','',
        '## 交付文件','',
        '- [组件台账](UNIT_LEDGER.json)与[父记录台账](PARENT_LEDGER.json)。',
        '- [受限参考记录](TRUTH_RECORDS.json)与[人工裁定凭据](FINAL_HUMAN_ADJUDICATION.json)。',
        '- [最终状态](RECONCILED_STATE.json)、[验收记录](VALIDATION.json)和[累计视图](CUMULATIVE_FIRST250_OVERLAY.json)。','']
    (OUT/'CLOSEOUT_REPORT.md').write_text('\n'.join(rows),encoding='utf-8',newline='\n')
    save('PREPUBLICATION_VALIDATION.json',validate(False))
    print(json.dumps({'prepared':True,'pass':27,'excluded':33,'pending':0,'strata':counts,'new_benchmarks':[bench[special[r]]['comparison'] for r in (238,245)]},ensure_ascii=True))


def validate(published):
    units=read(OUT/'UNIT_LEDGER.json');parents=read(OUT/'PARENT_LEDGER.json');truths=read(OUT/'TRUTH_RECORDS.json')
    assert len(units)==len({u['unit_id'] for u in units})==60 and len(parents)==50 and len(truths)==27
    assert [p['processing_rank'] for p in parents]==list(range(201,251))
    assert [uid for p in parents for uid in p['component_ids']]==[u['unit_id'] for u in units]
    assert Counter(u['formal_status'] for u in units)=={'PASS':27,'EXCLUDED_PRE_RUN':33}
    assert Counter(u['human_decision'] for u in extract_form(FORM.read_text(encoding='utf-8')))=={'可采纳':27,'不采纳':33}
    for row in units+parents+truths:assert rh({k:v for k,v in row.items() if k!='record_sha256'})==row['record_sha256']
    tmap={t['unit_id']:t for t in truths}
    for u in units:
        if u['formal_status']=='PASS':
            assert u['truth_record_sha256']==tmap[u['unit_id']]['record_sha256']
            p=u['human_primary_examination'];assert p['reviewer']=='Xiaoqian Zhang (Joe)' and p['actual_review_date']=='2026-10-15'
            assert sha(ROOT/p['evidence_reference'])==p['evidence_sha256']
        else:assert u['primary_reason'] and not u['truth_record_sha256']
    for t in truths:
        assert t['sources'] and t['canonical_answer'] is not None
        assert t['confirmed_wording_sha256']==hashlib.sha256(t['confirmed_wording'].encode()).hexdigest()
        assert t['benchmark_comparison']['comparison'] in ('BENCHMARK_MATCH','BENCHMARK_UNCLEAR','BENCHMARK_STALE_OR_WRONG')
        for s in t['sources']:source_artifacts(s)
    preserved=0
    for row in read(OUT/'PRESERVATION_BASELINE.json'):
        if row['path']==rel(FORM):assert sha(OUT/'HUMAN_FORM_BEFORE.md')==row['sha256']
        else:assert sha(ROOT/row['path'])==row['sha256'],row['path']
        preserved+=1
    cumulative=read(OUT/'CUMULATIVE_FIRST250_OVERLAY.json')
    previous=read(BASE/'next150_20261008_r001/closeout_20261014_r002/CUMULATIVE_FIRST200_OVERLAY.json')
    assert cumulative[:239]==previous and len(cumulative)==299
    assert Counter(r['formal_status'] for r in cumulative if not r['zero_component'])=={'PASS':144,'EXCLUDED_PRE_RUN':153,'PENDING_SCREEN':1}
    boundary=read(ROOT/'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    assert not boundary['real_dispatch_enabled'] and boundary['T0_utc']==T0
    if published:
        state=read(OUT/'RECONCILED_STATE.json');pointer=read(BATCH/'LATEST_CLOSEOUT.json')
        assert state['formal_batch_closeout_performed'] and pointer['state_sha256']==sha(OUT/'RECONCILED_STATE.json')
    return {'passed':True,'verified_utc':now(),'parents':50,'components':60,
        'formal_status_counts':{'PASS':27,'EXCLUDED_PRE_RUN':33,'PENDING_SCREEN':0},
        'existing_files_preserved_or_form_snapshotted':preserved,'intentional_existing_file_updates':[rel(FORM)],
        'all_reference_source_artifact_hashes_valid':True,'first200_rows_preserved':True,
        'owner_final_adjudication_bound_to_shown_candidates':True,'owner_new_sources_not_fabricated':True,
        'formal_closeout_performed':published,'full_frame_frozen':False,'real_dispatch_enabled':False}


def publish(post):
    assert not (BATCH/'LATEST_CLOSEOUT.json').exists()
    pre=read(post);assert pre['passed'] and pre['existing_private_and_historical_files_unchanged'] and pre['model_dispatch_count']==0
    validate(False);gate('FINAL_GATE')
    shutil.copyfile(post,OUT/'FINAL_ISOLATION_PREFLIGHT.json')
    state=read(OUT/'RECONCILED_STATE.json');state.update(formal_batch_closeout_performed=True,publication_stage='FORMALLY_CLOSED',
        closed_utc=now(),postcloseout_actual_preflight=rel(post),postcloseout_actual_preflight_sha256=sha(post))
    (OUT/'RECONCILED_STATE.json').write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    report=(OUT/'CLOSEOUT_REPORT.md').read_text(encoding='utf-8').replace('待最终隔离复验通过后发布收口状态。','最终完整AppContainer复验和门禁已通过，本批现已正式收口。')
    report=report.replace("| 合格分层 | {'H': 23, 'U': 4} |",'| 合格分层 | H类23个，U类4个 |')
    report=report.replace("累计总序1至250的派生视图为{'PASS': 144, 'EXCLUDED_PRE_RUN': 153, 'PENDING_SCREEN': 1}。",'累计总序1至250的派生视图为144个PASS、153个排除、1个历史待定组件。')
    (OUT/'CLOSEOUT_REPORT.md').write_text(report,encoding='utf-8',newline='\n')
    pointer={'revision':OUT.name,'state':OUT.name+'/RECONCILED_STATE.json','state_sha256':sha(OUT/'RECONCILED_STATE.json'),
        'report':OUT.name+'/CLOSEOUT_REPORT.md','validation':OUT.name+'/VALIDATION.json',
        'formal_batch_closeout_performed':True,'human_editable_form':FORM.name,'updated_utc':now()}
    (BATCH/'LATEST_CLOSEOUT.json').open('x',encoding='utf-8').write(json.dumps(pointer,ensure_ascii=False,indent=2)+'\n')
    save('VALIDATION.json',validate(True))
    save('ARTIFACT_MANIFEST.json',{'created_utc':now(),'files':{p.name:sha(p) for p in OUT.iterdir() if p.is_file()},
        'latest_pointer_sha256':sha(BATCH/'LATEST_CLOSEOUT.json'),'source_manifest_bound_by_hash':sha(OUT/'SOURCE_ARTIFACT_HASH_AUDIT.json')})
    print(json.dumps({'closed':True,'pass':27,'excluded':33,'pending':0,'report':str(OUT/'CLOSEOUT_REPORT.md')},ensure_ascii=True))


if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='publish':publish(Path(sys.argv[2]))
    else:raise SystemExit('prepare | publish <postpreflight report>')
