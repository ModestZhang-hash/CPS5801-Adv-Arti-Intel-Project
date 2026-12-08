"""Record a new advisory scope finding; retain delivered forms and sealed ledgers."""
import json
from pathlib import Path
from source_support import ROOT,OUT,sha,now

target=OUT/'review_followups/010_20261014_r001'
assert not target.exists()
target.mkdir(parents=True)
quote='The Gotham Knights game is an original story set in DC’s Batman Universe and is not connected to the Gotham Knights TV show.'
# Retain only the short identity proposition, rather than the full copyrighted page.
short='is not connected to the Gotham Knights TV show.'
excerpt=target/'WB_FAQ_identity_excerpt.txt'
excerpt.write_text(short+'\n',encoding='utf-8')
initial=json.loads((OUT/'DELIVERED_COMPONENT_LEDGER.json').read_text(encoding='utf-8'))
unit=next(u for u in initial['components'] if u['global_rank']==210)
record={
    'created_utc':now(),'unit_id':unit['unit_id'],'global_rank':210,'batch_rank':10,
    'original_query':unit['original_query'],
    'initial_delivered_ledger_sha256':sha(OUT/'DELIVERED_COMPONENT_LEDGER.json'),
    'initial_assistant_disposition':'FACT_VERIFIED',
    'revised_assistant_recommendation':'建议不采纳：题意范围不明确',
    'advisory_reason_code':'AMBIGUOUS_SCOPE',
    'reason':'原题未区分Gotham Knights电子游戏与同名电视剧。发行方FAQ明确二者为不同作品；此前核验游戏日期不足以证明原题唯一指向游戏，审核版补入video game实际选择了作品身份。',
    'game_release_date_remains_verified':'2022-10-21',
    'game_date_is_conditional_on_entity_choice_not_unique_original_question_truth':True,
    'benchmark_unclear_alone_does_not_exclude':True,
    'correction_is_not_based_on_raw_benchmark_answer':True,
    'source':{
        'publisher':'Warner Bros. Games / DC Games Support',
        'url':'https://dcgamessupport.wbgames.com/hc/en-us/articles/6098350523539-Gotham-Knights-FAQ',
        'title':'Gotham Knights FAQ',
        'access_utc':now(),'successful_body_read':True,
        'locator':'Q: Is the Gotham Knights game connected to the upcoming TV series? / answer; separate release-date question.',
        'tool_trace':'web__run turn63view2 lines41-49 and155-157',
        'limited_excerpt_path':excerpt.relative_to(ROOT).as_posix(),
        'limited_excerpt_sha256':sha(excerpt),
        'snapshot_limitation':'Only a short actually examined identity excerpt retained; not a full webpage snapshot or human examination record.'},
    'supplementary_entity_provenance':{
        'url':'https://www.cwtvpr.com/the-cw/shows/gotham-knights/releases/',
        'access_scope':'Search-result excerpt only; full body not examined or retained.',
        'fact_supported':'CW official December14,2022 television-series announcement; existence of separate named television work, not verification of actual premiere date.',
        'tool_trace':'web__run turn62search2'},
    'gate_scope':'STEP1 only',
    'actual_preflight':'outputs/cp1_isolation/r001/assessments/next50_review010_20261014_r001/preflight_stdout.json',
    'gate':'outputs/cp1_isolation/r001/assessments/next50_review010_20261014_r001/gate_stdout.json',
    'human_statement_is_tentative':True,'human_decision_received':False,
    'review_form_modified':False,'delivered_or_pre_benchmark_ledgers_modified':False,
    'formal_status_change_applied':False,'formal_closeout_performed':False,
    'usage':'This version supersedes the initial assistant adoption recommendation for unit210 during human review discussion. Reconcile it explicitly when receiving real human review decisions; do not count initial FACT_VERIFIED as current support for adoption.'}
(target/'ASSISTANT_ADVISORY_REVISION.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'recorded':True,'revised_recommendation':'AMBIGUOUS_SCOPE','human_decision_received':False,'review_form_modified':False}))
