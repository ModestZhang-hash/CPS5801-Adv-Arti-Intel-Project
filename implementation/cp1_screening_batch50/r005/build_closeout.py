"""Versioned, restricted first-50 closeout. Never rebuild the human form or sealed frame.

Reads gold answers only for independently frozen candidate truths. Raw retrieval,
counterfactual fields, reserved answers, Agent outputs and isolated runtime are unused.
Human source examination is a separate, explicit admission gate.
"""
from __future__ import annotations
import copy
import datetime as dt
import hashlib
import html
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT = BASE / 'closeout_20261008_r001'
PRIOR = BASE / 'assistant_pending_followup_20261004_r001'
T0 = '2026-10-03T07:18:08.027012Z'

def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def record_hash(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()

def write(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2,
        allow_nan=False) + '\n', encoding='utf-8')

def human_source_gate(unit):
    proof = unit.get('human_primary_examination')
    return bool(proof and proof.get('reviewer') and proof.get('actual_review_date')
        and proof.get('statement') and proof.get('evidence_reference')
        and proof.get('examined_required_proposition') is True)

LOCATORS = {
 'OSCARS2020': ('Actor in a Leading Role winner, lines 169–175; Animated Feature Film winner, lines 295–301', '2020-02-09'),
 'MW2022': ('Gaslighting heading and concluding Word of the Year paragraph', '2022 annual selection'),
 'FRANCE2017': ('Decision 2017-171 PDR, proclamation paragraphs, lines 139–143', '2017 certified election'),
 'CORONATION': ('Overview: completed coronation on Saturday 6 May 2023', '2023-05-06'),
 'SHAPEWATER': ('Synopsis identifies central character Elisa (Sally Hawkins); cast', '2017 feature film'),
 'SCREAMVI': ('Film credits paragraph: directed by Matt Bettinelli-Olpin and Tyler Gillett', 'Scream VI directing credits'),
 'GOODSAM': ('Episode release GENRE field: Drama', 'CBS television series Good Sam'),
 'GOODSAM_CBS_ALT': ('CBS Mornings Sophia Bush description: new CBS medical drama', 'CBS television series Good Sam'),
 'GRAMMYALBUM2022': ('64th Annual GRAMMY Awards / 2022 Winner / We Are, Jon Batiste', '64th Annual GRAMMY Awards'),
 'GRAMMYSONG2022': ('64th Annual GRAMMY Awards / 2022 Winner / Leave the Door Open, songwriter credits', '64th Annual GRAMMY Awards'),
 'WIMBLEDON2018': ('PDF page 1 Winner A. Kerber and full player entry Angelique Kerber', '2018 Wimbledon ladies singles'),
 'WIMBLEDON2022M': ('PDF page 1 Winner N. Djokovic and full player entry Novak Djokovic', '2022 Wimbledon gentlemen singles'),
 'WIMBLEDON2022W': ('PDF page 1 Winner E. Rybakina and full player entry Elena Rybakina', '2022 Wimbledon ladies singles'),
 'MARIOODYSSEY': ('System / Release date 27/10/2017; cartridge and download versions', '2017-10-27'),
 'MARIO_US': ('Release date October 27, 2017', '2017-10-27'),
 'MARIO_IR_GLOBAL': ('PDF page 13, October 27 Release, first-three-days global sell-through', 'Original 2017 release'),
 'IPHONE14PRO': ('A New Class of Pro Camera System; 48 MP main sensor and quad-pixel 12 MP output', 'Original iPhone 14 Pro hardware'),
 'THIEM_USTA_YEARBOOK': ('PDF page 3, The 2020 US Open: Lessons from a Historic Event, Thiem title on September 13', '2020 US Open'),
 'RADUCANU_USTA': ('Serena loses Cincinnati opener against Raducanu: 2021 US Open women singles title', '2021 US Open'),
 'LLAMA': ('Introduction and We trained LLaMA 65B/33B on 1.4 trillion tokens; publisher Meta', 'Original LLaMA, 2023'),
 'ALPACA': ('Training details: Stanford fine-tuning LLaMA 7B; acknowledgments distinguish OpenAI-generated data', 'Original Stanford Alpaca'),
 'MOROCCO_CAF': ('STAT ATTACK, first paragraph: first African country reaching semi-final at Qatar', 'Qatar 2022 historical first'),
}

