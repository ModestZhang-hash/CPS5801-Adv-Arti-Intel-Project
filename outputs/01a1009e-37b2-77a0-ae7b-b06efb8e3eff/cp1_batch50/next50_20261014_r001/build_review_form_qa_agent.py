"""Offline final review-form format/scope QA; never changes the form."""
import collections
import datetime
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

BASE=Path(__file__).resolve().parent
ROOT=BASE.parents[3]
form_path=BASE/"CP1_batch50_screening.md"
raw=form_path.read_bytes()
text=raw.decode("utf-8-sig").replace("\r\n","\n")
ledger_path=BASE/"INDEPENDENT_COMPONENT_LEDGER.json"
ledger=json.loads(ledger_path.read_text(encoding="utf-8-sig"))
parents=json.loads((BASE/"PARENT_PROJECTION.json").read_text(encoding="utf-8-sig"))
catalog=json.loads((BASE/"SOURCE_CATALOG.json").read_text(encoding="utf-8-sig"))
seal_path=BASE/"INDEPENDENT_DECISION_SEAL.json"
seal=json.loads(seal_path.read_text(encoding="utf-8-sig"))
benchmark_path=BASE/"BENCHMARK_COMPARISON_REVIEWED.json"
benchmark=json.loads(benchmark_path.read_text(encoding="utf-8-sig"))
units={u["unit_id"]:u for u in ledger["components"]}
parent_blocks=re.findall(r'<!-- cp1-parent: ([^ ]+) -->\s*### ([\s\S]*?)(?=\n<a id="record-|\Z)',text)
component_blocks=re.findall(r'\*\*组件 (\d+)：([^*]+)\*\*\s*([\s\S]*?)(?=\n\*\*组件 |\n<a id="record-|\Z)',text)
editable_blocks=re.findall(r'<!-- cp1-review-unit: ([^ ]+) -->\s*([\s\S]*?)<!-- /cp1-review-unit -->',text)
issues=[]

parent_checks=[]
for parent in parents:
    matches=[content for sid,content in parent_blocks if sid==parent["source_id"]]
    q=re.search(r'^\*\*原始问题\*\*：(.*)$',matches[0],re.M).group(1) if len(matches)==1 else None
    parent_checks.append(dict(source_id=parent["source_id"],registered_rank=parent["processing_rank"],
                              one_parent_block=len(matches)==1,raw_question_preserved=q==parent["original_query"],
                              expected_components=len(parent["component_ids"])))

editable_checks=[]
for uid,content in editable_blocks:
    data_rows=[line for line in content.splitlines() if line.startswith("| ") and not line.startswith("| 字段 ") and not line.startswith("| ---")]
    fields=[]
    for line in data_rows:
        cells=[x.strip() for x in line.split("|")[1:-1]]
        fields.append(cells)
    editable_checks.append(dict(unit_id=uid,exact_two_fields=len(fields)==2 and [x[0] for x in fields]==["审核结论","问题或修改"],
                                blank_values=all(len(x)==2 and x[1]=="" for x in fields)))

content_checks=[]
blank_proposed=[]
for ordinal,uid,content in component_blocks:
    u=units[uid]
    q=re.search(r'^拟定审核题目：(.*)$',content,re.M).group(1)
    answer=re.search(r'^\| 独立参考答案 \| (.*) \|$',content,re.M).group(1)
    expected_answer=u["truth_record"]["independent_answer"] if u.get("truth_record") else None
    rendered_expected=json.dumps(expected_answer,ensure_ascii=False) if isinstance(expected_answer,(dict,list)) else str(expected_answer)
    actual_urls=re.findall(r'^- \[.*\]\((\S+)\) — ',content,re.M)
    expected_urls=[catalog[k]["url"] for k in u["source_keys"]]
    content_checks.append(dict(unit_id=uid,component_ordinal_match=int(ordinal)==u["component_ordinal"],
                               proposed_wording_matches_ledger=q==(u["proposed_wording"] or ""),
                               independent_answer_matches=answer==rendered_expected if expected_answer is not None else answer=="未建立可冻结的唯一完整答案。",
                               source_url_list_matches_catalog=actual_urls==expected_urls,
                               sources_rendered=len(actual_urls),sources_expected=len(expected_urls)))
    if not q:
        blank_proposed.append(uid)

