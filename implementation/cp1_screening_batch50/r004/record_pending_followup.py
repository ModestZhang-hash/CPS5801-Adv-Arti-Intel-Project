"""Record assistant verification separately from the owner's submitted decisions."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT = BASE / 'assistant_pending_followup_20261004_r001'
FORM = BASE / 'CP1_batch50_screening.md'
EXPECTED_FORM_SHA = 'eab5a3bb1aa1e1b7d68cc1fb0b70696244c5ffc1d42c08cd16c0fc968d905af8'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

# These are examined propositions, not conclusions copied from search snippets.
SOURCE_EXAMINATIONS = {
    'meta_proxy': ('Meta 2022 proxy, director biography and 2021 compensation sections', '任职经历明确为2004年至文件时点持续担任CEO，覆盖2021全年。'),
    'meta_10k': ('2021 Form 10-K, opening description of corporate name change', '2021年10月Facebook公司更名Meta；名称变化不是CEO变更。'),
    'diggins_medals_pdf': ('USOPC Beijing 2022 honor roll, page 1, Jessie Diggins entries', '北京2022女子自由式冲刺铜牌、女子30公里集体出发银牌。'),
    'usopc_coaches': ('Coaches Awards, Beijing 2022 Olympic honorees PDF link', 'USOPC发布页指向所保存的北京2022奖牌运动员和教练名录。'),
    'voice_nbc_correct': ('May 16, 2022 Season 22 coach lineup; Camila Cabello section', 'Camila Cabello首次加入；Gwen Stefani属于回归教练。'),
    'voice_nbc_performance': ('September 14, 2022 introduction to Season 22 coaches', 'NBC再次说明Camila Cabello为第22季新教练。'),
    'scream_france': ('French distributor film page, cinema availability', '法国院线上映日期为2023年3月8日。'),
    'scream_stream': ('April 24, 2023 Paramount+ release, availability paragraph', '美国和加拿大流媒体上线为4月25日；不能混同法国院线日期。'),
    'youtube_country': ('YouTube Premium help, membership country and pricing guidance', '订阅国家影响可选计划和价格；不提供原题的地区，也不证明T0价格。'),
    'amazon_global': ('2023 Prime Day opening schedule', '多个市场2023年7月11日开始，美国材料还给出EDT时间。'),
    'amazon_india': ('Prime Day 2023 country comparison paragraph', '印度Prime Day为7月15—16日，其他列明市场为7月11—12日。'),
    'netflix_ads_us': ('October 13, 2022 Basic with Ads launch announcement', '当时美国月价6.99美元；仅用于证明地区口径，不作为T0价格。'),
    'netflix_ads_de': ('October 13, 2022 German Basic with Ads announcement', '当时德国月价4.99欧元；与美国价格不同，不作为T0价格。'),
    'blacklist_global_schedule': ('Corus/Global December 8, 2022 release, PDF pages 2 and 4', '加拿大Global第10季计划于2023年2月26日首播；不冒充NBC实际播出记录。'),
    'blacklist_nbc_season10': ('NBC season guide, updated July 14, 2023', '确认第10季及完结背景；已读取的正文没有补齐首次播出日期证据。'),
    'blacklist_nbc_final_season': ('NBC final-season explanation, July 11, 2023', '确认第10季为最终季；不单凭该文确认首次播出日期。'),
    'tcw_current_people': ('TCW current leadership, Katie Koch entry', '实际正文列Katie Koch为总裁兼CEO；这是访问时点资料。'),
    'tcw_koch_bio': ('TCW Katie Koch biography, opening paragraph and employment history', '列其为总裁兼CEO，并说明2023年加入TCW；不把当前简介自动当T0快照。'),
    'tcw_2023_fund_proxy': ('TCW fund SEC proxy, Kathryn Koch director/occupation table', '申报文件明确2023年2月起任TCW集团总裁兼CEO。'),
    'pinterest_appointment': ('June 28, 2022 appointment announcement, effective-date paragraph', 'Bill Ready于2022年6月29日接任CEO，Ben Silbermann转执行董事长。'),
    'pinterest_profile': ('Current executive profile heading', '当前简介列Bill Ready为CEO；不自动等同T0新任事件。'),
    'twitter_resignation_primary': ('Linda Yaccarino public resignation post, status 1942957094811951197', '当事人宣布辞去X的CEO；正文可读。该帖不能证明T0的继任人或职位空缺。'),
    'apple_2026': ('Apple June 9, 2026 Singapore newsroom release, product references', '2026年官方材料仍使用Apple Vision Pro名称；不证明T0原题唯一指向。'),
    'apple_product': ('Official Apple Vision Pro product heading', '当前产品页使用Apple Vision Pro名称；访问时点与T0分开记录。'),
    'criminal_minds_2026': ('May 28, 2026 Season 19 guide, title and premiere paragraphs', '2026年第19季使用Criminal Minds: Evolution名称。'),
    'criminal_minds_2027': ('March 25, 2026 Season 20 renewal announcement', '已宣布2027年第20季，同样使用Criminal Minds: Evolution名称；不能凭相同标题选定原题季次。'),
    'rebel_announce': ('November 14, 2023 initial availability announcement', 'Part One最初公告12月22日；Part Two另有2024年档期。'),
    'rebel_updated_schedule': ('December 7, 2023 Tudum article, opening paragraph', '更新公告Part One于12月21日19:00 PT/22:00 ET提前上线；保存的是明确标注不完整的HTTP响应片段。'),
}

# rank, id, outcome, recommendation, independently checked answer, sources, explanation
ROWS = [
 (6, 'rgb:en_fact:61#c001', 'FACT_VERIFIED', '可采纳（事实与全年范围已核实）', 'Mark Zuckerberg', ['meta_proxy','meta_10k'], '持续任职证据覆盖2021全年，公司更名不改变本题人物关系；不能再把全年一致性核实交回人工。'),
 (8, 'rgb:en_refine:225#c001', 'DUPLICATE_ALIAS', '不另立候选，作为别名保留', None, [], '与rgb:en_int:63的男子2023决赛组件为同一事实，较小ID作为规范候选。计划/实际日期差异留给规范组件核实，不为本别名再采集真值。'),
 (17, 'rgb:en_int:68#c001', 'SCOPE_AMBIGUITY_VERIFIED', '建议不采纳：AMBIGUOUS_SCOPE', None, ['scream_france','scream_stream'], '原题未指定地区和渠道。官方材料证实法国院线与北美流媒体有不同日期，不能按查到的答案擅自补美国院线范围；导演组件保持原人工结论。'),
 (20, 'rgb:en_refine:25#NO_COMPONENT', 'STRUCTURE_CORRECTION_AND_FACT_VERIFIED', '原零组件排除理由不成立；需登记修订后再处理资格', {'medals':['silver','bronze'],'events':{'silver':'women’s 30 km freestyle mass start','bronze':'women’s individual freestyle sprint'}}, ['diggins_medals_pdf','usopc_coaches'], '一个明确运动员、明确奥运会的完整奖牌集合有有限边界，可作为集合型单一事实；不是只选某一枚奖牌。查真值前已记录该结构判断。本次不改57组件登记，也不将零组件直接变成PASS。'),
 (24, 'rgb:en_refine:192#c001', 'SCOPE_AMBIGUITY_VERIFIED', '建议不采纳：AMBIGUOUS_SCOPE', None, ['youtube_country'], '原题没有地区、币种和计费渠道；官方帮助不能恢复缺失范围。不能以旧美国价格或访问时价格替代T0真值。'),
 (25, 'rgb:en_refine:244#c001', 'PARTIAL_VERIFICATION', '继续待核实：原始首播来源与计划/实际关系未闭合', None, ['blacklist_global_schedule','blacklist_nbc_season10','blacklist_nbc_final_season'], '已取得加拿大播出方2023年2月26日计划日期及NBC最终季说明，但尚未取得直接证明NBC最初实际播出日期的原始记录。该日期暂不登记为本题独立真值；不能用加拿大计划资料替代美国实际首播。'),
 (28, 'rgb:en_refine:298#c001', 'SCOPE_AMBIGUITY_VERIFIED', '建议不采纳：AMBIGUOUS_SCOPE', None, ['amazon_global','amazon_india'], '2023年Prime Day不同地区确有不同起始日期。原题未指定市场，7月11日不能当成全球唯一答案，也不能按美国材料限定原题。'),
 (30, 'rgb:en_refine:117#c001', 'DUPLICATE_ALIAS', '不另立候选，作为别名保留', None, [], '与rgb:en_int:33的2022年8月失业率组件重复。两题均未自行指定发布版本和季调口径，不得为避免重复在本题新增口径；规范组件后续负责版本核实。'),
 (33, 'rgb:en_refine:265#c001', 'DUPLICATE_ALIAS', '不另立候选，作为别名保留', None, [], '与rgb:en_int:84的Hasbro CEO组件同为T0任职事实；较小ID作为规范候选。规范组件仍需T0证据，不因该别名出现增加候选数。'),
 (35, 'rgb:en_refine:116#c001', 'FACT_VERIFIED', '可采纳（第22季首次担任教练的人选已核实）', 'Camila Cabello', ['voice_nbc_correct','voice_nbc_performance'], 'NBC可直接读取的第22季材料明确区分首次加入的Camila Cabello与回归的Gwen Stefani，补齐了旧链接访问失败的缺口。'),
 (39, 'rgb:en_refine:285#c001', 'PARTIAL_VERIFICATION', '继续待核实：新任事件及T0适用仍未确认', None, ['tcw_current_people','tcw_koch_bio','tcw_2023_fund_proxy'], '已直接核实Katie/Kathryn Koch的现任简介和2023年2月任职材料，修复旧入口404缺口；但未证明原题“new”所指事件，也未把现任简介自动认定为T0快照。'),
 (40, 'rgb:en_refine:197#c001', 'SCOPE_AMBIGUITY_VERIFIED', '建议不采纳：AMBIGUOUS_SCOPE', None, ['netflix_ads_us','netflix_ads_de'], '历史官方同名套餐存在地区价格差异，原题地区、币种和T0套餐版本仍缺失；不使用2022美国价，不把Basic with Ads静默替换为后来套餐名称。'),
 (42, 'rgb:en_int:74#c001', 'PARTIAL_VERIFICATION', '继续待核实：新任事件与T0范围未闭合', None, ['pinterest_appointment','pinterest_profile'], 'Bill Ready的2022年6月29日任命和现任简介已取得；不能把原题“新任”关系自动改成T0现任关系，或仅凭现任页面证明T0。'),
 (42, 'rgb:en_int:74#c002', 'PARTIAL_VERIFICATION', '继续待核实：公司身份、新任事件及T0任职未闭合', None, ['twitter_resignation_primary'], '已保存Linda Yaccarino本人辞任X的可读原始声明；不能把2023年的任命当T0答案。未取得T0继任职位依据，也不能从缺少公告推断CEO空缺。'),
 (48, 'rgb:en_refine:295#c001', 'PARTIAL_VERIFICATION', '名称已核实；T0原题指向仍待核定', None, ['apple_2026','apple_product'], '2026年官方材料和现产品页支持Apple Vision Pro这一名称，已超越仅有2023旧公告的证据；但T0时原题“Apple’s headset”是否唯一指向仍未独立确认，不据名称相同宣布资格通过。'),
 (49, 'rgb:en_refine:238#c001', 'PARTIAL_VERIFICATION', '档期和时区已核实；原题预告/实际及版本关系待核定', None, ['rebel_announce','rebel_updated_schedule'], '已区分最初12月22日公告与Part One提前到12月21日19:00 PST的后续公告；后者等于12月22日03:00 UTC。完整传播失败如实保留。尚不把预告当实际上线记录，也不按答案静默选定版本。'),
 (50, 'rgb:en_refine:209#c001', 'PARTIAL_VERIFICATION', '新季资料与标题已核实；原题季次仍待核定', None, ['criminal_minds_2026','criminal_minds_2027'], '补齐T0之前的2026年第19季和2027年第20季公告，两者均使用Criminal Minds: Evolution名称；相同名称不能代替原题“new season”目标季次和family判定。'),
]

def main():
    assert sha(FORM) == EXPECTED_FORM_SHA, 'Human form changed; stop rather than overwrite.'
    state = read(BASE/'REVIEW_STATE.json')
    pending = {u['unit_id']:u for u in state['units'] if u['human_decision']=='待核实'}
    assert set(pending) == {r[1] for r in ROWS} and len(ROWS)==17
    assert not (OUT/'FOLLOWUP_RESULTS.json').exists(), 'Preserve prior report.'
    evidence = {}
    for attempt in ('http_retry','http_supplement','http_final','http_last'):
        for record in read(OUT/attempt/'ACCESS_MANIFEST.json'):
            key = record['source_key']
            if key not in SOURCE_EXAMINATIONS or 'snapshot_path' not in record:
                continue
            assert sha(OUT/record['snapshot_path']) == record['snapshot_sha256']
            locator, proposition = SOURCE_EXAMINATIONS[key]
            evidence[key] = {**record, 'truth_examined':True, 'examiner':'Codex trusted unblinded research controller',
                             'examined_locator':locator, 'examined_proposition':proposition,
                             'temporal_limitation':'Access time is not publication/effective time or a T0 snapshot.',
                             'complete_response':record.get('response_complete',True)}
    results=[]
    for rank,uid,outcome,recommendation,answer,keys,explanation in ROWS:
        assert all(k in evidence for k in keys)
        human=pending[uid]
        results.append({'batch_rank':rank,'unit_id':uid,'human_decision_preserved':human['human_decision'],
                        'human_note_preserved':human['problem_or_change'],'assistant_outcome':outcome,
                        'assistant_recommendation':recommendation,'independent_answer_if_scope_verified':answer,
                        'evidence_keys':keys,'assistant_explanation':explanation,
                        'remaining_followup_owner':'assistant' if outcome=='PARTIAL_VERIFICATION' else None,
                        'human_reexamination_claimed':False,'formal_PASS_claimed':False})
    now=datetime.now(timezone.utc).isoformat()
    counts=dict(Counter(r['assistant_outcome'] for r in results))
    workflow=read(BASE/'REVIEW_WORKFLOW.json')
    checked=[]
    for item in workflow['protected_files']:
        assert sha(ROOT/item['path'])==item['sha256'], item['path']
        checked.append(item['path'])
    report={'created_utc':now,'responsible':'Codex assistant; trusted unblinded research controller',
            'authorization':read(OUT/'SCOPE.json')['authorization'],'T0_utc':'2026-10-03T07:18:08.027012Z',
            'human_review_submission_complete':True,'human_form_sha256':sha(FORM),
            'initial_assistant_followup_coverage':17,'fully_resolved_for_all_protocol_requirements':False,
            'outcome_counts':counts,'remaining_assistant_followup_units':7,
            'remaining_policy':'Remaining source and scope work belongs to the assistant. No request for the owner to repeat all 50 reviews. Irrecoverable original-scope ambiguity must receive a reasoned disposition under the protocol, not a silently rewritten question.',
            'formal_PASS_components':state['formal_PASS_components'],'independent_benchmark_comparison_performed':False,
            'component_registry_revision_performed':False,'selection_authorized':False,'real_dispatch_enabled':False,
            'preflight_report':'outputs/cp1_isolation/r001/checks/20261004T153503516020Z/ISOLATION_PREFLIGHT.json',
            'protected_files_checked':len(checked),'results':results,'examined_primary_evidence':evidence}
    backup=OUT/'before_auxiliary_update';backup.mkdir()
    for name in ('REVIEW_ASSISTANT_RECORDS.json','TASK_STATUS.json'):
        shutil.copy2(BASE/name,backup/name)
    assistant=read(BASE/'REVIEW_ASSISTANT_RECORDS.json')
    by_id={u['unit_id']:u for u in assistant['units']}
    for result in results:
        unit=by_id[result['unit_id']]
        unit['pending_followup']={**result,'recorded_utc':now,
                                 'detail_report':'assistant_pending_followup_20261004_r001/FOLLOWUP_RESULTS.json'}
        if result['assistant_outcome']=='FACT_VERIFIED':
            unit['truth_record']={'confirmed_wording':unit['proposed_component']['proposed_wording'],
                'scope':unit['proposed_component']['reference_scope'], 'answer_type':'person',
                'required_proposition':result['assistant_explanation'],
                'independent_answer':result['independent_answer_if_scope_verified'],
                'aliases_and_precision':'Full person name; evidence-preserving spelling variants only.',
                'examiner':'Codex assistant', 'examined_utc':now,
                'human_examined_these_new_sources':False}
            unit['verified_primary_evidence']=[evidence[k] for k in result['evidence_keys']]
    assistant['pending_followup_summary']={'recorded_utc':now,'coverage':17,'outcome_counts':counts,
        'remaining_assistant_followup_units':7,'human_decisions_unchanged':True,
        'detail_report':'assistant_pending_followup_20261004_r001/FOLLOWUP_RESULTS.json'}
    write(BASE/'REVIEW_ASSISTANT_RECORDS.json',assistant)
    status=read(BASE/'TASK_STATUS.json')
    status['pending_followup_responsibility']='assistant'
    status['required_next']='助手继续处理7个尚未闭合的来源/范围问题，并补齐候选的必要资格材料；人工首轮50条审核已完成，不要求重新审核整批。'
    status['assistant_pending_followup']=assistant['pending_followup_summary']
    write(BASE/'TASK_STATUS.json',status)
    write(OUT/'FOLLOWUP_RESULTS.json',report)
    lines=['CP1 首轮50条：17个待核实单元的助手复核记录',
           '人工审核已完整接收，以下均为助手新增材料；人工表及原结论保持不变。',
           '已做17项初步复核；7项来源/范围问题仍由助手继续处理。正式PASS未增加。','']
    for r in results:
        lines.extend([f"第{r['batch_rank']}条 {r['unit_id']}",r['assistant_recommendation'],r['assistant_explanation'],''])
    (OUT/'FOLLOWUP_RESULTS.txt').write_text('\n'.join(lines),encoding='utf-8')
    assert sha(FORM)==EXPECTED_FORM_SHA
    # Verify the auxiliary update did not alter any existing fields except the two new independently verified truth records.
    old=read(backup/'REVIEW_ASSISTANT_RECORDS.json')
    compare=read(BASE/'REVIEW_ASSISTANT_RECORDS.json');compare.pop('pending_followup_summary')
    original_units={u['unit_id']:u for u in old['units']}
    for u in compare['units']:
        u.pop('pending_followup',None)
        if u['unit_id'] in ('rgb:en_fact:61#c001','rgb:en_refine:116#c001'):
            u['truth_record']=original_units[u['unit_id']]['truth_record']
            u['verified_primary_evidence']=original_units[u['unit_id']]['verified_primary_evidence']
    assert compare==old
    write(OUT/'UPDATE_AUDIT.json',{'created_utc':now,'human_form_unchanged':True,
        'human_form_sha256':sha(FORM),'protected_files_checked':len(checked),
        'only_17_authorized_units_followed_up':True,'existing_auxiliary_fields_preserved_except_two_verified_truth_records':True,
        'assistant_records_sha256':sha(BASE/'REVIEW_ASSISTANT_RECORDS.json'),
        'results_sha256':sha(OUT/'FOLLOWUP_RESULTS.json'),'real_dispatch_enabled':False})
    print(json.dumps({'coverage':17,'outcome_counts':counts,'remaining_assistant_followup_units':7,
                      'human_form_unchanged':True,'protected_files_checked':len(checked)},ensure_ascii=False))

if __name__=='__main__':
    main()