def make_sources(specs, followup, frame):
    requests = read(OUT / 'SOURCE_REQUESTS.json') | read(OUT / 'SUPPLEMENT_REQUESTS.json')
    access = {a['source_key']: a for f in ('primary_http', 'supplement_http')
              for a in read(OUT / f / 'ACCESS_MANIFEST.json')}
    old = {s['source_key']: s for s in frame['sources']}
    catalog = {}
    for key in sorted({k for s in specs for k in s['source_keys']}):
        if key in followup['examined_primary_evidence']:
            a = copy.deepcopy(followup['examined_primary_evidence'][key])
            snapshot = PRIOR / a['snapshot_path']
            assert sha(snapshot) == a['snapshot_sha256']
            catalog[key] = {
                'source_key': key, 'publisher': 'Meta Platforms (issuer filing via SEC)' if key.startswith('meta_') else 'NBC',
                'title': {'meta_proxy':'Meta 2022 definitive proxy statement', 'meta_10k':'Meta 2021 Form 10-K',
                          'voice_nbc_correct':'The Voice Season 22 Coaches Revealed', 'voice_nbc_performance':'The Voice coaches perform Havana'}[key],
                'url': a['requested_url'], 'access_utc': a['access_utc'],
                'publication_date': {'meta_proxy':'2022-04-08','meta_10k':'2022-02-02',
                                     'voice_nbc_correct':'2022-05-16','voice_nbc_performance':'2022-09-14'}[key],
                'effective_scope': '2021 entire calendar year' if key.startswith('meta_') else 'The Voice Season 22',
                'examined_locator': a['examined_locator'], 'examined_proposition': a['examined_proposition'],
                'snapshot_path': str(snapshot.relative_to(ROOT)), 'snapshot_sha256': sha(snapshot),
                'permission_basis': a['permission_basis'], 'snapshot_limitation': None,
                'examination_method': 'Actual primary body examined in prior authorized followup; immutable snapshot reused',
                'human_examination_claimed': False,
            }
            continue
        a = access[key]
        assert a['http_status'] in (200, 403)
        snapshot = OUT / a['snapshot_path']
        assert sha(snapshot) == a['snapshot_sha256']
        s = copy.deepcopy(requests[key])
        s.update(source_key=key, access_utc=a['access_utc'],
            publication_date=old.get(key, {}).get('publication_date'),
            effective_scope=LOCATORS[key][1], examined_locator=LOCATORS[key][0],
            snapshot_path=str(snapshot.relative_to(ROOT)), snapshot_sha256=sha(snapshot),
            snapshot_limitation=None, permission_basis=a['permission_basis'],
            examination_method='Actual primary response body examined by trusted unblinded assistant',
            human_examination_claimed=False)
        if key == 'FRANCE2017':
            s['publisher']='Conseil constitutionnel, official Legifrance publication'
            s['title']='Decision 2017-171 PDR, 10 May 2017'
        if key in ('OSCARS2020','MW2022','FRANCE2017'):
            assert a['http_status'] == 403
            proof = OUT / ('web_01.json' if key == 'OSCARS2020' else 'web_03.json')
            s.update(snapshot_path=None, snapshot_sha256=None, permission_basis=None,
                snapshot_limitation='Direct archival HTTP request returned 403; actual publisher body read through web open/find. Saved tool transcript is access evidence, not original page bytes.',
                examination_method='Actual publisher body via web open/find, not search snippet',
                access_proof_path=str(proof.relative_to(ROOT)), access_proof_sha256=sha(proof),
                failed_http_proof_path=str(snapshot.relative_to(ROOT)), failed_http_proof_sha256=sha(snapshot))
        elif key.startswith('WIMBLEDON'):
            # Accessed PDF is a technical cache, not a claimed republication licence.
            proof=OUT/'source_limitations'/f'{key}.json';proof.parent.mkdir(exist_ok=True)
            data={'source_key':key,'url':s['url'],'access_utc':s['access_utc'],
                'limitation':'PDF footer explicitly restricts reproduction without written permission. No publisher permission was obtained or asserted.',
                'access_cache_path':s['snapshot_path'],'access_cache_sha256':s['snapshot_sha256'],
                'examined_locator':s['examined_locator'],'public_primary_body_examined':True}
            proof.write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
            s.update(snapshot_path=None,snapshot_sha256=None,permission_basis=None,
                snapshot_limitation=data['limitation'], access_proof_path=str(proof.relative_to(ROOT)),
                access_proof_sha256=sha(proof),access_cache_path=data['access_cache_path'],
                access_cache_sha256=data['access_cache_sha256'])
        else:
            assert a['http_status']==200 and a['response_complete'] is True
        if key in ('MARIO_IR_GLOBAL','MOROCCO_CAF'):
            s['publication_date']={'MARIO_IR_GLOBAL':'2017-10-31','MOROCCO_CAF':'2025-02-05'}[key]
        if key=='MOROCCO_CAF':
            s['source_caution']='Opening quarter-final statistic has imprecise unrelated wording; admission proposition is the explicit Morocco historical-first clause, not that statistic.'
        s['publication_date_precision']='day' if s['publication_date'] else 'unknown; not inferred from HTTP Last-Modified or access time'
        catalog[key]=s
    return catalog

