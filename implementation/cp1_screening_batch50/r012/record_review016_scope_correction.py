"""Retain a versioned advisory correction without changing owner review decisions."""
import json
from source_support import ROOT,OUT,sha,now

target=OUT/'review_followups/016_20261014_r001'
assert not target.exists()
target.mkdir(parents=True)
excerpt=target/'FIH_2018_event_excerpt.txt'
excerpt.write_text('Odisha Hockey Men’s World Cup Bhubaneswar 2018\nIn the end, Belgium did it just that little bit better.\n',encoding='utf-8')
initial=json.loads((OUT/'DELIVERED_COMPONENT_LEDGER.json').read_text(encoding='utf-8'))
unit=next(u for u in initial['components'] if u['global_rank']==216)
record={
    'created_utc':now(),'unit_id':unit['unit_id'],'global_rank':216,'batch_rank':16,
    'original_query':unit['original_query'],
    'initial_delivered_ledger_sha256':sha(OUT/'DELIVERED_COMPONENT_LEDGER.json'),
    'initial_assistant_disposition':'FACT_VERIFIED',
    'revised_assistant_recommendation':'暂不建议直接采纳：原题赛事范围未闭合',
    'advisory_reason_code':'AMBIGUOUS_SCOPE',
    'reason':'与第013条采用一致的严格范围判断。原题只写2018 World Cup，未注明运动项目或FIFA。FIFA原始记录支持足球世界杯亚军Croatia，FIH原始2018男子曲棍球世界杯回顾支持决赛另一方Netherlands；不同赛事在同年均存在。此前仅核验FIFA赛果不足以独立证明原题意图唯一指向FIFA。',
    'conditional_fifa_runner_up_remains_verified':'Croatia',
    'conditional_fih_hockey_runner_up':'Netherlands',
    'scope_advice_is_project_strict_original_question_interpretation_not_a_claim_that_the_fifa_result_is_wrong':True,
    'benchmark_match_alone_does_not_resolve_event_identity':True,
    'correction_is_not_based_on_raw_benchmark_answer':True,
    'source':{
        'publisher':'International Hockey Federation (FIH)',
        'url':'https://www.fih.hockey/general/news/legendary-moments-belgium-men-claim-historic-world-cup-title-in-bhubaneswar',
        'title':'Legendary Moments: Belgium men claim historic World Cup title in Bhubaneswar',
        'publication_date':'2021-04-19','access_utc':now(),'successful_body_read':True,
        'locator':'2018 event identity and finalists, opening paragraphs; final winner, concluding shoot-out discussion.',
        'tool_trace':'web__run turn67view0 lines65-78 and88-91',
        'limited_excerpt_path':excerpt.relative_to(ROOT).as_posix(),'limited_excerpt_sha256':sha(excerpt),
        'snapshot_limitation':'Only short actually examined excerpts retained; not a full page snapshot or human reading record.'},
    'existing_fifa_source_reference':'SOURCE_CATALOG.json / A_216_archive',
    'session_actual_preflight':'outputs/cp1_isolation/r001/assessments/next50_review010_20261014_r001/preflight_stdout.json',
    'gate_rechecked_before_new_source_lookup':True,
    'human_statement_is_tentative':True,'human_decision_received':False,
    'review_form_modified':False,'delivered_or_pre_benchmark_ledgers_modified':False,
    'formal_status_change_applied':False,'formal_closeout_performed':False,
    'usage':'This advisory version supersedes the initial unqualified adoption recommendation for unit216. Reconcile explicitly when formal human review decisions are received; do not silently overwrite original delivery or infer a human decision from tentative discussion.'}
(target/'ASSISTANT_ADVISORY_REVISION.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'recorded':True,'revised_recommendation':'AMBIGUOUS_SCOPE','human_decision_received':False,'review_form_modified':False}))
