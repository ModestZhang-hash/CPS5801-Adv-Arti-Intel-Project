"""Current human form: two fields per unit; assistant readiness is separate."""
import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
FORM = 'CP1_batch50_screening.md'
DECISIONS = {'可采纳', '不采纳', '待核实'}


def digest(value):
    return hashlib.sha256(value).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def table_rows(text):
    rows = []
    for line in text.splitlines():
        if line.startswith('|'):
            cells = re.split(r'(?<!\\)\|', line)[1:-1]
            if len(cells) != 2:
                raise ValueError('填写表必须只有两列；内容中的竖线请写成 \\|。')
            key, value = (c.strip().replace('\\|', '|').replace('<br>', '\n') for c in cells)
            if key not in ('字段', '---'):
                rows.append((key, value))
    return rows


def unit_ids(data):
    return [uid for parent in data['batch'] for uid in
            (parent['component_ids'] or [parent['source_id'] + '#NO_COMPONENT'])]


def parse_form(text, expected):
    sessions = re.findall(r'<!-- cp1-review-session -->\s*(.*?)<!-- /cp1-review-session -->', text, re.S)
    if len(sessions) != 1:
        raise ValueError('必须保留一个批次审核人及实际审核日期填写区。')
    session_rows = table_rows(sessions[0])
    if [k for k, _ in session_rows] != ['审核人', '实际审核日期']:
        raise ValueError('批次填写区字段被修改。')
    session = dict(session_rows)
    if session['实际审核日期']:
        actual = session['实际审核日期']
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', actual):
            normalized = date.fromisoformat(actual)
        elif re.fullmatch(r'\d{4}/\d{1,2}/\d{1,2}', actual):
            normalized = date(*(int(part) for part in actual.split('/')))
        else:
            raise ValueError('实际审核日期须为 YYYY-MM-DD 或明确的年/月/日；不需要时分秒。')
        session['实际审核日期'] = normalized.isoformat()
    matches = re.findall(r'<!-- cp1-review-unit: ([^\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->', text, re.S)
    if [uid for uid, _ in matches] != expected:
        raise ValueError('审核单元缺失、重复、顺序改变或出现额外单元。')
    values = {}
    for uid, body in matches:
        rows = table_rows(body)
        if [k for k, _ in rows] != ['审核结论', '问题或修改']:
            raise ValueError(f'{uid} 必须仅有审核结论、问题或修改两项。')
        value = dict(rows)
        if value['审核结论'] and value['审核结论'] not in DECISIONS:
            raise ValueError(f'{uid} 结论须为可采纳／不采纳／待核实，或留空。')
        values[uid] = {'decision': value['审核结论'], 'note': value['问题或修改']}
    # Bind a human decision to the displayed parent material, excluding editable decisions.
    contexts = {}
    for block in re.split(r'(?=<!-- cp1-parent: )', text)[1:]:
        clean = re.sub(r'<!-- cp1-review-unit: .*?<!-- /cp1-review-unit -->', '', block, flags=re.S)
        clean = clean.split('## 辅助记录')[0].strip()
        context_hash = digest(clean.encode('utf-8'))
        for uid, _ in re.findall(r'<!-- cp1-review-unit: ([^\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->', block, re.S):
            contexts[uid] = context_hash
    if set(contexts) != set(expected):
        raise ValueError('原始记录块标记缺失。')
    return session, values, contexts


def assistant_gaps(record, out):
    """Validate actual assistant records, never a single readiness flag or human timing."""
    gaps = []
    truth = record.get('truth_record') or {}
    for key in ('confirmed_wording', 'scope', 'answer_type', 'required_proposition',
                'independent_answer', 'aliases_and_precision'):
        if not truth.get(key):
            gaps.append('助手真值记录未确认：' + key)
    proposed = record.get('proposed_component') or {}
    if truth.get('confirmed_wording') and truth['confirmed_wording'] != proposed.get('proposed_wording'):
        gaps.append('已确认题目与呈现题目不一致')
    checks = record.get('technical_checks') or {}
    for key in ('atomicity', 'duplicates', 'family', 'exposure', 'answer_free_wording', 'conflicts'):
        if checks.get(key) != 'VERIFIED':
            gaps.append('助手资格检查未完成：' + key)
    if checks.get('stratum') not in ('U', 'H'):
        gaps.append('助手分层未确认')
    evidence = record.get('verified_primary_evidence') or []
    if not evidence:
        gaps.append('原始来源证据记录未完成')
    for entry in evidence:
        for key in ('publisher', 'title', 'url', 'locator', 'evidence_description',
                    'applicable_scope', 'publication_and_effective_date', 'access_date_and_precision'):
            if not entry.get(key):
                gaps.append('来源证据缺项：' + key)
        if entry.get('snapshot_path'):
            target = (out / entry['snapshot_path']).resolve()
            if not target.is_relative_to(out.resolve()) or not target.is_file():
                gaps.append('来源快照路径无效')
            elif digest(target.read_bytes()) != entry.get('snapshot_sha256'):
                gaps.append('来源快照哈希不一致')
            if not entry.get('snapshot_permission'):
                gaps.append('来源快照许可未记录')
        else:
            proof = entry.get('limitation_evidence') or {}
            if not (entry.get('actual_snapshot_limitation') and isinstance(proof, dict) and proof.get('path')):
                gaps.append('原始快照或真实限制证据未记录')
            else:
                target = (out / proof['path']).resolve()
                if not target.is_relative_to(out.resolve()) or not target.is_file() or digest(target.read_bytes()) != proof.get('sha256'):
                    gaps.append('真实限制证据文件或哈希无效')
    comparison = record.get('benchmark_comparison') or {}
    if not (comparison.get('independent_truth_first') is True and
            comparison.get('result') in ('MATCH', 'DIFFERENCE', 'NOT_APPLICABLE') and
            comparison.get('preserved_raw_reference') and comparison.get('component_mapping') and
            (comparison.get('result') != 'DIFFERENCE' or comparison.get('explanation'))):
        gaps.append('独立来源核验后的 benchmark 比较未完成')
    if record.get('rule_exclusion'):
        gaps.append('已有排除约束；不能直接进入候选池')
    if record.get('zero_component'):
        gaps.append('零组件记录不能成为题目候选；如需拆分须另行处理')
    return gaps


