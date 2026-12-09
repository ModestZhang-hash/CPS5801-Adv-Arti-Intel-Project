import pathlib,json,hashlib,datetime
base=pathlib.Path(__file__).resolve().parent
records={r["key"]:r for r in json.loads((base/"HTTP_CAPTURE_RESULTS.json").read_text(encoding="utf-8"))}
def f(name):
 p=base/name
 return {"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"bytes":p.stat().st_size}
sources=[]
for key,title,loc,description,kind,files in [
("LARA_RESULT_20221118","Mixed Martial Arts Bout Results — MotorCity Cage Fights 12","PDF p.1 top-right CITY/DATE/STATE/VENUE/EVENT NAME/PROMOTER; pp.1–3 completed bout results","监管机构正式赛果直接载明赛事名MotorCity Cage Fights 12、Detroit/Michigan、MotorCity casino、日期11/18/2022和promoter Carlos Llinas，另有13场结果；支持实际举办日期而非仅计划。","actual_results",["LARA_RESULT_20221118.pdf","LARA_RESULT_20221118.extracted.txt","LARA_RESULT_20221118-1.png"]),
("LARA_APPROVED_20221118","Approved Bouts — November 18, 2022, MotorCity Casino","PDF p.1 header and approved bout card","监管获批对阵表列明日期和场馆；只证明当日获批，不单独证明实际举办。视觉读取的13组对阵可与正式赛果对应。","sanctioned_schedule",["LARA_APPROVED_20221118.pdf","LARA_APPROVED_20221118.extracted.txt","LARA_APPROVED_20221118-1.png"])
]:
 h=records[key]
 sources.append({"source_key":key,"publisher":"Michigan Department of Licensing and Regulatory Affairs / Michigan Unarmed Combat Commission","title":title,"url":h["url"],"publication_date":None,"effective_or_event_date":"2022-11-18","access_utc":h["access_started_utc"],"access_ended_utc":h["access_ended_utc"],"locator":loc,"record_kind":kind,"evidence_description":description,"http_status":h["status"],"source_response_sha256":h["response_sha256"],"snapshot_files":[f(n) for n in files],"access_record":f(key+".access.json"),"human_examination":False,"snapshot_limitation":"Current research access to historical primary record, not a T0 webpage snapshot. Original PDF bytes retained. Human review not supplied by tool examination."})
out={
"version":"cp1-record305-regulator-recheck-r001",
"created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
"controller":"Trusted unblinded research controller; not an experimental Agent",
"unit_id":"rgb:en_refine:162#c001",
"global_rank":305,
"original_query":"When is MotorCity Cage Night XII?",
"T0_utc":"2026-10-03T07:18:08.027012Z",
"user_proposed_date":"2022-11-18",
"user_date_treated_only_as_search_hypothesis":True,
"prior_human_decision_preserved":"可采纳",
"source_verification_status":"REOPENED_PENDING_VERIFICATION",
"scope_of_this_subtask":"Regulator actual results and sanctioned schedule only; exact original brand-name linkage must be combined with venue/promoter evidence.",
"stratum_suggestion":"H",
"verified_regulator_event":{"event_name_as_recorded":"MotorCity Cage Fights 12","actual_date":"2022-11-18","venue":"MotorCity casino","city":"Detroit","state":"Michigan","promoter":"Carlos Llinas","event_status":"Occurred: official completed bout-result sheet records13 results, not simply a permit or schedule."},
"date_hypothesis_assessment":"Confirmed for the regulator's MotorCity Cage Fights 12 event; do not claim the exact original Night XII label is verbatim in the regulator record.",
"reference_answer_for_original_component":None,
"suggested_decision_for_original_component":"待核实",
"reason":"The regulator source independently establishes actual date and edition12, but its title is Cage Fights12 rather than Cage Night XII. This subtask did not independently obtain the venue/promoter bridge between those labels. Combine with an exact-title responsible-party listing before revising the original component recommendation.",
"unresolved":["Bridge the original label MotorCity Cage Night XII to the regulator event MotorCity Cage Fights12 using a directly examined venue/promoter primary record; the Roman numeral equivalence is straightforward, but the Night/Fights title difference must be disclosed."],
"may_support_revised_acceptance_if_combined":"If another task's directly examined venue/promoter record identifies MotorCity Cage Night XII on18November2022 at MotorCity Casino and/or matches the card/promoter, this actual-results primary record resolves the planned-versus-held issue; exact date aliases can then be proposed for human re-review.",
"sources":sources,
"alias_capture":{"source_key":"LARA_APPROVED_ASHX_20221118","url":records["LARA_APPROVED_ASHX_20221118"]["url"],"pdf":f("LARA_APPROVED_ASHX_20221118.pdf"),"same_bytes_as_approved_pdf":records["LARA_APPROVED_ASHX_20221118"]["response_sha256"]==records["LARA_APPROVED_20221118"]["response_sha256"]},
"short_source_excerpt":"MotorCity Cage Fights 12 | DATE 11/18/2022 | VENUE MotorCity casino",
"render_review":{"examiner":"Codex tool-assisted source review, not human","pdf_pages_rendered_and_viewed":["LARA_RESULT_20221118.pdf p.1","LARA_APPROVED_20221118.pdf p.1"],"note":"Result header and first4 completed bout rows visually legible; full3-page result text directly read via web tool. Approved card scanned text does not extract fighter names, so full card checked visually instead.","nonblocking_render_warnings":["No display font for Symbol/ArialUnicode","MyriadPro-Regular substituted Helvetica for result form","Can't get Fields array"],"not_a_fill_or_edit":"Only source viewing/rendering; no PDF fields changed."},
"failed_web_attempts":[{"file":f("web_005_approved_and_results_search.json"),"reason":"Direct approved PDF web open returned Cache miss; not treated as content access."},{"file":f("web_006_actual_results_and_approved.json"),"reason":"Approved ashx web open returned Cache miss, while separate actual-result ashx opened directly. Later HTTP captured approved PDF successfully."}],
"human_re_review_questions":["Please compare the regulator first-page event/date header against the exact-title venue/promoter primary record, explicitly noting Night XII/Fights12 as source naming variants.","Please confirm actual18November2022 date at day precision; do not add a clock time from a show-door listing unless asked.","Record actual reviewer identity/time and sources directly examined. Prior human acceptance remains preserved, not automatically restored as source-verified PASS."],
"new_raw_benchmark_lookup":False,
"formal_PASS_created":False,
"selection_or_execution_performed":False
}
(base/"FINDINGS.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
manifest=[f(p.name) for p in sorted(base.iterdir()) if p.is_file() and p.name!="ARTIFACT_SHA256.json"]
(base/"ARTIFACT_SHA256.json").write_text(json.dumps({"created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"files":manifest},ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps({"date":out["verified_regulator_event"]["actual_date"],"title":out["verified_regulator_event"]["event_name_as_recorded"],"original_component_status":out["suggested_decision_for_original_component"],"manifest_files":len(manifest)},ensure_ascii=False))

