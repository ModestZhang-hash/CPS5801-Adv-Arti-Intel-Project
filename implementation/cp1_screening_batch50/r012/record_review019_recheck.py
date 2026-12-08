"""Retain verified source recheck and access limits; do not receive tentative reviews."""
import json
from source_support import ROOT,OUT,sha,now

target=OUT/'review_followups/019_20261014_r001'
assert not target.exists()
target.mkdir(parents=True)
excerpt=target/'USS_annual_page13_excerpt.txt'
excerpt.write_text('2022 Olympic Winter Games - long Track\nTwo-time Olympian Erin Jackson stole the show securing Gold in the Women’s 500m\n',encoding='utf-8')
record={
    'created_utc':now(),'unit_id':'rgb:en_refine:23#c001','global_rank':219,'batch_rank':19,
    'assistant_recommendation':'现有证据支持可采纳，待真实人工审核',
    'initial_adoption_recommendation_retained':True,
    'source_recheck':{
        'publisher':'US Speedskating','title':'2021-2022 Annual Report',
        'pdf_path':(OUT/'sources/A_219_annual.pdf').relative_to(ROOT).as_posix(),
        'pdf_sha256':sha(OUT/'sources/A_219_annual.pdf'),
        'actual_local_page_examined':13,'printed_page':13,
        'read_method':'Bundled Python pypdf text extraction; complete page13 text examined.',
        'source_fact':'Long Track Olympic section explicitly identifies Erin Jackson, Womens500m gold.',
        'limited_excerpt_path':excerpt.relative_to(ROOT).as_posix(),'limited_excerpt_sha256':sha(excerpt)},
    'discipline_interpretation':{
        'reason':'Original question supplies Olympic context, sport name speed skating, gender and500m event; Olympic formal discipline nomenclature distinguishes Speed Skating from Short Track Speed Skating. Current recommendation treats the supplied discipline name as the long-track event rather than choosing a new unspecified sport.',
        'official_nomenclature_source':'https://support.olympics.com/hc/en-gb/articles/43002667811219-What-sports-are-in-the-Olympic-Winter-Games-Milano-Cortina-2026',
        'scope_limit':'Actual full bodyread is a2026discipline list, used only as naming evidence; not as a2022result record.',
        'tool_trace':'web__run turn72view0 lines16-18',
        '2022_supporting_search':'Olympic Library indexed results-book headings separately name Speed Skating and Short Track Speed Skating; search snippets only, not full PDF readings.'},
    'actual_new_access_limits':[
        {'source':'Olympic Library resultsbook download handlers documentId1568654 and1568649','result':'JS/cookie challenge, no resultsbook fullbody obtained','tool_trace':'turn69view0 andturn69view1'},
        {'source':'Remote USSpeedskating annualreport PDF','result':'web tool rejects application/octet-stream; actual local retained PDF successfully examined instead','tool_trace':'turn71view1'},
        {'source':'Slovak Olympic Committee Beijing2022schedule PDF','result':'web tool maximumcontentlength exceeded; fullbody not examined','tool_trace':'turn71view0'}],
    'current_family_id':'rgb:en_int:4#c001','current_family_prior_execution_overlap':False,
    'same_current_family_limits_final_representation_not_automatic_eligibility_exclusion':True,
    'human_statement_is_tentative':True,'human_decision_received':False,
    'review_form_modified':False,'sealed_ledgers_modified':False,
    'formal_status_change_applied':False,'formal_closeout_performed':False}
(target/'ASSISTANT_RECHECK.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'recheck_recorded':True,'human_decision_received':False,'review_form_modified':False}))