def benchmarks(specs, frame):
    frozen = read(OUT/'TRUTH_FREEZE.json')
    assert sha(OUT/'FACT_SPECIFICATIONS.json')==frozen['independent_truth_sha256']
    inputs=read(OUT/'BENCHMARK_RAW_COMPARISON_INPUT.json')
    assert dt.datetime.fromisoformat(inputs['access_utc'])>dt.datetime.fromisoformat(frozen['frozen_at_utc'])
    source={r['parent_id']:r for r in inputs['records']}
    records=[]
    for s in specs:
        uid=s['unit_id'];pid=uid.split('#')[0];r=copy.deepcopy(source[pid]);ordn=int(uid[-3:])
        raw=r['benchmark_answer_original']; component=raw
        if pid in ('rgb:en_int:16','rgb:en_int:22','rgb:en_int:68','rgb:en_int:77'):
            # Keep original component slots, even when the benchmark reverses their semantics.
            line=(ROOT/r['raw_path']).read_bytes().splitlines()[r['raw_position_1based']-1]
            gold=json.loads(line)
            r['raw_component_fields_original']={k:gold[k] for k in ('asnwer1','answer2')}
            component=gold['asnwer1' if ordn==1 else 'answer2']
        status='BENCHMARK_MATCH'; explanation='Raw value agrees with independently frozen truth at the specified precision.'
        if uid=='rgb:en_int:16#c002':
            status='BENCHMARK_STALE_OR_WRONG';explanation='Original second slot is Just Like That; the 2022 official Song of the Year winner is Leave the Door Open. No independent benchmark value was used to set the year or truth.'
        elif pid=='rgb:en_int:22':
            status='BENCHMARK_STALE_OR_WRONG';explanation='Parent contains both correct names but named component fields reverse the original question order (men, then women). Preserve the wrong slot assignment instead of silently reordering.'
        elif uid=='rgb:en_int:68#c002':
            status='BENCHMARK_STALE_OR_WRONG';explanation='Matt Bettinelli-Olpin alone omits credited co-director Tyler Gillett; the requested complete directing set has two people.'
        elif uid=='rgb:en_refine:1#c001':
            status='BENCHMARK_UNCLEAR';explanation='Raw answer medical may be a compressed genre label; independently supported labels are medical drama and broadcaster coarse Drama. No unrecorded expansion of the raw benchmark is made.'
        r.update(unit_id=uid, component_mapping='Original query component order; raw asnwer1/answer2 fields' if pid.startswith('rgb:en_int:') else 'Whole raw answer belongs to the single component',
            benchmark_component_value_original=component, independent_answer=s['answer'],
            comparison=status, explanation=explanation, truth_specification_sha256=frozen['independent_truth_sha256'])
        if uid=='rgb:en_refine:76#c001':r['explanation']='Raw 48 matches 48 megapixels in the query context; it does not describe default 12 MP output.'
        r['record_sha256']=record_hash(r);records.append(r)
    return records

