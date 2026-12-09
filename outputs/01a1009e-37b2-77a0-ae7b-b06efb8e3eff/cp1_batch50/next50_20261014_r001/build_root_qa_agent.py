"""Offline independent QA of root+D source-screening records; no benchmark IO."""
import datetime
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[3]
root_path=BASE/"ROOT_INDEPENDENT.json"
d_path=BASE/"AGENT_D_INDEPENDENT.json"
registry_path=BASE/"COMPONENTS_PRELOOKUP.json"
root=json.loads(root_path.read_text(encoding="utf-8-sig"))
d=json.loads(d_path.read_text(encoding="utf-8-sig"))
registry=json.loads(registry_path.read_text(encoding="utf-8-sig"))
units=root["records"]+d
supplement_path=BASE/"ROOT_SOURCE_SUPPLEMENT.json"
supplement=json.loads(supplement_path.read_text(encoding="utf-8-sig"))
supplement_by_id={x["unit_id"]:x["added_source_metadata"] for x in supplement["records"]}
blender_context_path=BASE/"sources/C_BLENDER_TIMESTAMP_CONTEXT.json"
blender_context=json.loads(blender_context_path.read_text(encoding="utf-8-sig"))
bindings=[]
relations=[]
for u in units:
    for s in u["source_metadata"]+supplement_by_id.get(u["unit_id"],[]):
        for path_key,hash_key in [
            ("access_metadata","access_metadata_sha256"),
            ("web_trace","web_trace_sha256"),
            ("date_metadata_path","date_metadata_sha256"),
            ("snapshot_path","snapshot_sha256"),
            ("extracted_text_path","extracted_text_sha256"),
            ("html_snapshot","html_sha256"),
            ("text_snapshot","text_sha256"),
        ]:
            if path_key not in s: continue
            path=Path(s[path_key])
            if not path.is_absolute(): path=ROOT/path
            actual=hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
            bindings.append(dict(unit_id=u["unit_id"],source_key=s["key"],binding=path_key,
                                 path=str(path),expected=s.get(hash_key),actual=actual,
                                 match=actual==s.get(hash_key)))
        if "access_metadata" in s:
            p=ROOT/s["access_metadata"]
            raw=json.loads(p.read_text(encoding="utf-8-sig"))
            relations.append(dict(unit_id=u["unit_id"],source_key=s["key"],type="access_metadata_identity",
                                  url_match=s["url"]==raw["url"],response_hash_match=s["response_sha256"]==raw["response_sha256"],
                                  access_time_match=s["access_utc"]==raw["access_utc"]))
        if "web_trace" in s:
            raw=json.loads((ROOT/s["web_trace"]).read_text(encoding="utf-8-sig"))
            relations.append(dict(unit_id=u["unit_id"],source_key=s["key"],type="web_read_trace_identity",
                                  url_match=s["url"]==raw["url"],actual_primary_body_read=raw.get("actual_primary_body_read"),
                                  context_limit="Trace retains short passage and locator; full body is not independently available in saved artifact."))

blank=lambda v: v is None or v=="" or v==[] or v=={}
human_violations=[]
for u in registry["components"]:
    for key in ("human_decision","human_note","human_primary_examination"):
        if not blank(u.get(key)):
            human_violations.append(dict(unit_id=u["unit_id"],field=key,value=u[key]))
for u in units:
    for key in ("human_decision","human_note","human_review","final_human_decision","human_reviewer","human_review_date"):
        if key in u and not blank(u[key]):
            human_violations.append(dict(unit_id=u["unit_id"],field=key,value=u[key]))
    if u.get("human_primary_examination") is True or u.get("formal_status")=="PASS":
        human_violations.append(dict(unit_id=u["unit_id"],field="human_or_PASS_claim",value=True))

findings=[
 dict(id="QA_BLENDER_CONTEXT_BINDING",priority="P2",unit_ids=["rgb:en_refine:91#c001"],status="DATE_SEMANTICS_RESOLVED_BINDING_ACTION_REMAINS",
      observed="C_BLENDER_TIMESTAMP_CONTEXT.json distinguishes published2022-08-05T08:00:49-07:00 from updated2022-08-04T07:50:19-07:00. The published instant matches JSONld2022-08-05T15:00:49+00:00. Context artifact currently carries access time and HTML snippets but no sourceURL/responseSHA binding.",
      reason="Aug4 is publisher update-field metadata, not a second release date. Published-date+Today supports Aug5 official project-release announcement, while exact demo/API launch instant remains unclaimed. The new context should be hash-bound to its actual source response for audit replay.",
      action="Add sourceURL, hash of the actual response used to extract the context, and context-file SHA to the current supplement/final source record. Do not copy an older response hash if the context came from a fresh response. Describe Aug5 as official initial project-release announcement, not precise model/demo/API launch instant; arXiv submission remains corroborating context only.",
      basis_paths=[str(blender_context_path),str(BASE/"sources/C_BLENDER_DATE_METADATA.json"),str(BASE/"sources/C_BLENDERPAPER.txt")]),
 dict(id="QA_GOOGLE_TRACE_CONTEXT",priority="P2",unit_ids=["rgb:en_fact:94#c001"],status="DOCUMENTATION_GAP_SCOPE_LOGIC_PASSES",
      observed="Both saved web traces quote CEO tenure sinceOct2015 but their retained short passage omits the person's name; locator/title metadata names SundarPichai. Direct HTTP fetches returned403, correctly disclosed separately from successful web-tool body examination.",
      reason="The2022continuous-tenure statement can cover2021 without changing original scope, but offline independent source rechecking cannot identify the named individual solely from the retained quote. This is a trace-context limitation, not evidence of a false answer.",
      action="If the existing successful web-tool body response is available, retain the exact short identity+tenure context naming SundarPichai or the actual response text, within permitted snapshot limits. Keep403response hashes labelled as failed access rather than truth snapshot hashes.",
      basis_paths=[str(BASE/"web_evidence/C_GOOG2021.json"),str(BASE/"web_evidence/C_GOOG2022.json")]),
]

