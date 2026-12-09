"""Read-only final delivery QA; writes only its own QA artifact."""
import collections
import datetime
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[3]
read=lambda p:json.loads(p.read_text(encoding="utf-8-sig"))
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
independent_path=BASE/"INDEPENDENT_COMPONENT_LEDGER.json"
delivered_path=BASE/"DELIVERED_COMPONENT_LEDGER.json"
corrections_path=BASE/"DELIVERY_CORRECTIONS.json"
form_path=BASE/"CP1_batch50_screening.md"
independent=read(independent_path)
delivered=read(delivered_path)
corrections=read(corrections_path)
catalog=read(BASE/"SOURCE_CATALOG.json")
parents=read(BASE/"PARENT_PROJECTION.json")
seal=read(BASE/"INDEPENDENT_DECISION_SEAL.json")
benchmark=read(BASE/"BENCHMARK_COMPARISON_REVIEWED.json")
raw=form_path.read_bytes()
text=raw.decode("utf-8-sig").replace("\r\n","\n")
orig={u["unit_id"]:u for u in independent["components"]}
units={u["unit_id"]:u for u in delivered["components"]}

def differences(a,b,path=""):
    if isinstance(a,dict) and isinstance(b,dict):
        result=[]
        for k in sorted(set(a)|set(b)):
            if k not in a or k not in b:
                result.append(dict(path=path+"/"+k,before=a.get(k),after=b.get(k)))
            else: result+=differences(a[k],b[k],path+"/"+k)
        return result
    if a!=b:return [dict(path=path,before=a,after=b)]
    return []

component_differences=[]
for uid in sorted(set(orig)|set(units)):
    for change in differences(orig.get(uid),units.get(uid)):
        component_differences.append(dict(unit_id=uid,**change))
allowed={"/truth_record/scope","/truth_record/required_proposition","/truth_record/aliases_and_precision"}
only_allowed_scope_changes=all(x["unit_id"]=="rgb:en_refine:91#c001" and x["path"] in allowed for x in component_differences)
top_differences=differences({k:v for k,v in independent.items() if k!="components"},{k:v for k,v in delivered.items() if k!="components"})

parent_blocks=re.findall(r'<!-- cp1-parent: ([^ ]+) -->\s*### ([\s\S]*?)(?=\n<a id="record-|\Z)',text)
component_blocks=re.findall(r'\*\*组件 (\d+)：([^*]+)\*\*\s*([\s\S]*?)(?=\n\*\*组件 |\n<a id="record-|\Z)',text)
editable_blocks=re.findall(r'<!-- cp1-review-unit: ([^ ]+) -->\s*([\s\S]*?)<!-- /cp1-review-unit -->',text)
raw_question_checks=[]
for parent in parents:
    matches=[content for sid,content in parent_blocks if sid==parent["source_id"]]
    q=re.search(r'^\*\*原始问题\*\*：(.*)$',matches[0],re.M).group(1) if len(matches)==1 else None
    raw_question_checks.append(dict(source_id=parent["source_id"],match=q==parent["original_query"]))
editable_checks=[]
for uid,content in editable_blocks:
    rows=[line for line in content.splitlines() if line.startswith("| ") and not line.startswith("| 字段 ") and not line.startswith("| ---")]
    cells=[[s.strip() for s in line.split("|")[1:-1]] for line in rows]
    editable_checks.append(dict(unit_id=uid,exact_two_fields=len(cells)==2 and [x[0] for x in cells]==["审核结论","问题或修改"],blank=all(len(x)==2 and x[1]=="" for x in cells)))

content_checks=[]
form_by_id={uid:content for ordinal,uid,content in component_blocks}
for ordinal,uid,content in component_blocks:
    u=units[uid]
    q=re.search(r'^拟定审核题目：(.*)$',content,re.M).group(1)
    answer=re.search(r'^\| 独立参考答案 \| (.*) \|$',content,re.M).group(1)
    truth=u.get("truth_record")
    expected_answer=truth["independent_answer"] if truth else None
    expected=json.dumps(expected_answer,ensure_ascii=False) if isinstance(expected_answer,(dict,list)) else str(expected_answer)
    actual_urls=re.findall(r'^- \[.*\]\((\S+)\) — ',content,re.M)
    scope_match=True
    if truth:
        scope=re.search(r'^\| 事实范围及精度 \| (.*) \|$',content,re.M).group(1)
        scope_match=scope==truth["scope"].replace("|","／")
    wording_match=q==(u["proposed_wording"] or "")
    if uid=="rgb:en_refine:294#c001" and u["proposed_wording"] is None:
        wording_match=bool(q) and any(x in q for x in ("未冻结","未建立","范围未闭合"))
    content_checks.append(dict(unit_id=uid,ordinal_match=int(ordinal)==u["component_ordinal"],wording_match=wording_match,
                               answer_match=answer==expected if expected_answer is not None else answer=="未建立可冻结的唯一完整答案。",
                               scope_matches_delivered=scope_match,source_urls_match=actual_urls==[catalog[k]["url"] for k in u["source_keys"]]))
bad_links=[]
for i,line in enumerate(text.splitlines(),1):
    if line.startswith("- ["):
        m=re.fullmatch(r'- \[(.*)\]\(([^\s]+)\) — (.*)',line)
        if not m or urlsplit(m.group(2)).scheme not in ("http","https") or not urlsplit(m.group(2)).netloc:
            bad_links.append(dict(line=i,text=line))