def evaluate(data, assistant, session, values, contexts, events, out):
    latest = {}
    for event in events:
        latest[event['unit_id']] = event
    records = {r['unit_id']: r for r in assistant['units']}
    if list(records) != unit_ids(data) or len(records) != len(assistant['units']):
        raise ValueError('助手记录单元映射不一致。')
    units = []
    for uid, value in values.items():
        event = latest.get(uid)
        signed = bool(event and value['decision'] and event['decision'] == value['decision'] and
                      event['note'] == value['note'] and event['presentation_sha256'] == contexts[uid])
        gaps = assistant_gaps(records[uid], out)
        human_gaps = []
        if value['decision'] and not signed:
            human_gaps.append('结论尚未接收，或呈现资料变化后需要重新确认')
        known_reason = records[uid].get('exclusion_reason')
        if value['decision'] == '不采纳' and not (value['note'] or known_reason):
            human_gaps.append('不采纳尚无已列明理由；请补充一句问题')
        if value['decision'] == '可采纳' and value['note']:
            resolution = records[uid].get('human_problem_resolution') or {}
            if not (resolution.get('note_sha256') == digest(value['note'].encode('utf-8')) and
                    resolution.get('status') == 'RESOLVED' and resolution.get('explanation')):
                gaps.append('人工提出问题或修改，助手尚需核对处理')
        eligible = signed and not human_gaps and value['decision'] == '可采纳' and not gaps
        excluded = signed and not human_gaps and value['decision'] == '不采纳'
        units.append({'unit_id': uid, 'parent_id': records[uid]['parent_id'],
                      'human_decision': value['decision'] or None, 'problem_or_change': value['note'],
                      'human_record_received': signed, 'reviewer': event['reviewer'] if signed else None,
                      'actual_review_date': event['actual_review_date'] if signed else None,
                      'received_utc': event['received_utc'] if signed else None,
                      'human_record_gaps': human_gaps, 'assistant_record_complete': not gaps,
                      'assistant_record_gaps': gaps,
                      'candidate_pool_status': 'ELIGIBLE' if eligible else 'NOT_READY',
                      'formal_status': 'PASS' if eligible else 'EXCLUDED' if excluded else 'PENDING'})
    finalized = sum(all(u['human_record_received'] and not u['human_record_gaps'] and
                        u['human_decision'] in ('可采纳', '不采纳') for u in units if u['parent_id'] == p['source_id'])
                    for p in data['batch'])
    reviewed = sum(all(u['human_record_received'] and
                       u['human_decision'] in DECISIONS for u in units if u['parent_id'] == p['source_id'])
                   for p in data['batch'])
    counts = Counter(u['human_decision'] or '未审核' for u in units)
    return {'workflow_version': 'cp1-review-r003', 'parents': 50, 'components': 57,
            'zero_component_parents': 2, 'review_units': 59,
            'human_decision_counts': dict(counts), 'human_received_units': sum(u['human_record_received'] for u in units),
            'human_reviewed_parents': reviewed, 'human_review_submission_complete': reviewed == 50,
            'human_followup_units': sum(bool(u['human_record_gaps']) for u in units),
            'human_finalized_parents': finalized,
            'formal_PASS_components': sum(u['formal_status'] == 'PASS' for u in units),
            'formal_EXCLUDED_units': sum(u['formal_status'] == 'EXCLUDED' for u in units),
            'units': units, 'selection_authorized': False, 'real_dispatch_enabled': False}