source_lines=[(i,line) for i,line in enumerate(text.splitlines(),1) if line.startswith("- [")]
bad_links=[]
for number,line in source_lines:
    m=re.fullmatch(r'- \[(.*)\]\(([^\s]+)\) — (.*)',line)
    if m is None:
        bad_links.append(dict(line=number,reason="SourceMarkdown link doesnot match complete label/URL/locator shape",text=line))
    else:
        parsed=urlsplit(m.group(2))
        if parsed.scheme not in ("http","https") or not parsed.netloc:
            bad_links.append(dict(line=number,reason="Invalid URL scheme/host",url=m.group(2)))
anchors=re.findall(r'<a id="(record-\d{3})"></a>',text)
index_targets=re.findall(r'\]\(#(record-\d{3})\)',text)
mojibake=[dict(line=i,text=line) for i,line in enumerate(text.splitlines(),1)
          if any(marker in line for marker in ("\ufffd","Ã","Â","â\x80","ç½","æ\x92"))]
table_pipes=[dict(line=i,text=line,pipe_count=len(re.findall(r'(?<!\\)\|',line)))
             for i,line in enumerate(text.splitlines(),1) if line.startswith("|") and len(re.findall(r'(?<!\\)\|',line)) not in (3,4)]
seal_checks=[]
for entry in seal["files"]:
    p=ROOT/entry["path"]
    actual=hashlib.sha256(p.read_bytes()).hexdigest()
    seal_checks.append(dict(path=str(p),expected=entry["sha256"],actual=actual,match=actual==entry["sha256"]))
human_keys=("human_decision","human_note","human_primary_examination","human_screener","human_review_date")
human_nonblank=[dict(unit_id=u["unit_id"],field=k,value=u.get(k)) for u in units.values() for k in human_keys if u.get(k) not in (None,"")]

if mojibake:
    issues.append(dict(id="FORM_MOJIBAKE_LABEL",priority="P2",unit_ids=["rgb:en_refine:123#c001"],status="FIX_PRESENTATION_BEFORE_DELIVERY",
                       reason="AppleMusic source display label contains mojibake, although raw questions and sourceURL are intact.",
                       action="Replace only human-facing corrupted title with readable publisher/album label; keep original catalog/failed-access provenance sealed.",lines=[x["line"] for x in mojibake]))
blender_block=next(content for ordinal,uid,content in component_blocks if uid=="rgb:en_refine:91#c001")
if "researchproject/demo/model-code release" in blender_block:
    issues.append(dict(id="FORM_BLENDER_SCOPE_ROW",priority="P2",unit_ids=["rgb:en_refine:91#c001"],status="FIX_PRESENTATION_WITH_SCOPE_OVERLAY",
                       reason="Explanation limits date to official initial project release, but scope row still says demo/model-code release. A reader could grade a broader milestone despite the explicit precision limit.",
                       action="Render scope as official initial public BlenderBot3 researchproject release announcement date; explicitly exclude precise demo/API/model availability time. Record presentation overlay without modifying independent seal."))
if blank_proposed:
    issues.append(dict(id="FORM_INTENTIONAL_SCOPE_BLANK",priority="P3",unit_ids=blank_proposed,status="READABILITY_FIX_RECOMMENDED",
                       reason="VisionPro intentionally has no frozen wording, but empty '拟定审核题目' looks like unfinished assistant processing.",
                       action="Render an explicit '原题范围未闭合，未冻结审核题目' explanatory placeholder, preserving null in sealed independent ledger."))