def build():
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    auth=read(OUT/'AUTHORIZATION.json');frame=read(BASE/'review_data.json');state=read(BASE/'REVIEW_STATE.json')
    assert auth['T0_utc']==frame['activation']['T0_utc']==T0
    assert sha(BASE/'CP1_batch50_screening.md')==auth['human_form_sha256']
    specs=read(OUT/'FACT_SPECIFICATIONS.json');specmap={s['unit_id']:s for s in specs}
    follow=read(PRIOR/'FOLLOWUP_RESULTS.json');old_units={u['unit_id']:u for u in read(BASE/'REVIEW_ASSISTANT_RECORDS.json')['units']}
    old_components={c['component_id']:c for c in frame['components']}
    sources=make_sources(specs,follow,frame);comparisons=benchmarks(specs,frame);benchmap={r['unit_id']:r for r in comparisons}
    followmap={r['unit_id']:r for r in follow['results']}
    # Canonical identity/grouping uses only the pre-existing question projection, never gold answers.
    aliases=[
        ('rgb:en_refine:225#c001','rgb:en_int:63#c001','Same male 2023 Patriot League Lacrosse championship date target'),
        ('rgb:en_refine:117#c001','rgb:en_int:33#c001','Same US August 2022 unemployment target; neither original specifies a different vintage'),
        ('rgb:en_refine:265#c001','rgb:en_int:84#c001','Same Hasbro CEO T0 factual target'),
        ('rgb:en_refine:25#c001','rgb:en_int:99#c001','Exact same Jessie Diggins Beijing 2022 complete medals question'),
        ('rgb:en_refine:61#c001','rgb:en_int:23#c002','Same Wimbledon 2023 women singles title'),
        ('rgb:en_refine:140#c001','rgb:en_int:35#c001','Same Susie Wallis actor-role relation'),
        ('rgb:en_refine:115#c001','rgb:en_int:96#c001','Identical FromSoftware stake question; canonical scope still ambiguous'),
        ('rgb:en_refine:45#c001','rgb:en_int:16#c001','Same 2022 Grammy Album of the Year title'),
        ('rgb:en_refine:62#c001','rgb:en_int:22#c001','Same Wimbledon 2022 men singles title'),
        ('rgb:en_refine:60#c001','rgb:en_int:22#c002','Same Wimbledon 2022 women singles target; does not assert grammatical repair is admissible'),
        ('rgb:en_refine:257#c001','rgb:en_int:77#c001','Same original LLaMA training organization'),
        ('rgb:en_refine:239#c001','rgb:en_int:68#c001','Identical unqualified Scream VI release target; canonical itself is scope-ambiguous'),
        ('rgb:en_refine:251#c001','rgb:en_int:74#c001','Same unanchored new Pinterest CEO target; event remains unspecified'),
    ]
    edges=[]
    for alias,canonical,basis in aliases:
        assert canonical.encode()<alias.encode()
        edges.append({'left':alias,'right':canonical,'type':'EQUIVALENT_FACT','basis':basis,'status':'ASSISTANT_CONFIRMED_QUERY_PROJECTION_ONLY','outside_batch_truth_screening':False})
    for p in frame['batch']:
        cs=p['component_ids']
        for c in cs[1:]:edges.append({'left':cs[0],'right':c,'type':'SAME_SOURCE_PARENT','basis':'Same original source parent; excluded siblings retain family links','status':'STRUCTURAL_CONFIRMED'})
    edges.append({'left':'rgb:en_fact:74#c001','right':'rgb:en_fact:64#c001','type':'SAME_DECISIVE_EVENT','basis':'92nd Academy Awards ceremony; original 2020 ceremony interpreted consistently with human review','status':'ASSISTANT_CONFIRMED'})
    # Retain other original grouping proposals transparently; don't turn uncertain episodes into confirmed edges.
    edgekeys={(e['left'],e['right']) for e in edges}
    proposals=[e for e in frame['edges'] if (e['left'],e['right']) not in edgekeys and (e['right'],e['left']) not in edgekeys]
    union={}
    def find(x):
        union.setdefault(x,x)
        if union[x]!=x:union[x]=find(union[x])
        return union[x]
    def merge(a,b):
        a,b=find(a),find(b);small,large=sorted((a,b),key=lambda x:x.encode());union[large]=small
    for e in edges:merge(e['left'],e['right'])
    aliasmap={a:c for a,c,_ in aliases}
    remaining={
      'rgb:en_refine:244#c001':('NO_AUTHORITATIVE_TRUTH','Direct primary records confirming the requested first actual broadcast have not been obtained after retained NBC/other primary attempts. Canadian planned scheduling and a final-season announcement do not establish the actual NBC premiere or recover the original region/channel.'),
      'rgb:en_refine:285#c001':('AMBIGUOUS_SCOPE','Katie Koch appointment/current biography can be verified, but the original new-CEO event is not identified. Replacing it with a T0 current-office-holder question changes the requested relation; the current page is not a T0 snapshot.'),
      'rgb:en_int:74#c001':('AMBIGUOUS_SCOPE','Bill Ready appointment dated June 29, 2022 is verified. Original new CEO does not specify that transition; no silent substitution of T0 state for the original event.'),
      'rgb:en_int:74#c002':('AMBIGUOUS_SCOPE','Twitter/X entity and the new-CEO transition remain undefined. Linda Yaccarino resignation is directly available; an old appointment cannot establish the original target or T0 office holder. No inference of a vacant role from missing evidence.'),
      'rgb:en_refine:295#c001':('AMBIGUOUS_SCOPE','Apple Vision Pro naming is directly supported in 2026 primary material, but the record does not recover the originally intended headset/product scope and its T0 binding. This is a scope limitation, not evidence that another Apple headset exists.'),
      'rgb:en_refine:238#c001':('AMBIGUOUS_SCOPE','Original planned December 22 date and later Part One early schedule December 21 19:00 PST (= December 22 03:00 UTC) are preserved. A December 26 now-streaming report does not establish the exact first instant. Original announcement versus actual release, cut and timezone are not recovered.'),
      'rgb:en_refine:209#c001':('AMBIGUOUS_SCOPE','Season 19 (2026) and Season 20 (announced for 2027) both use Evolution. Equal titles do not identify the original new season or its decisive episode; original scope cannot silently become the 2022 premiere.'),
    }
    units=[];truths=[];wordings=[]
    for h in state['units']:
        oldid=h['unit_id'];uid='rgb:en_refine:25#c001' if oldid=='rgb:en_refine:25#NO_COMPONENT' else oldid
        old=old_units[oldid];p=old['parent_assistant_notes'];c=copy.deepcopy(old_components.get(uid))
        if uid=='rgb:en_refine:25#c001':
            c={'component_id':uid,'parent_source_id':p['source_id'],'batch_rank':20,'component_ordinal':1,
               'original_query':p['original_query'],'proposed_wording':p['original_query'],
               'reference_scope':'Complete bounded medal set for Jessie Diggins at Beijing 2022',
               'wording_change_reason':'Versioned structure correction: complete bounded set is one atomic factual request; no medal selected retrospectively.'}
        u={'unit_id':uid,'historical_review_unit_id':oldid,'parent_id':h['parent_id'],'batch_rank':p['processing_rank'],
           'zero_component':c is None,'original_query':p['original_query'],
           'human_review':{k:h[k] for k in ('human_decision','problem_or_change','reviewer','actual_review_date','received_utc')},
           'assistant_responsible':'Codex trusted unblinded research controller','assistant_completed_utc':now,
           'canonical_component_id':aliasmap.get(uid,uid if c else None),'family_id':find(uid) if c else None,
           'historical_proposed_component':c, 'human_primary_examination':None}
        if uid in specmap:
            s=specmap[uid];wording=c['proposed_wording']
            # One answer-free wording is linked to the truth record by exact bytes.
            whash=hashlib.sha256(wording.encode('utf-8')).hexdigest()
            tr={'unit_id':uid,'question_wording':wording,'question_wording_sha256':whash,
                'required_proposition':s['required'],'independent_answer':s['answer'],
                'aliases_and_precision':s['precision'],'scope':s['scope'],'answer_type':s['answer_type'],
                'stratum':s['stratum'],'source_keys':s['source_keys'],
                'source_provenance_sha256':{k:record_hash(sources[k]) for k in s['source_keys']},
                'benchmark_comparison_record_sha256':benchmap[uid]['record_sha256'],
                'independent_truth_frozen_before_benchmark':True,'truth_freeze':read(OUT/'TRUTH_FREEZE.json'),
                'assistant_examiner':u['assistant_responsible'],'assistant_recorded_utc':now,
                'reviewer_discoveries_forbidden_from_natural_corpus':True}
            checks={'atomicity':'COMPLETE','duplicates':'CANONICAL_WITH_PROJECTION_ALIASES_RETAINED',
                'family':'BATCH_COMPONENT_AND_QUERY_LINKS_COMPLETE_FULL_FRAME_NOT_FROZEN',
                'exposure':'NO_PRIOR_EXECUTED_OR_RESERVED_TARGET_OVERLAP_IN_EXISTING_REGISTER',
                'answer_free_wording':'COMPLETE','conflicts':'RESOLVED_AT_REQUIRED_PROPOSITION',
                'stratum':s['stratum'],'remaining_450_truth_processing':False}
            if uid=='rgb:en_fact:72#c001':
                u['human_primary_examination']={'reviewer':h['reviewer'],'actual_review_date':h['actual_review_date'],
                    'review_date_precision':'day from submitted human review, not inferred click timestamp',
                    'statement':'我已经手动点击"原始来源入口与定位"链接并索引到了任天堂英国页面，页面确实明确显示Super Mario Odyssesy这款游戏的Release Date确实显示为27/10/2017',
                    'evidence_reference':'User statement and attached Nintendo page screenshot in this chat, preceding record 27; original temporary image is unavailable locally and no image hash is invented.',
                    'examined_required_proposition':True,'source_key':'MARIOODYSSEY'}
            u.update(assistant_disposition='FACT_VERIFIED',assistant_recommendation='ADMIT_AFTER_REAL_HUMAN_SOURCE_EXAMINATION',
                technical_checks=checks,truth_record_sha256=record_hash(tr),benchmark_comparison=benchmap[uid]['comparison'],
                primary_reason=None,formal_status='PASS' if human_source_gate(u) else 'PENDING_SCREEN',
                remaining_owner_action=None if human_source_gate(u) else 'Actual human primary-source examination/confirmation; date and identity, plus final decision for previously pending records 6 and 35. No assistant lookup remains assigned.')
            tr['human_primary_examination']=u['human_primary_examination'];tr['record_sha256']=record_hash(tr)
            u['truth_record_sha256']=tr['record_sha256'];truths.append(tr)
            wordings.append({'component_id':uid,'question':wording,'question_wording_sha256':whash,
                'status':'SCREENING_PREPARATION_ONLY_NOT_FROZEN_OR_DISPATCHABLE'})
        else:
            followresult=followmap.get(oldid)
            if uid in aliasmap:
                reason='DUPLICATE_ALIAS';explanation=next(t for a,_,t in aliases if a==uid)
            elif oldid in remaining:
                reason,explanation=remaining[oldid]
            elif followresult:
                reason='AMBIGUOUS_SCOPE';explanation=followresult['assistant_explanation']
            else:
                reason=old.get('exclusion_reason') or p.get('proposed_reason') or 'HUMAN_NOT_ADOPTED'
                explanation=h['problem_or_change'] or p.get('issue_zh') or 'Inherited actual human non-adoption; preserved without unnecessary new source lookup.'
            u.update(assistant_disposition='DUPLICATE_ALIAS' if reason=='DUPLICATE_ALIAS' else 'EXCLUSION_DISPOSITION',
                assistant_recommendation='EXCLUDE_PRE_RUN',primary_reason=reason,explanation=explanation,
                exclusion_is_inherited_human_decision=h['human_decision']=='不采纳',
                formal_status='EXCLUDED' if h['human_decision']=='不采纳' else 'PENDING_SCREEN',
                remaining_owner_action=None,
                proposed_terminal_status='EXCLUDED_PRE_RUN',
                exclusion_activation='Inherited human non-adoption' if h['human_decision']=='不采纳' else 'Assistant completed disposition; preserved separately from original pending human label. Apply at authorized full-frame adjudication/freeze.',
                diagnostic_evidence_keys=followresult.get('evidence_keys',[]) if followresult else [])
            if uid=='rgb:en_refine:25#c001':u['correction']='MULTIPART_UNSPLITTABLE revoked for structure; single complete medals component is nevertheless a duplicate alias, not an extra candidate.'
            if oldid in remaining and oldid!='rgb:en_refine:244#c001':u['secondary_reasons']=['NO_AUTHORITATIVE_TRUTH_FOR_ORIGINAL_SCOPE']
        u['record_sha256']=record_hash(u);units.append(u)
    parents=[]
    for p in frame['batch']:
        us=[u for u in units if u['parent_id']==p['source_id']]
        parents.append({'parent_id':p['source_id'],'batch_rank':p['processing_rank'],
            'original_query':p['original_query'],'raw_file':p['source_file'],'raw_file_sha256':p['raw_file_sha256'],
            'raw_position_1based':p['raw_position'],'raw_line_sha256_including_delimiter':p['raw_line_sha256_including_delimiter'],
            'component_ids':[u['unit_id'] for u in us if not u['zero_component']],
            'zero_component_reason':'RESERVED_FAMILY' if not p['component_ids'] and p['processing_rank']==36 else None,
            'historical_human_review_ids':[u['historical_review_unit_id'] for u in us],
            'assistant_closeout_complete':True,'component_dispositions':{u['unit_id']:u['assistant_disposition'] for u in us}})
    diagnostic={'prior_evidence':follow['examined_primary_evidence'],
                'source_base_relative_to_workspace':str(PRIOR.relative_to(ROOT)),
                'previous_results':follow['results'], 'last_seven_dispositions':remaining,
                'current_additional_access':read(OUT/'supplement_http/ACCESS_MANIFEST.json'),
                'failed_blacklist_official_search_evidence':'web_07.json',
                'original_pending_human_labels_preserved':True,'no_global_frame_freeze':True}
    grouping={'confirmed_edges':edges,'historical_unconfirmed_edges_retained':proposals,
        'candidate_family_ids':{u['unit_id']:u['family_id'] for u in units if u['assistant_disposition']=='FACT_VERIFIED'},
        'full_frame_grouping_frozen':False,'query_projection_sha256':sha(BASE/'review_data.json'),
        'morocco_decisive_episode':'Quarter-final qualification to semi-final in Qatar 2022, distinct from prior final and group-draw targets; entire tournament is not one decisive episode.',
        'different_editions':'92nd Oscars vs previously executed 93rd/94th/95th; Grammy 64th vs 65th; Wimbledon 2022 vs 2023; US Open 2020/2021 vs prior 2022. Same source/entity alone is not an exposure edge.',
        'unresolved_outside_links':[{'left':'rgb:en_int:74#c002','right':'rgb:en_refine:228#c001','reason':'New CEO transition versus current CEO state; cannot collapse materially undefined scopes.'}],
        'development_exposure':'All 49 nonreserved substantively inspected batch parents, their variants and families are development-exposed. This chat is a trusted unblinded controller and cannot be reused as a blind experimental Agent.'}
    required=[]
    for u in units:
        if u['assistant_disposition']=='FACT_VERIFIED' and not human_source_gate(u):
            s=specmap[u['unit_id']]
            required.append({'unit_id':u['unit_id'],'batch_rank':u['batch_rank'],
                'prior_human_decision':u['human_review']['human_decision'],
                'question':old_components[u['unit_id']]['proposed_wording'],
                'independent_answer':s['answer'],'sources':[{'source_key':k,'url':sources[k]['url'],'locator':sources[k]['examined_locator']} for k in s['source_keys']],
                'reviewer':None,'actual_review_date':None,'primary_source_examined':None,
                'confirmed_required_proposition':None,'final_human_decision':None,
                'note':'Fill only after actual primary examination; existing batch review remains untouched. No assistant-generated reviewer/time or automatic checkbox approval.'})
    summary={'version':'cp1-first50-closeout-r005','created_utc':now,'T0_utc':T0,
        'authorization':auth,'scope':'First 50 only; no selection, experiment dispatch, other 450 truth screening or model calls',
        'assistant_closeout_complete':True,'assistant_unassigned_pending_units':0,
        'parents':len(parents),'components':sum(not u['zero_component'] for u in units),
        'zero_component_parents':sum(u['zero_component'] for u in units),'historical_review_units':len(units),
        'human_original_decision_counts':state['human_decision_counts'],
        'assistant_disposition_counts':dict(Counter(u['assistant_disposition'] for u in units)),
        'candidate_truth_units':len(truths),'candidate_parent_count':len({t['unit_id'].split('#')[0] for t in truths}),
        'candidate_family_count_provisional':len({u['family_id'] for u in units if u['assistant_disposition']=='FACT_VERIFIED'}),
        'candidate_strata':dict(Counter(s['stratum'] for s in specs)),
        'benchmark_comparison_counts':dict(Counter(r['comparison'] for r in comparisons)),
        'formal_PASS_components':sum(u['formal_status']=='PASS' for u in units),
        'inherited_human_EXCLUDED_units':sum(u['formal_status']=='EXCLUDED' for u in units),
        'assistant_new_exclusion_dispositions_pending_formal_activation':sum(u['assistant_disposition']!='FACT_VERIFIED' and u['formal_status']=='PENDING_SCREEN' for u in units),
        'candidate_units_requiring_actual_human_source_confirmation':len(required),
        'formal_eligibility_complete':False,'full_frame_frozen':False,
        'selection_authorized':False,'real_dispatch_enabled':False,
        'human_source_gate_requirement':{'path':'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md','section':'5',
            'text':'A human screener must establish each admitted component\'s answer from an authoritative primary record; tool-assisted discovery alone is not human approval.'},
        'human_form_unchanged_sha256':sha(BASE/'CP1_batch50_screening.md'),
        'legacy_r003_state':'Historical receipt state only; current assistant closeout status is in this versioned overlay. No old builder or automatic legacy sync was run.'}
    write('SOURCE_EVIDENCE_CATALOG.json',sources);write('BENCHMARK_COMPARISONS.json',comparisons)
    write('TRUTH_RECORDS.json',truths);write('QUESTION_WORDINGS.json',wordings)
    write('UNIT_LEDGER.json',units);write('PARENT_LEDGER.json',parents)
    write('FAMILY_AND_EXPOSURE_AUDIT.json',grouping);write('PENDING_ADJUDICATIONS.json',diagnostic)
    write('COMPONENT_REGISTRY_REVISION.json',{'before_components':57,'after_components':58,'before_zero_component_parents':2,'after_zero_component_parents':1,
        'historical_review_units_unchanged':59,'changes':[{'parent_id':'rgb:en_refine:25','batch_rank':20,'old_review_id':'rgb:en_refine:25#NO_COMPONENT',
        'new_component_id':'rgb:en_refine:25#c001','new_component_wording':next(u['original_query'] for u in units if u['batch_rank']==20),
        'structural_reason':'Complete bounded medals set is a single factual request. Correction does not select only one medal.',
        'canonical_id':'rgb:en_int:99#c001','status':'DUPLICATE_ALIAS','sealed_originals_unchanged':True}]})
    if not (OUT/'HUMAN_SOURCE_CONFIRMATION.json').exists():
        write('HUMAN_SOURCE_CONFIRMATION.json',{'status':'UNFILLED_PRIMARY_EXAMINATION_RECEIPT','existing_record_26_proof_reused':True,'units':required})
    write('CLOSEOUT_STATE.json',summary)
    render_report(summary,units,specmap,sources,comparisons)
    return summary