case_checks=[
 dict(unit_ids=["rgb:en_fact:94#c001"],result="SCOPE_PASS_WITH_TRACE_LIMIT",note="U; explicit historical2021 retained. Google versusAlphabet distinguished.2022biography continuous since2015 supports year coverage; noT0substitution and no prior human clarification imported."),
 dict(unit_ids=["rgb:en_int:33#c001","rgb:en_int:33#c002"],result="PASS_AS_UNRESOLVED_SCOPE",note="Both independent_answer=null andAMBIGUOUS_SCOPE. First-publishedseasonalU3values are explicitly conditional, not final truth. No arbitrary first-release/vintage/adjustment adoption. Prior en_refine117 human acceptance not transferred."),
 dict(unit_ids=["rgb:en_refine:207#c001","rgb:en_refine:13#c001"],result="STRUCTURAL_EXCLUSION_PASS",note="No unnecessary truth lookup; prior-family rationale agrees source-safe structure audit."),
 dict(unit_ids=["rgb:en_refine:104#c001"],result="PASS",note="Issuer2022-05-10 acquisition announcement namesColdQuanta;2022-11-30 rebrand is separately scoped. Answer is transaction-time buyer, not current brand substitution. Deleting casual'recent' preserves the identified original transaction relation."),
 dict(unit_ids=["rgb:en_fact:6#c001"],result="HASH_BINDING_PASS",note="Official tournamentdrawPDF retained hash and WTAcompletedfinal text hash both match; no additional PDF content audit performed in this task."),
 dict(unit_ids=["rgb:en_int:39#c001","rgb:en_int:39#c002"],result="PASS_WITH_ACTUAL_PROCEEDINGS_SUPPLEMENT",note="July9-14 includesJuly9tutorials,July10-12mainconference,July13-14workshops; official proceedings archive confirms actual annualmeetingJuly2023/Toronto. PDFexactbytes hash and cover/chairlocators checked; thisQA did not independently rerender/reextractPDF content beyond parent recorded actual read."),
 dict(unit_ids=["rgb:en_refine:91#c001"],result="ANNOUNCEMENT_DATE_SEMANTICS_PASS_CONTEXT_BINDING_GAP",note="PublishedAug5PDT/UTC agreement plus issuer'Today releasing' supports official project announcement date. Aug4 is labelled updated inactualHTML. arXivsubmission is separate event; no exact release instant inferred."),
 dict(unit_ids=["rgb:en_refine:113#c001"],result="PASS_AS_UNRESOLVED_SCOPE",note="SOURCE_UNRESOLVED withnullanswer; employer undatedHeadOfDevelopment listing and2026organizerHeadOfFilm&TV biography not promoted to provenT0mostrecentappointment."),
 dict(unit_ids=["rgb:en_refine:294#c001"],result="PASS_AS_UNRESOLVED_SCOPE",note="AMBIGUOUS_SCOPE withnullanswer; market/configuration/generation not chosen and2025price observations not transferred toT0price."),
]
report=dict(version="cp1-root-independent-offline-qa-agent-r001",created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            inspected_root_records=len(root["records"]),inspected_d_records=len(d),
            scope="Offline QA only ofROOT10andD2records; no new searches, external body reads or benchmark files",
            input_hashes=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (root_path,d_path,registry_path,supplement_path,blender_context_path)],
            hash_bindings=bindings,all_bound_artifact_hashes_match=all(x["match"] for x in bindings),
            metadata_identity_checks=relations,
            all_metadata_urls_and_access_identities_match=all(x.get("url_match",True) and x.get("response_hash_match",True) and x.get("access_time_match",True) for x in relations),
            registered_human_fields_blank_count=sum(all(blank(u.get(k)) for k in ("human_decision","human_note","human_primary_examination")) for u in registry["components"]),
            human_field_violations=human_violations,prior_human_clarifications_borrowed=False,
            case_checks=case_checks,findings=findings,
            benchmark_read=False,new_source_lookup=False,prior_truth_read=False,records_mutated=False,formal_closeout_executed=False,
            limitations=["Successful web-tool reads represented by short trace excerpts cannot be independently reconstructed as full publisher bodies offline.","QA flags relate to current saved version; later corrections need a new report/version or acknowledgement, not silent mutation of this QA artifact."])
(BASE/"ROOT_QA_AGENT.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"root_records":len(root["records"]),"d_records":len(d),"hash_bindings":len(bindings),"all_hashes_match":report["all_bound_artifact_hashes_match"],"identity_checks_match":report["all_metadata_urls_and_access_identities_match"],"human_fields_blank":report["registered_human_fields_blank_count"],"human_violations":len(human_violations),"findings":len(findings)},ensure_ascii=False))