disp=collections.Counter(u["assistant_disposition"] for u in units.values())
report=dict(version="cp1-next50-review-form-qa-agent-r001",created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            form_path=str(form_path),form_sha256=hashlib.sha256(raw).hexdigest(),form_chars=len(text),
            independent_seal_hash_checks=seal_checks,all_sealed_files_unchanged=all(x["match"] for x in seal_checks),
            parent_blocks=len(parent_blocks),component_blocks=len(component_blocks),editable_blocks=len(editable_blocks),
            expected_counts_match=len(parent_blocks)==50 and len(component_blocks)==60 and len(editable_blocks)==60,
            parent_checks=parent_checks,all_raw_questions_preserved=all(x["raw_question_preserved"] for x in parent_checks),
            editable_checks=editable_checks,only_two_fields_editable=all(x["exact_two_fields"] for x in editable_checks),
            all_review_fields_blank=all(x["blank_values"] for x in editable_checks),
            reviewer_identity_only_header=len(re.findall(r'^\| 审核人 \|',text,re.M))==1,
            actual_review_date_only_header=len(re.findall(r'^\| 实际审核日期 \|',text,re.M))==1,
            human_nonblank_fields=human_nonblank,
            content_checks=content_checks,all_content_ledger_bindings_match=all(x["component_ordinal_match"] and x["proposed_wording_matches_ledger"] and x["independent_answer_matches"] and x["source_url_list_matches_catalog"] for x in content_checks),
            disposition_counts=dict(disp),verified_count=disp["FACT_VERIFIED"],exclusion_recommendation_count=disp["AMBIGUOUS_SCOPE"]+disp["PRIOR_FAMILY_OVERLAP"]+disp["DUPLICATE_ALIAS"],unresolved_count=disp["SOURCE_UNRESOLVED"],
            expected_disposition_counts_match=disp["FACT_VERIFIED"]==30 and disp["AMBIGUOUS_SCOPE"]+disp["PRIOR_FAMILY_OVERLAP"]+disp["DUPLICATE_ALIAS"]==27 and disp["SOURCE_UNRESOLVED"]==3,
            formal_status_counts=dict(collections.Counter(u["formal_status"] for u in units.values())),
            formal_PASS_claimed=any(u["formal_status"]=="PASS" for u in units.values()),
            formal_closeout_performed=any(u["formal_batch_closeout_performed"] for u in units.values()),
            source_link_syntax_issues=bad_links,index_anchors_match=len(anchors)==50 and len(set(anchors))==50 and anchors==index_targets,
            table_delimiter_issues=table_pipes,mojibake_lines=mojibake,issues=issues,
            benchmark_comparison_read_after_seal=True,benchmark_comparison_bound_ledger=benchmark["independent_ledger_sha256"]==hashlib.sha256(ledger_path.read_bytes()).hexdigest(),
            benchmark_comparison_bound_seal=benchmark["independent_seal_sha256"]==hashlib.sha256(seal_path.read_bytes()).hexdigest(),
            no_new_searches=True,no_old_file_edits=True,form_mutated=False,
            readability_note="Logical hierarchy and source links are clear. Some English scope/locator strings concatenate words; plain Chinese or properly spaced English presentation would make manual review easier without changing frozen substance.")
(BASE/"REVIEW_FORM_QA_AGENT.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:report[k] for k in ("parent_blocks","component_blocks","only_two_fields_editable","all_review_fields_blank","all_raw_questions_preserved","all_content_ledger_bindings_match","expected_disposition_counts_match","all_sealed_files_unchanged","formal_PASS_claimed","formal_closeout_performed")},ensure_ascii=False))
print(json.dumps({"source_link_syntax_issues":len(bad_links),"table_delimiter_issues":len(table_pipes),"mojibake":len(mojibake),"issues":len(issues),"identity_header_only":report["reviewer_identity_only_header"],"date_header_only":report["actual_review_date_only_header"],"benchmark_seal_bound":report["benchmark_comparison_bound_seal"]},ensure_ascii=False))