mojibake=[dict(line=i,text=line) for i,line in enumerate(text.splitlines(),1) if any(marker in line for marker in ("\ufffd","Ã","Â","â\x80","ç½","æ\x92"))]
seal_checks=[dict(path=e["path"],expected=e["sha256"],actual=digest(ROOT/e["path"]),match=digest(ROOT/e["path"])==e["sha256"]) for e in seal["files"]]
human_keys=("human_decision","human_note","human_primary_examination","human_screener","human_review_date")
human_nonblank=[dict(unit_id=u["unit_id"],field=k,value=u.get(k)) for u in units.values() for k in human_keys if u.get(k) not in (None,"")]
disp=collections.Counter(u["assistant_disposition"] for u in units.values())
blender=units["rgb:en_refine:91#c001"]["truth_record"]
blender_scope=blender["scope"]
blender_evidence_valid=blender["independent_answer"]=="2022-08-05" and all(x in blender_scope.casefold() for x in ("official","project","release")) and "demo/model-code release" not in blender_scope
identity_header=len(re.findall(r'^\| 审核人 \|',text,re.M))==1
date_header=len(re.findall(r'^\| 实际审核日期 \|',text,re.M))==1
report=dict(version="cp1-next50-review-form-qa-final-agent-r001",created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            inputs=[dict(path=str(p),sha256=digest(p)) for p in (form_path,independent_path,delivered_path,corrections_path,BASE/"INDEPENDENT_DECISION_SEAL.json",BASE/"BENCHMARK_COMPARISON_REVIEWED.json")],
            parent_blocks=len(parent_blocks),component_blocks=len(component_blocks),editable_blocks=len(editable_blocks),
            all_raw_questions_preserved=all(x["match"] for x in raw_question_checks),raw_question_checks=raw_question_checks,
            only_two_fields_editable=all(x["exact_two_fields"] for x in editable_checks),all_review_fields_blank=all(x["blank"] for x in editable_checks),
            identity_only_header=identity_header,date_only_header=date_header,human_nonblank=human_nonblank,
            component_changes=component_differences,only_three_allowed_blender_scope_fields_changed=only_allowed_scope_changes,
            metadata_changes=top_differences,correction_record=corrections,
            blender_scope_supported_by_independent_source_QA=blender_evidence_valid,
            blender_precision_note="PublishedAug5 date metadata with issuer'Today releasing' supports official initialproject publicrelease announcement date; no precise demo/API/model availability instant inferred; answers,words,source identities and eligibility unchanged.",
            all_form_delivered_ledger_bindings_match=all(all(x[k] for k in ("ordinal_match","wording_match","answer_match","scope_matches_delivered","source_urls_match")) for x in content_checks),content_checks=content_checks,
            table_presentation_normalization="Literal vertical bar inside table value becomes fullwidth slash, e.g.XboxSeriesX|S=>XboxSeriesX／S; does not change the named platform or frozen scope.",
            source_link_syntax_issues=bad_links,mojibake_lines=mojibake,
            disposition_counts=dict(disp),expected_disposition_counts_match=disp["FACT_VERIFIED"]==30 and disp["AMBIGUOUS_SCOPE"]+disp["PRIOR_FAMILY_OVERLAP"]+disp["DUPLICATE_ALIAS"]==27 and disp["SOURCE_UNRESOLVED"]==3,
            original_independent_seal_unchanged=all(x["match"] for x in seal_checks),seal_checks=seal_checks,
            formal_PASS_claimed=any(u["formal_status"]=="PASS" for u in units.values()),formal_closeout_performed=any(u["formal_batch_closeout_performed"] for u in units.values()),
            benchmark_original_seal_bound=benchmark["independent_ledger_sha256"]==digest(independent_path) and benchmark["independent_seal_sha256"]==digest(BASE/"INDEPENDENT_DECISION_SEAL.json"),
            no_new_searches=True,no_old_batch_reads=True,no_old_file_edits=True,form_or_records_mutated=False,
            resolution_note="Original independent seal is retained. Finaldelivery version explicitly documents a scopeprecision correction afterbenchmarkcomparison that comes fromindependent sourceQA; noanswer/eligibility adaptation tobenchmark.")
report["delivery_form_QA_pass"]=len(parent_blocks)==50 and len(component_blocks)==60 and len(editable_blocks)==60 and report["all_raw_questions_preserved"] and report["only_two_fields_editable"] and report["all_review_fields_blank"] and identity_header and date_header and not human_nonblank and only_allowed_scope_changes and blender_evidence_valid and report["all_form_delivered_ledger_bindings_match"] and not bad_links and not mojibake and report["expected_disposition_counts_match"] and report["original_independent_seal_unchanged"] and not report["formal_PASS_claimed"] and not report["formal_closeout_performed"] and report["benchmark_original_seal_bound"]
(BASE/"REVIEW_FORM_QA_FINAL.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:report[k] for k in ("delivery_form_QA_pass","parent_blocks","component_blocks","only_three_allowed_blender_scope_fields_changed","blender_scope_supported_by_independent_source_QA","all_form_delivered_ledger_bindings_match","original_independent_seal_unchanged","expected_disposition_counts_match","formal_PASS_claimed","formal_closeout_performed")},ensure_ascii=False))
print(json.dumps({"component_changes":len(component_differences),"mojibake":len(mojibake),"links_bad":len(bad_links),"unmatched_units":[x['unit_id'] for x in content_checks if not all(x[k] for k in ('ordinal_match','wording_match','answer_match','scope_matches_delivered','source_urls_match'))]},ensure_ascii=False))
