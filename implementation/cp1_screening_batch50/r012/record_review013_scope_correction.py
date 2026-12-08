"""Record the original question's competition ambiguity as a new advisory version."""
import json
from source_support import ROOT,OUT,sha,now

target=OUT/'review_followups/013_20261014_r001'
assert not target.exists()
target.mkdir(parents=True)
excerpt=target/'CAF_2022_2023_identity_excerpt.txt'
excerpt.write_text('The 2022-2023 TotalEnergies Champions League season\nEgyptian giants Al Ahly\n',encoding='utf-8')
initial=json.loads((OUT/'DELIVERED_COMPONENT_LEDGER.json').read_text(encoding='utf-8'))
unit=next(u for u in initial['components'] if u['global_rank']==213)
record={
    'created_utc':now(),'unit_id':unit['unit_id'],'global_rank':213,'batch_rank':13,
    'original_query':unit['original_query'],
    'initial_delivered_ledger_sha256':sha(OUT/'DELIVERED_COMPONENT_LEDGER.json'),
    'initial_assistant_disposition':'FACT_VERIFIED',
    'revised_assistant_recommendation':'建议不采纳：题意范围不明确',
    'advisory_reason_code':'AMBIGUOUS_SCOPE',
    'reason':'原题仅写Champions League及2022-2023赛季，未指明赛事组织方。已实际查阅UEFA与CAF官方同赛季记录，分别支持Manchester City及Al Ahly；缺少答案之外的限定，不能证明原题唯一指向UEFA。此前审核版补入UEFA的依据不足。',
    'conditional_uefa_winner_remains_verified':'Manchester City',
    'conditional_caf_winner':'Al Ahly',
    'conditional_values_are_not_equivalent_answers_for_one_frozen_competition':True,
    'benchmark_match_alone_does_not_admit':True,
    'correction_is_not_based_on_raw_benchmark_answer':True,
    'sources':[
        {'publisher':'UEFA','url':'https://www.uefa.com/uefachampionsleague/news/0282-1839b24603ef-36e94e63621d-1000--report-man-city-win-champions-league/',
         'title':'Man City win Champions League: Rodri goal secures victory against Inter and completes treble',
         'publication_date':'2023-06-10','access_utc':now(),'successful_body_read':True,
         'locator':'Title and opening; UEFA Champions League2022/23 page identity',
         'tool_trace':'web__run turn65view1 lines4-12',
         'existing_snapshot_reference':'SOURCE_CATALOG.json / A_213_uefa'},
        {'publisher':'CAF','url':'https://www.cafonline.com/caf-champions-league/news/totalenergies-caf-champions-league-2022-2023-the-season-in-figures',
         'title':'TotalEnergies CAF Champions League 2022-2023: The season in figures',
         'publication_date':'2023-06-14','access_utc':now(),'successful_body_read':True,
         'locator':'Title, publication date, opening actual completed-season retrospective',
         'tool_trace':'web__run turn65view0 lines77-87',
         'limited_excerpt_path':excerpt.relative_to(ROOT).as_posix(),'limited_excerpt_sha256':sha(excerpt),
         'snapshot_limitation':'Only short examined excerpts retained; not a full page snapshot or human examination record.'}],
    'fresh_actual_session_preflight':'outputs/cp1_isolation/r001/assessments/next50_review010_20261014_r001/preflight_stdout.json',
    'gate_rechecked_before_new_source_lookup':True,
    'human_statement_is_tentative':True,'human_decision_received':False,
    'review_form_modified':False,'delivered_or_pre_benchmark_ledgers_modified':False,
    'formal_status_change_applied':False,'formal_closeout_performed':False,
    'usage':'Supersedes the initial assistant adoption recommendation for unit213 during human review discussion. Reconcile explicitly when real human decisions are received. Original delivery ledgers remain historical versions.'}
(target/'ASSISTANT_ADVISORY_REVISION.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'recorded':True,'revised_recommendation':'AMBIGUOUS_SCOPE','human_decision_received':False,'review_form_modified':False}))