def render_report(summary,units,specmap,sources,comparisons):
    esc=lambda s:html.escape(str(s))
    title='CP1 首批50条：助手收尾报告'
    rows=[]
    for u in units:
        answer=specmap.get(u['unit_id'],{}).get('answer','—')
        if isinstance(answer,list):answer=' + '.join(answer)
        links=''
        if u['unit_id'] in specmap:
            links='<br>'.join(f'<a href="{esc(sources[k]["url"])}">{esc(k)}</a>：{esc(sources[k]["examined_locator"])}' for k in specmap[u['unit_id']]['source_keys'])
        outcome={'FACT_VERIFIED':'事实已核实；候选材料齐备','DUPLICATE_ALIAS':'重复别名；不增加候选','EXCLUSION_DISPOSITION':'不采纳处理结论'}[u['assistant_disposition']]
        formal={'PASS':'PASS（已有真实人工来源确认）','EXCLUDED':'继承人工不采纳','PENDING_SCREEN':'待正式登记（助手处理已完成）'}[u['formal_status']]
        reason=u.get('explanation','')
        if u['assistant_disposition']=='FACT_VERIFIED':reason=specmap[u['unit_id']]['precision']
        rows.append(f'<tr><td>{u["batch_rank"]}<br>{esc(u["unit_id"])}</td><td>{esc(u["human_review"]["human_decision"])}</td><td>{esc(outcome)}<br>{esc(u.get("primary_reason") or "")}</td><td>{esc(answer)}<br>{esc(reason)}</td><td>{links}</td><td>{esc(formal)}<br>{esc(u.get("benchmark_comparison", ""))}</td></tr>')
    mismatch=[r for r in comparisons if r['comparison']!='BENCHMARK_MATCH']
    bm=''.join(f'<li>{esc(r["unit_id"])}：{esc(r["benchmark_component_value_original"])} → {esc(r["independent_answer"])}。{esc(r["explanation"])}</li>' for r in mismatch)
    content=f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{title}</title>
    <style>body{{font-family:system-ui,sans-serif;margin:32px;color:#17202a}}p{{max-width:1050px;line-height:1.6}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{border:1px solid #cbd5e1;padding:9px;vertical-align:top}}th{{background:#e8eef5;position:sticky;top:0}}a{{color:#0759a1}}li{{margin:10px 0;max-width:1200px}}.box{{background:#eef5ef;padding:15px}}</style>
    <h1>{title}</h1><p class="box">助手范围内的收尾已完成。50条原始记录全部有处理记录，登记修订后为58个组件和1个零组件记录，历史人工审核单元仍为59。22个候选单元的来源、独立真值、答案精度、资格检查及benchmark比较已补齐；其余37个单元均有不采纳或重复处理结论。</p>
    <p>原人工记录20项可采纳、22项不采纳、17项待核实完整保留。17项待核实已由助手处理：2项事实核实成功（第6、35条），4项重复别名（第8、20、30、33条），10项范围不明，1项未取得适用的直接原始真值（第25条）。其中最后7个待核实单元已给出逐项处理理由，不再留给助手循环查询。</p>
    <p>第20条的零组件判断已在单独修订记录中纠正；但修订出的奖牌集合与rgb:en_int:99#c001完全重复，所以不能增加抽样机会。原封存登记及人工表均未改写。</p>
    <p>正式PASS为{summary['formal_PASS_components']}（第26条已有你的任天堂页面查阅陈述），其他21个候选仍需真实人工来源查阅确认；第6、35条还需最终采纳结论。助手不会填写虚构的人工姓名、查阅时间或来源确认。原有22项人工不采纳已保留，另15项助手不采纳结论留在独立处置记录，尚未冒充人工最终裁决。</p>
    <p>这是协议§5的明确要求：<q>A human screener must establish each admitted component's answer from an authoritative primary record; tool-assisted discovery alone is not human approval.</q> 本报告每项均给出具体原始页面与定位，只需核对这些候选，不需重新审核全部50条。待填的来源确认字段在<a href="HUMAN_SOURCE_CONFIRMATION.json">HUMAN_SOURCE_CONFIRMATION.json</a>。</p>
    <p>候选暂归18个family（尚未冻结完整500条框架），分层U=1、H=21。此分层与资格判断均未参考Agent结果或检索表现。不会将筛查材料加入冻结自然语料，也不会把本聊天用作盲实验Agent。</p>
    <h2>原始benchmark差异</h2><p>比较结果：17项匹配、4项错误或不完整、1项精度不明确。先冻结独立真值，后读取原始benchmark；原始答案均按原字节来源及组件顺序保留。差异本身不决定是否采纳。</p><ul>{bm}</ul>
    <h2>逐项处理与具体来源</h2><table><thead><tr><th>条目与组件</th><th>原人工结论</th><th>助手处理</th><th>独立答案／处理理由</th><th>原始来源及定位</th><th>正式状态／比较</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
    <h2>完整性与边界</h2><p>T0保持2026-10-03T07:18:08.027012Z，协议v2.5未变。完整AppContainer预检和门禁已执行。保留失败访问证据；HTTP 200空页面不作真值，web正文访问记录与原始页面快照分别登记。温网PDF的复制限制和403页面的存档限制已记录，没有声称取得出版方复制许可。</p>
    <p>未抽样、未排名、未冻结完整候选框架、未处理其余450条真值、未派发实验、未调用模型。技术校验见<a href="VERIFICATION.json">VERIFICATION.json</a>；结构修订见<a href="COMPONENT_REGISTRY_REVISION.json">COMPONENT_REGISTRY_REVISION.json</a>；机器可读状态见<a href="CLOSEOUT_STATE.json">CLOSEOUT_STATE.json</a>。</p></html>'''
    (OUT/'CLOSEOUT_REPORT.html').write_text(content,encoding='utf-8')

if __name__=='__main__':
    result=build()
    print(json.dumps({k:result[k] for k in ('parents','components','zero_component_parents','candidate_truth_units','benchmark_comparison_counts','formal_PASS_components','candidate_units_requiring_actual_human_source_confirmation')},ensure_ascii=False))
