"""Version the newly identified race-series ambiguity; preserve original delivery."""
import json
from source_support import ROOT,OUT,sha,now

target=OUT/'review_followups/035_20261015_r001'
assert not target.exists()
target.mkdir(parents=True)
excerpt=target/'NASCAR_2023_Kaulig_announcement_excerpt.txt'
excerpt.write_text('Kyle Busch will drive the No. 10 Chevrolet in five NASCAR Xfinity Series races this season\n',encoding='utf-8')
initial=json.loads((OUT/'DELIVERED_COMPONENT_LEDGER.json').read_text(encoding='utf-8'))
unit=next(u for u in initial['components'] if u['global_rank']==235)
record={
    'created_utc':now(),'unit_id':unit['unit_id'],'global_rank':235,'batch_rank':35,
    'original_query':unit['original_query'],
    'initial_delivered_ledger_sha256':sha(OUT/'DELIVERED_COMPONENT_LEDGER.json'),
    'initial_assistant_disposition':'FACT_VERIFIED',
    'revised_assistant_recommendation':'按原题现有范围，建议不采纳：赛事系列与加盟关系未明确',
    'advisory_reason_code':'AMBIGUOUS_SCOPE',
    'reason':'RCR加盟在NASCAR Cup Series范围内已获直接证实，但原题没有赛事系列或全职加盟限定。NASCAR另于2023-02-10公告Kaulig Racing安排Busch参加当年Xfinity Series若干站比赛，说明同年度存在不同车队/赛事关系。既有核验只能建立Cup Series的条件性答案，不能独立证明原题唯一指向该关系。',
    'conditional_cup_series_answer_remains_verified':'Richard Childress Racing (RCR)',
    'other_announced_2023_team_relation':'Kaulig Racing / NASCAR Xfinity Series selected races',
    'other_relation_evidence_limit':'This newly examined announcement supports planned2023Kaulig participation; it is not claimed here as verification that all five announced races actually occurred.',
    'correction_is_not_based_on_raw_benchmark_answer':True,
    'sources':[
        {'publisher':'NASCAR','url':'https://www.nascar.com/news-media/2023/02/10/xfinity-series-2023-kaulig-racing-kyle-busch/',
         'title':'Kyle Busch returns to Xfinity Series with Kaulig Racing for five races in 2023',
         'publication_date':'2023-02-10','access_utc':now(),'successful_body_read':True,
         'locator':'Opening Kaulig announcement and separate Cup Series RCR relationship paragraphs',
         'tool_trace':'web__run turn77view0 lines23-31',
         'limited_excerpt_path':excerpt.relative_to(ROOT).as_posix(),'limited_excerpt_sha256':sha(excerpt),
         'snapshot_limitation':'Short actually examined excerpt retained; not a full webpage snapshot or human reading record.'},
        {'publisher':'NASCAR','url':'https://www.nascar.com/news-media/2022/09/13/kyle-busch-joins-rcr-for-2023-ending-tenure-with-joe-gibbs-racing/',
         'title':'Kyle Busch joins RCR for 2023, ending tenure with Joe Gibbs Racing',
         'publication_date':'2022-09-13','access_utc':now(),'successful_body_read':True,
         'locator':'Explicit2023NASCARCupSeries andmulti-yearNo8agreement',
         'tool_trace':'web__run turn77view1 lines19-25',
         'existing_snapshot_reference':'SOURCE_CATALOG.json / B_235_nascar'}],
    'session_actual_preflight':'outputs/cp1_isolation/r001/assessments/next50_review022_20261015_r001/preflight_stdout.json',
    'gate_rechecked_before_new_source_lookup':True,
    'human_statement_is_tentative':True,'human_decision_received':False,
    'review_form_modified':False,'delivered_or_pre_benchmark_ledgers_modified':False,
    'formal_status_change_applied':False,'formal_closeout_performed':False,
    'usage':'This advisory version supersedes the original unqualified adoption recommendation for unit235. Reconcile explicitly when actual human review decisions are received; original delivery is retained as history.'}
(target/'ASSISTANT_ADVISORY_REVISION.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'recorded':True,'revised_recommendation':'AMBIGUOUS_SCOPE','human_decision_received':False,'review_form_modified':False}))
