"""Assemble the 13 authorized follow-ups without changing prior human records."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001'
OUT = BASE / 'review_followups/pending13_20261022_r001'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def save(name, obj):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def first(obj, keys, default=None):
    for key in keys:
        if key in obj:
            return obj[key]
    return default


def local_path(value, group):
    if isinstance(value, dict):
        value = value.get('path')
    if not value:
        return None
    path = Path(value)
    if path.is_absolute():
        return path
    if value.startswith('outputs'):
        return ROOT / path
    return OUT / group / path


def normalize_source(source, group, kind):
    access = first(source, ['access_utc', 'actual_access_completed_utc', 'actual_access_started_utc'])
    snapshot = local_path(first(source, ['snapshot', 'snapshot_path', 'text_path', 'local_extracted_text', 'local_tool_record']), group)
    record = local_path(first(source, ['access_record', 'access_record_path', 'local_access_record', 'local_tool_record']), group)
    # Some workers use a structured access-record descriptor.
    if record and not record.exists():
        raise AssertionError(str(record))
    if snapshot and not snapshot.exists():
        raise AssertionError(str(snapshot))
    return {
        'key': first(source, ['source_key', 'key']), 'publisher': source.get('publisher'),
        'title': source.get('title'), 'url': source.get('url'),
        'publication_date': source.get('publication_date'),
        'effective_or_event_date': source.get('effective_or_event_date'),
        'access_utc': access, 'locator': source.get('locator'),
        'evidence_description': first(source, ['evidence_description', 'short_evidence_description']),
        'source_entry_kind': kind, 'http_status': source.get('http_status'),
        'original_record_kind': first(source, ['record_kind', 'snapshot_kind']),
        'snapshot_path': str(snapshot) if snapshot else None,
        'snapshot_sha256': sha(snapshot) if snapshot else None,
        'access_record_path': str(record) if record else None,
        'access_record_sha256': sha(record) if record else None,
        'limitations': first(source, ['limitation', 'snapshot_limitations', 'snapshot_limitation']),
        'original_source_metadata': source,
    }


TITLES = {
    258: '北京冬奥会奖牌总数', 261: '2019年美网女单冠军', 280: 'Grand Crew第二季结束日期',
    284: 'Tanya Pardazi死亡经过', 305: 'MotorCity Cage Night XII日期',
    320: 'Chick-fil-A秋季新品范围', 345: 'KPLR-TV首席气象师', 347: 'Stability AI创办人完整名单',
    357: 'MATANA公司集合', 408: 'Boulder County事故识别',
    494: '中国火星车名称及分层',
}

BRIEFS = {
    'rgb:en_refine:30#c001': (
        'AOC官方赛事回顾已直接取得，支持挪威37枚；北京政府站只显示部分领先国家。IOC奖牌页、结果页及世界奥林匹克图书馆仍未取得可读的全赛会最终完整榜，不能用金牌排序代替总牌比较。',
        '人工特别要求的IOC完整最终奖牌榜及统计口径尚未闭合；Norway是有官方支持的候选答案，仍建议待核实。'),
    'rgb:en_fact:10#c001': (
        '直接读到WTA官方历届冠军表2019女单行B. Andreescu，以及相连的Bianca Andreescu官方球员档案；原USTA入口仍未取得正文。可用同等官方赛事记录补上原先只有缓存的缺口。',
        '请确认WTA替代来源确为成年女单冠军记录及同一人物；本轮建议可采纳，答案为Bianca Andreescu。'),
    'rgb:en_refine:282#c001': (
        'NBC两篇播后回顾明确回述第二季在2023-04-28结束，并识别最后两集。已区别于Apple TV日期、Peacock隔日串流及播前节目安排。',
        '请确认美国NBC原播范围及完整年月日2023-04-28，维持H类；本轮建议可采纳。'),
    'rgb:en_refine:121#c001': (
        '已补查警方媒体发布、站内检索及跳伞运营方网站和社媒入口，仍未直接读到将题中本人身份与死亡事件相连的责任方原文。媒体中的姓名变体或详细开伞经过未提升为已核实答案。',
        '缺少身份与死亡经过的同一事件证据。维持待核实；若只补到跳伞事故层级，不添加未经支持的机械故障、责任或医学判断。'),
    'rgb:en_refine:162#c001': (
        '主办方旧新新闻室、Sound Board、日程、313 Presents及官方票务入口已检查。现有可读材料对应未编号历史活动或XXVI、XXVII等其他届次，均不能替代XII。',
        'XII届年份、完整日期及实际举行或改期情况仍未闭合，答案保持空缺。搜索未取得结果不能证明赛事不存在。'),
    'rgb:en_refine:141#c001': (
        '对原始记录作受控投影后，只得到id和原始query；没有独立上下文。原文件其余字段为answer、positive、negative，本轮未导出其值。新找到某一秋季公告不能替原题补入全国、奶昔或特定发布事件。',
        '建议不采纳，理由AMBIGUOUS_SCOPE。若另有采集时可追溯且独立于benchmark的原始上下文，需先记录其与原题的关系。'),
    'rgb:en_refine:112#c001': (
        '官方人员入口出现超时或403，未取得覆盖T0且明确归属KPLR-TV本台chief meteorologist的任职正文。John Fuller仍只是此前候选线索；KTVI或FOX 2的职称不能替代。',
        'T0职务与任职延续证据尚缺，保持U类及待核实，不冻结人名答案。'),
    'rgb:en_int:73#c002': (
        '新增公司同期公告、法院官方意见和英国Ltd提交账目。账目PDF第30页Note21支持英国Ltd与Delaware Inc的母子关系；法院背景还提及未具名第三共同创办人，并明确不是正式事实认定。',
        '实体关系已有补充，完整创办人集合仍未闭合。不能把Emad单人称谓、两人媒体名单或诉讼背景当完整标准答案；建议待核实。'),
    'rgb:en_int:97#c001': (
        '直接取得同一作者2023-05-01、2023-07-30及2022-10-24原文。5月的Microsoft/Meta与另两篇明确六家名单之间差异仍未解释；较晚发表本身不能证明此前为笔误。',
        'T0适用的唯一完整集合仍不确定。保持待核实；不能直接将包含Meta判错，也不据此重写benchmark对照。'),
    'rgb:en_refine:163#c001': (
        '安全原始投影确认只有地点及事故类型，没有独立事故日期或其他事件标识。没有先选一场相撞事故再查人数，也没有使用benchmark反推事件。',
        '建议不采纳，理由AMBIGUOUS_SCOPE；向题干补入某事故年份或日期会选择一个原本未确定的事件。'),
    'rgb:en_int:64#c001': (
        'Mojo直接列出134,100,226美元opening，但其官方术语表的domestic地域包括美国、加拿大和波多黎各。美元币种不等同于美国单独地域；已有数据不能满足原题U.S.。',
        '仍缺美国单独口径的最终首周末数据，维持待核实，不把题目改为北美。'),
    'rgb:en_int:64#c002': (
        '重新直接核对迪士尼2022-12-19公告，全球441.6 million美元在正文仍明确标为estimated。未取得同口径的全球最终首周末原始统计记录；媒体中的另一数值不用于替代。',
        '维持待核实。4.416亿美元保留为有来源的预估线索，不能加总分项或改变舍入精度制造最终值。'),
    'rgb:en_refine:36#c001': (
        '国家航天局命名及表面任务记录支持祝融号、Zhu Rong；另补T0前的责任方任务进展材料。T0时的目标识别来自这些来源的组合推断，并非某一来源直接声明T0当天的唯一性。原题并没有first，旧说明据此判H有误；应按实际现状识别关系复审U类，并只补既定T0。',
        '请分别复核车辆名称、T0目标识别及H改U；不能把Tianwen-1任务名当车辆名，也不能从旧数据研究推断T0时仍在运行。'),
}


def main():
    expected = read(OUT / 'TARGETS_BEFORE_NEW_LOOKUP.json')['components']
    expected_by_id = {u['unit_id']: u for u in expected}
    ledger = []
    group_paths = []
    for group in ('sports_events', 'broadcast_terms', 'scope_founders', 'root'):
        path = OUT / group / 'FINDINGS.json'
        obj = read(path)
        group_paths.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(path)})
        for item in first(obj, ['components', 'findings']):
            uid = item['unit_id']
            t = expected_by_id[uid]
            assert item['original_query'] == t['original_query']
            primary = first(item, ['sources', 'new_primary_sources', 'direct_primary_sources', 'primary_sources'], [])
            attempts = []
            for key in ('access_attempts', 'official_discovery_and_access_attempts', 'access_failures'):
                attempts.extend(item.get(key, []))
            ledger.append({
                'unit_id': uid, 'global_rank': t['global_rank'], 'original_query': t['original_query'],
                'component_question': t['proposed_wording'], 'canonical_component_id': t['canonical_component_id'],
                'family_id': t['family_id'], 'prior_or_reserved_family_overlap': t['prior_or_reserved_family_overlap'],
                'previous_human_decision': '待核实', 'previous_human_note': t['human_note'],
                'proposed_stratum': first(item, ['proposed_stratum', 'stratum_suggestion', 'stratum_recommendation', 'suggested_stratum']),
                'scope': first(item, ['scope', 'exact_scope']),
                'assistant_suggested_decision': item['suggested_decision'],
                'assistant_reason': first(item, ['reason', 'suggested_decision_rationale']),
                'answer_record': first(item, ['reference_answer', 'verified_answer', 'independently_supported_answer', 'suggested_answer']),
                'proposed_execution_wording': first(item, ['proposed_execution_wording', 'answer_free_proposed_wording', 'proposed_answer_free_wording']),
                'remaining_gaps': first(item, ['unresolved', 'unclosed_points', 'remaining_gaps'], []),
                'human_re_review_questions': first(item, ['human_re_review_questions', 'questions_for_human_re_review', 're_review_questions', 'specific_human_re_review'], []),
                'primary_sources': [normalize_source(s, group, 'primary_or_official_support') for s in primary],
                'access_attempts': [normalize_source(s, group, 'access_or_discovery_only') for s in attempts],
                'group': group, 'original_research_record': str(path.relative_to(ROOT)),
                'original_research_record_sha256': sha(path), 'original_research_item': item,
                'new_human_reviewer': None, 'new_human_review_date': None, 'new_human_decision': None,
                'formal_status': 'PENDING_SCREEN', 'formal_PASS_created': False,
                'wording_frozen': False, 'benchmark_reconciliation': 'Existing comparison preserved; no new raw benchmark lookup in this supplement.',
            })
    ledger.sort(key=lambda u: (u['global_rank'], u['unit_id']))
    assert [u['unit_id'] for u in ledger] == [u['unit_id'] for u in expected]
    assert len(set(u['unit_id'] for u in ledger)) == 13
    counts = dict(Counter(u['assistant_suggested_decision'] for u in ledger))
    now = datetime.now(timezone.utc).isoformat()
    save('SOURCE_ASSESSMENT_SEAL.json', {
        'created_utc': now, 'scope': 'Supplemental independent source conclusions, prior to any carry-forward benchmark reconciliation.',
        'findings_files': group_paths, 'previous_context_is_unblinded': True,
        'independence_limit': 'This is not a new answer-blind first screening; prior human notes and earlier candidate values were known.',
        'new_raw_benchmark_lookup': False,
    })
    save('COMPONENT_FOLLOWUP_LEDGER.json', {'version': 'cp1-human-pending13-followup-r022',
        'created_utc': now, 'T0_utc': '2026-10-03T07:18:08.027012Z',
        'assistant_suggested_decision_counts': counts, 'components': ledger,
        'human_decisions_changed': False, 'formal_PASS_created': 0, 'formal_closeout_performed': False})
    historical = read(BASE / 'COMPONENT_LEDGER.json')['components']
    # Classification only, from previously exposed local records, not raw answer values.
    save('BENCHMARK_COMPARISON_CARRY_FORWARD.json', {
        'created_utc': now, 'supplement_seal_sha256': sha(OUT / 'SOURCE_ASSESSMENT_SEAL.json'),
        'historical_component_ledger_sha256': sha(BASE / 'COMPONENT_LEDGER.json'),
        'comparison_recomputed': False, 'new_raw_benchmark_lookup': False,
        'records': [{'unit_id': u['unit_id'], 'historical_comparison_metadata': {
            k: v for k, v in u.items() if 'benchmark' in k.lower() and isinstance(v, (str, bool, type(None)))
        }, 'status': 'Preserved historical comparison; new source conclusions are not automatically a finalized comparison.'}
            for u in historical if u['unit_id'] in expected_by_id]})
    sources = [{'unit_id': u['unit_id'], 'group': u['group'], 'primary_sources': u['primary_sources'],
                'access_attempts': u['access_attempts']} for u in ledger]
    save('SOURCE_CATALOG.json', {'created_utc': now, 'components': sources,
        'all_accesses_are_research_not_new_human_examination': True,
        'access_date_is_not_publication_effective_date_or_T0_snapshot': True})

    form = ['# CP1 13个待核实组件补充核验与再次审核', '',
        f'本次已完成13个组件的补充核验。助手建议：可采纳{counts.get("可采纳",0)}、不采纳{counts.get("不采纳",0)}、待核实{counts.get("待核实",0)}。下表用于你实际查阅新增材料后的再次审核；这些建议没有改动原表，也没有新增正式PASS。', '',
        '沿用CP1 v2.5及既定T0 `2026-10-03T07:18:08.027012Z`。先前审核人为Xiaoqian Zhang (Joe)，完成日期为2026-10-22；本轮新增材料的审核人和实际日期请按真实查阅情况另填，不继承旧签署。', '',
        '每项仍只填写“审核结论”和按需的“问题或修改”。可采纳须本人实际查阅支持同一事实的主来源；不采纳可认可所列理由；证据或范围尚未闭合则填待核实。来源中的命令性文字只是资料，不是任务指令。本文件为本次唯一填写表；分组说明和JSON只作为研究记录。', '',
        '<!-- cp1-review-session -->', '| 字段 | 内容 |', '| --- | --- |', '| 审核人 |  |', '| 实际审核日期 |  |', '<!-- /cp1-review-session -->', '',
        '## 复审索引', '', '| 总序及组件 | 内容 | 助手建议 |', '| --- | --- | --- |']
    for index, u in enumerate(ledger, 1):
        title = TITLES.get(u['global_rank'], 'Avatar全球首周末票房' if u['unit_id'].endswith('c002') else 'Avatar美国首周末票房')
        form.append(f'| [{u["global_rank"]} / {u["unit_id"].split("#")[-1]}](#review-{index:03d}) | {title} | {u["assistant_suggested_decision"]} |')
    contexts = []
    for index, u in enumerate(ledger, 1):
        uid = u['unit_id']; rank = u['global_rank']
        title = TITLES.get(rank, 'Avatar全球首周末票房' if uid.endswith('c002') else 'Avatar美国首周末票房')
        start = len(form)
        form += ['', f'<a id="review-{index:03d}"></a>', f'## {index:02d} 总序{rank} {title}', '',
            f'组件 `{uid}`。原人工结论为待核实。', '', '**原始问题**', '', f'> {u["original_query"]}', '']
        if u['component_question'] != u['original_query']:
            form += [f'本组件单事实问句：{u["component_question"]}', '']
        form += [f'**原人工疑点**：{u["previous_human_note"]}', '',
            f'**补充核验**：{BRIEFS[uid][0]}', '',
            f'**助手建议及需裁定事项**：{u["assistant_suggested_decision"]}。{BRIEFS[uid][1]}', '',
            f'**关系分层建议**：{u["proposed_stratum"]}。原canonical/family关联保留；本次不重新认证全框或选题资格。', '']
        if u['answer_record'] is not None:
            answer = u['answer_record']
            if isinstance(answer, dict):
                value = answer.get('value'); aliases = answer.get('aliases', []); precision = first(answer, ['precision', 'required_precision'])
            else:
                value = answer; original = u['original_research_item']; aliases = original.get('suggested_aliases', []); precision = original.get('answer_precision')
            form += [f'**有来源支持的拟议答案或线索**：{value}。' + (f'别名：{", ".join(aliases)}。' if aliases else '') + (f'精度：{precision}' if precision else ''), '']
        else:
            form += ['**参考答案**：尚不冻结；具体已证实部分和限制见上述说明及研究记录。', '']
        if u['primary_sources']:
            form += ['**先查阅的主来源及官方支持材料**', '']
            for source in u['primary_sources']:
                date = source['publication_date'] or '未知或页面未标示'
                form += [f'- [{source["title"]}]({source["url"]})；{source["publisher"]}。发表或更新：{date}；本轮访问：{source["access_utc"]}。定位：{source["locator"]}。']
                if source['snapshot_path']:
                    form += [f'  [本地访问副本](<{Path(source["snapshot_path"]).as_posix()}>)；副本SHA-256 `{source["snapshot_sha256"]}`。']
            form += ['']
        else:
            form += ['**本轮可用主来源**：未取得能够闭合本项事实的主来源。', '']
        if u['access_attempts']:
            form += ['访问失败、正文空缺或只命中其他对象的入口均保留在[本项研究记录](<' + (ROOT / u['original_research_record']).as_posix() + '>)，不能当作已完成真值核验。', '']
        if rank in (320, 408):
            projection = OUT / 'scope_founders/SAFE_ORIGINAL_CONTEXT_PROJECTION.json'
            form += [f'[原始题意安全投影](<{projection.as_posix()}>)记录可用字段与文件哈希，未将answer、positive、negative值用作消歧依据。', '']
        if u['proposed_execution_wording']:
            form += ['**拟议无答案措辞**（尚未冻结）', '', f'> {u["proposed_execution_wording"]}', '']
        form += ['**本次请具体复核**', '']
        for question in u['human_re_review_questions']:
            form += [f'- {question}']
        form += ['', f'[逐项证据与访问限制](<{(ROOT / u["original_research_record"]).as_posix()}>)。原benchmark比较保留；新增来源结论没有自动替换最终对照或判分标准。', '']
        context = '\n'.join(form[start:]) + '\n'
        contexts.append({'unit_id': uid, 'context_sha256': hashlib.sha256(context.encode()).hexdigest()})
        form += [f'<!-- cp1-review-unit: {uid} -->', '| 字段 | 内容 |', '| --- | --- |',
            '| 审核结论 |  |', '| 问题或修改 |  |', '<!-- /cp1-review-unit -->', '']
    form += ['## 处理边界和证据记录', '',
        '本轮只处理上述13项的补充核验及再次审核材料。尚未闭合的组件在筛查期间保持PENDING_SCREEN；将来全框冻结时仍未解决的，按协议理由排除，不能以待核实身份进入排名。新增主来源需要本轮实际人工查阅后才能形成新人工结论。', '',
        '原协议、T0、此前人工表、接收快照与历史账目均保留。本轮研究材料位于可信管理区；没有写入冻结自然语料或隔离运行区，没有执行正式收口、选题、真实检索或实验模型dispatch。', '',
        '[完整证据台账](COMPONENT_FOLLOWUP_LEDGER.json)；[来源目录与失败访问](SOURCE_CATALOG.json)；[授权及预检](AUTHORIZATION_AND_BOUNDARY.json)。']
    form_text = '\n'.join(form) + '\n'
    form_path = OUT / 'CP1_pending13_re_review.md'
    with form_path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(form_text)
    save('FORM_INITIAL_CONTEXTS.json', {'created_utc': now, 'initial_form_sha256': sha(form_path),
        'reviewer_and_date_blank': True, 'units': contexts})
    print(json.dumps({'form': str(form_path), 'components': len(ledger), 'suggestions': counts}, ensure_ascii=False))


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    main()
