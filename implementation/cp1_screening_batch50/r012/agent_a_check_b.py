import json
import hashlib
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path('D:/WKU_CIS/Advanced Artificial Intelligence')
OUT=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next50_20261014_r001'
P=OUT/'AGENT_B_INDEPENDENT.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
before=sha(P)
d=json.loads(P.read_text(encoding='utf-8'))
rs=d['records']
hash_checks=0
hash_errors=[]
for r in rs:
    assert r['benchmark_read'] is False
    assert r['human_decision'] is None and r['human_primary_examination'] is None
    assert r['real_dispatch_enabled'] is False
    for m in r['source_metadata']:
        for pk,hk in [('extracted_text_path','extracted_text_sha256'),('snapshot_path','snapshot_sha256'),('access_metadata','access_metadata_sha256')]:
            if pk in m:
                q=Path(m[pk]);q=q if q.is_absolute() else ROOT/q
                hash_checks+=1
                if not q.is_file() or sha(q)!=m[hk]:hash_errors.append({'unit_id':r['unit_id'],'source':m.get('key'),'path_field':pk})

findings=[
 {'id':'B_SCOPE_001','priority':'P1','unit_id':'rgb:en_refine:271#c001','global_rank':225,
  'title':'Actual event-start wording exceeds retained calendar evidence',
  'observed':'FACT_VERIFIED, independent_answer2023-07-28, proposed_wordingWhat was the start date; only July18 organizer future-calendar announcement is retained. The record itself states actual first-day occurrence was not independently corroborated.',
  'local_evidence_path':(OUT/'sources/B_225_county.txt').relative_to(ROOT).as_posix(),
  'locator':'Article datedJuly18,2023; headline2023DouglasCountyFairandRodeorunsJuly28-Aug6; futureconcert/ticket paragraphs. AGENT_B_INDEPENDENT record limitations[0].',
  'impact':'Assembler must not certify actual completed event date solely from pre-event schedule or hide this deficiency behind humanapproval.',
  'recommended_action':'For the original actual-start reading, useSOURCE_UNRESOLVED and null independent_answer, retain2023-07-28 as explicitly scheduled candidate. An explicit calendar-target interpretation, if justified underprotocol, must retain scheduled wording and its limitation; never silently convert announced schedule into actual occurrence.',
  'new_lookup_needed_for_current_deliverable':False},
 {'id':'B_SCOPE_002','priority':'P2','unit_id':'rgb:en_fact:93#c001','global_rank':226,
  'title':'Page update date recorded as publication date',
  'observed':'B_226_model metadata publication_date2025-02-27 corresponds to retained bodyLastupdatedon2025-02-27; original publication date is not established.',
  'local_evidence_path':(OUT/'sources/B_226_model.txt').relative_to(ROOT).as_posix(),
  'locator':'End-of-article Lastupdatedon2025-02-27.',
  'impact':'Publication, page-update, effective andaccessdates must remain distinct. This does not change the current AMBIGUOUS_SCOPE disposition.',
  'recommended_action':'In the new assembly normalizedmetadata, setpublication_date=null andlast_updated_date=2025-02-27, preserving originalsealedBfile.'},
 {'id':'B_SCOPE_003','priority':'P2','unit_id':'rgb:en_refine:123#c001','global_rank':238,
  'title':'Catalog metadata omits source key',
  'observed':'source_metadata[0] has valid catalog snapshot/accesspaths andhashes but lackskey, while allother source entries usekey.',
  'local_evidence_path':P.relative_to(ROOT).as_posix(),
  'locator':'rank238 source_metadata[0], iTuneslookupcollectionId1632268900.',
  'impact':'Assemblers that index metadata bykey can fail or render blank identifiers. Catalogbodyread must also remain distinguished from missing artist/label primaryproof.',
  'recommended_action':'Normalize missingkey toB_238_catalog in the newassembledrecord. Retain SOURCE_UNRESOLVED andno independent_answer; do notpromote directlyreadApplecatalog toartist/labelproof.'}
]