def check(out=OUT, sync=False):
    workflow = read_json(out / 'REVIEW_WORKFLOW.json')
    data = read_json(out / 'review_data.json')
    assistant = read_json(out / 'REVIEW_ASSISTANT_RECORDS.json')
    expected = unit_ids(data)
    assert len(data['batch']) == 50 and len(data['components']) == 57 and len(expected) == 59
    text = (out / FORM).read_text(encoding='utf-8')
    assert re.findall(r'<!-- cp1-parent: ([^\n]+) -->', text) == [p['source_id'] for p in data['batch']]
    for protected in workflow['protected_files']:
        path = ROOT / protected['path']
        if digest(path.read_bytes()) != protected['sha256']:
            raise ValueError('受保护文件变化：' + str(path))
    session, values, contexts = parse_form(text, expected)
    log = out / 'REVIEW_LOG.jsonl'
    events = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines() if line] if log.exists() else []
    # Decisions that were already received retain their original reviewer/date.
    latest = {e['unit_id']: e for e in events}
    if sync:
        additions = []
        for uid, value in values.items():
            old = latest.get(uid)
            if old is None and not value['decision']:
                continue
            changed = old is None or old['decision'] != value['decision'] or old['note'] != value['note']
            if not changed:
                continue
            if value['decision'] and not all(session.values()):
                continue  # Draft saved in Markdown; never invent the person's identity/date.
            additions.append({'unit_id': uid, **value, 'reviewer': session['审核人'] or None,
                              'actual_review_date': session['实际审核日期'] or None,
                              'received_utc': datetime.now(timezone.utc).isoformat(),
                              'presentation_sha256': contexts[uid],
                              'human_primary_source_attestation': value['decision'] == '可采纳'})
        if additions:
            with log.open('a', encoding='utf-8', newline='\n') as handle:
                for event in additions:
                    handle.write(json.dumps(event, ensure_ascii=False) + '\n')
            events.extend(additions)
    state = evaluate(data, assistant, session, values, contexts, events, out)
    state['markdown_sha256'] = digest((out / FORM).read_bytes())
    if sync:
        state['system_checked_utc'] = datetime.now(timezone.utc).isoformat()
        write_json(out / 'REVIEW_STATE.json', state)
        counts = {k: v for k, v in state.items() if k not in ('units',)}
        write_json(out / 'resource_checkpoint.json', counts)
        write_json(out / 'TASK_STATUS.json', {
            'workflow': 'REVIEW_WORKFLOW.json', 'human_entry': FORM,
            'assistant_first_batch_assistance_complete': True, 'human_screening_complete': state['human_finalized_parents'] == 50,
            'human_review_submission_complete': state['human_review_submission_complete'],
            'human_reviewed_parents': state['human_reviewed_parents'],
            'formal_eligibility_complete': all(u['formal_status'] != 'PENDING' for u in state['units']),
            'current_status': 'HUMAN_DECISIONS_AND_ASSISTANT_MATERIAL_CHECKS_SEPARATE',
            'required_next': ('首轮人工审核已全部接收；待核实项及已列明的人工补充项尚需处理，可采纳项尚需补齐必要的助手材料。'
                              if state['human_review_submission_complete'] else
                              '人工查阅原始来源，填写审核结论；助手接收记录并补齐必要材料。'),
            'remaining_assistant_gaps': sum(bool(u['assistant_record_gaps']) for u in state['units']),
            'selection_authorized': False, 'real_dispatch_enabled': False,
            'T0_utc': data['activation']['T0_utc'], 'protocol_sha256': data['activation']['protocol_sha256']})
        write_json(out / 'completion_audit.json', {
            'workflow': 'REVIEW_WORKFLOW.json', 'human_entry': FORM,
            'legacy_audit_backup': workflow.get('backup', '') + '/completion_audit.json',
            'expected_parents': 50, 'expected_components': 57, 'expected_review_units': 59,
            'human_review_requirement': 'Actual primary-source examination, conclusion, and batch reviewer/date.',
            'assistant_completion_requirement': 'Necessary truth/source/technical records independently complete before formal PASS.',
            'human_review_submission_complete': state['human_review_submission_complete'],
            'human_reviewed_parents': state['human_reviewed_parents'],
            'human_finalized_parents': state['human_finalized_parents'], 'formal_PASS_components': state['formal_PASS_components'],
            'goal_complete': False,
            'remaining': ('Pending decisions, identified human follow-up and necessary assistant material checks.'
                          if state['human_review_submission_complete'] else
                          'Actual human decisions and necessary assistant material checks.'),
            'timing_statistics_retired_by_explicit_user_authorization': True,
            'scientific_protocol_and_sampling_unchanged': True, 'real_dispatch_enabled': False})
    return state


def main():
    parser = argparse.ArgumentParser(description='校验精简 Markdown 审核；--sync 接收新结论并更新汇总。')
    parser.add_argument('--sync', action='store_true')
    args = parser.parse_args()
    result = check(sync=args.sync)
    print(json.dumps({k: v for k, v in result.items() if k != 'units'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