checks=[
 {'global_rank':221,'result':'PASS_PRESERVE_AMBIGUOUS_SCOPE','basis':'BothPS4original andPCport issuer records retained; PCdate explicitlyplanned ratherthan falselyactual.'},
 {'global_rank':222,'result':'PASS','basis':'iOSactual firstlaunch datedMay18,2023 andUSrollout; APIcontemporary staffannouncementMarch1,2023 pluslaterexplicitnameclarification retained.'},
 {'global_rank':223,'result':'PASS','basis':'MLBactualgame retrospective corroborates eventvenue; MLBballpark distinguishedfrommovie diamond.'},
 {'global_rank':230,'result':'PASS','basis':'Retained2022SOFTBALLTICKETS body states allseasontickets inreservedchairbacksections cost100USDperseat; independentanswerincludesseatcategory; different single-gameprices excluded.'},
 {'global_rank':231,'result':'PASS_HISTORICAL_U','basis':'January6,2022 Appleproxy statesChiefExecutiveOfficer sinceAugust2011 and2021tenthanniversary. Historical2021scope retained; not replacedwithT0.'},
 {'global_rank':232,'result':'PASS_COMPLETE_RECIPIENT_SETS','basis':'EconomicSciences pressreleaseawardlist includes Bernanke,Diamond,Dybvig andshared-equallystatement. Literature single recipientAnnieErnaux. Bothparentcomponents retained.'},
 {'global_rank':233,'result':'PASS','basis':'CBSactualepisodeS34E1AirDateSep21,2022 andParamountmatchingepisodeentry; earlierpremiereschedule not adopted.'},
 {'global_rank':235,'result':'PASS','basis':'2023RCRactualrace retrospective andNASCARseasonreview corroborate2022announced2023move; explicit2023scope retained.'},
 {'global_rank':236,'result':'PASS_QUALIFIED_INITIAL_RETAIL_SCOPE','basis':'AppleSep20,2019 actualonsalebody independentlysupportsannouncement/preorder/retail distinction; noall-country simultaneousclaim.'},
 {'global_rank':237,'result':'PASS_PRESERVE_AMBIGUOUS_SCOPE','basis':'Market/currencymissing andT0pricingunproven; failedHTTP200blockedbodies correctlyfalse andwebviews lack inventedcontenthash.'},
 {'global_rank':238,'result':'PASS_PRESERVE_SOURCE_UNRESOLVED','basis':'ActualcatalogreleaseDate retained withvalidJSONhash; artist/label404andwrongAppleMusicredirect explicitlynot proof; seeidentifiernormalizationfinding.'},
 {'global_rank':240,'result':'PASS','basis':'VSUofficialroster2021defensivecoordinator andGeorgiaTechSep29,2022 actualreturncaption supportnamedjob before2022return.'},
]
report={'version':'agent-b-scope-qa-from-a-v1','created_utc':datetime.now(timezone.utc).isoformat(),
        'role':'Trusted unblinded research-controller cross-review of retained independent sourcework',
        'input_path':P.relative_to(ROOT).as_posix(),'input_sha256':before,'input_component_count':len(rs),
        'input_disposition_counts':dict(Counter(r['assistant_disposition'] for r in rs)),
        'new_source_lookup_performed':False,'benchmark_read':False,'held_out_truth_read':False,
        'sealed_B_file_changed':sha(P)!=before,'source_artifact_hash_checks':hash_checks,'source_artifact_hash_errors':hash_errors,
        'human_fields_blank':True,'formal_closeout_executed':False,'real_dispatch_enabled':False,
        'findings':findings,'named_scope_checks':checks,
        'scope':'All24Bcomponents read; everyFACT_VERIFIED claim checked againstretained supportingbody sections. No externalresearch orbenchmarkused.'}
assert not report['sealed_B_file_changed'] and not hash_errors
q=OUT/'AGENT_B_SCOPE_QA_FROM_A.json';assert not q.exists();q.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'findings':len(findings),'material_disposition_findings':1,'hash_checks':hash_checks,'input_unchanged':True,'qa_sha256':sha(q)},ensure_ascii=False))
