"""Register the completed human form; no source screening or formal closeout."""
from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001'
FORM = BASE / 'CP1_batch250_screening.md'
OUT = BASE / 'review_followups/receipt_20261022_r001'
REVIEWER = 'Xiaoqian Zhang (Joe)'
COMPLETION_DATE = '2026-10-22'
ALLOWED = {'可采纳', '不采纳', '待核实'}
UNIT_RE = r'<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, data):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main():
    boundary_path = ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json'
    boundary_bytes = boundary_path.read_bytes()
    boundary = json.loads(boundary_bytes)
    assert boundary['real_dispatch_enabled'] is False
    assert boundary['T0_utc'] == '2026-10-03T07:18:08.027012Z'
    assert boundary['protocol_sha256'] == '1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1'
    before = FORM.read_bytes()
    text = before.decode('utf-8-sig')
    parent_re = r'<a id="record-(\d+)"></a>(.*?)(?=<a id="record-|\Z)'
    parents = re.findall(parent_re, text, re.S)
    assert len(parents) == 250
    registered_bytes = (BASE / 'COMPONENT_LEDGER.json').read_bytes()
    registered = json.loads(registered_bytes)['components']
    expected_ids = [unit['unit_id'] for unit in registered]
    registered_by_id = {unit['unit_id']: unit for unit in registered}
    units = []
    for rank_text, body in parents:
        rank = int(rank_text)
        assert re.search(rf'^## {rank:03d}／总序{rank + 250} · ', body, re.M)
        for uid, fields in re.findall(UNIT_RE, body, re.S):
            decisions = re.findall(r'^\| 审核结论 \|([^|\r\n]*)\|\s*$', fields, re.M)
            notes = re.findall(r'^\| 问题或修改 \|([^|\r\n]*)\|\s*$', fields, re.M)
            assert len(decisions) == len(notes) == 1, uid
            decision, note = decisions[0].strip(), notes[0].strip()
            assert decision in ALLOWED, uid
            assert registered_by_id[uid]['batch_rank'] == rank
            units.append({
                'unit_id': uid, 'batch_rank': rank, 'global_rank': rank + 250,
                'human_decision': decision, 'human_note': note,
                'reviewer': REVIEWER,
                'human_review_completion_date': COMPLETION_DATE,
                'completion_date_precision': 'day',
                'individual_source_examination_date_or_time': None,
                'formal_PASS_created': False,
            })
    assert [int(rank) for rank, _ in parents] == list(range(1, 251))
    assert [unit['unit_id'] for unit in units] == expected_ids
    assert len(units) == len(set(expected_ids)) == 300
    counts = dict(Counter(unit['human_decision'] for unit in units))
    assert counts == {'可采纳': 134, '不采纳': 153, '待核实': 13}

    old_status = ('沿用 CP1 v2.5 和 T0 `2026-10-03T07:18:08.027012Z`。全部300个组件的人工结论留空，当前没有新增正式 PASS；'
                  '未执行正式收口、最终选题、排序或真实 dispatch。已封存的独立研究记录先于本批benchmark读取。'
                  '原始父benchmark在需要时完整保留，不能作为真值依据。')
    new_status = ('沿用 CP1 v2.5 和 T0 `2026-10-03T07:18:08.027012Z`。截至用户提供的审核完成日期2026-10-22，'
                  '300个组件均已填写人工结论：可采纳134、不采纳153、待核实13，无空白。'
                  '审核人及完成日期依据本轮用户声明登记；日期精度为日，未补造逐条来源查阅日期或时刻。'
                  '本次仅接收人工填写结果，当前没有新增正式 PASS；未执行正式收口、最终选题、排序或真实 dispatch。'
                  '接收记录见 [HUMAN_REVIEW_RECEIPT.json](review_followups/receipt_20261022_r001/HUMAN_REVIEW_RECEIPT.json)。'
                  '已封存的独立研究记录先于本批benchmark读取。原始父benchmark在需要时完整保留，不能作为真值依据。')
    changes = [
        ('| 审核人 |  |', f'| 审核人 | {REVIEWER} |'),
        ('| 实际审核日期 |  |', f'| 实际审核日期 | {COMPLETION_DATE} |'),
        (old_status, new_status),
    ]
    after = before
    for old, new in changes:
        assert after.count(old.encode('utf-8')) == 1
        after = after.replace(old.encode('utf-8'), new.encode('utf-8'), 1)
    updated = after.decode('utf-8-sig')
    assert re.findall(UNIT_RE, updated, re.S) == re.findall(UNIT_RE, text, re.S)
    assert re.findall(parent_re, updated, re.S) == parents
    OUT.mkdir(parents=True, exist_ok=False)
    with (OUT / 'HUMAN_FORM_BEFORE_ADMINISTRATION.md').open('xb') as stream:
        stream.write(before)
    now = datetime.now(timezone.utc)
    save('ADMINISTRATION_INTENT.json', {
        'created_utc': now.isoformat(), 'source_form_sha256_before': sha(before),
        'source_form_sha256_expected_after': sha(after),
        'changes': ['Enter user-supplied reviewer', 'Enter user-supplied completion date',
                    'Replace obsolete blank-form status with receipt counts and date semantics'],
        'human_decisions_or_notes_modified': False,
    })
    assert FORM.read_bytes() == before, 'Form changed during intake; original left untouched.'
    FORM.write_bytes(after)
    assert FORM.read_bytes() == after
    with (OUT / 'HUMAN_FORM_RECEIVED_SNAPSHOT.md').open('xb') as stream:
        stream.write(after)
    receipt = {
        'version': 'cp1-next250-administrative-human-review-receipt-r021',
        'received_utc': now.isoformat(),
        'received_date_shanghai': now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        'scope': 'Administrative receipt of existing human decisions only; no scientific adjudication.',
        'user_statement_reviewer_raw': '审核人：Xiaoqian Zhang (Joe)   实际审核完成日期：2026-10-22',
        'user_statement_form_completion_raw': '我已经在源文件中直接填写了审核结果',
        'reviewer': REVIEWER, 'human_review_completion_date': COMPLETION_DATE,
        'date_precision': 'day', 'date_semantics': 'User-supplied review completion date; not a claim that every source was examined that day.',
        'per_unit_examination_times_provided': False,
        'source_form': str(FORM.relative_to(ROOT)),
        'source_form_sha256_before_administration': sha(before),
        'source_form_sha256': sha(after),
        'component_ledger_sha256_historical': sha(registered_bytes),
        'parents': 250, 'units': 300, 'human_decision_counts': counts,
        'blank_decisions': 0, 'all_decisions_valid': True,
        'units_received': units,
        'source_examination_independently_verified_by_this_receipt': False,
        'human_decisions_and_notes_preserved_verbatim': True,
        'previous_delivery_manifests_are_historical': True,
        'previous_receipt_absent': True,
        'new_source_lookup_or_screening_performed': False,
        'preflight_run_this_receipt': False,
        'preflight_scope_note': 'Only administrative transcription and completeness checks; no additional source lookup, screening, retrieval or experiment execution.',
        'formal_closeout_authorized': False, 'formal_closeout_performed': False,
        'formal_PASS_created': 0, 'selection_authorized': False,
        'selection_or_ranking_performed': False, 'model_calls_performed': False,
        'real_dispatch_enabled': False,
        'T0_utc': boundary['T0_utc'], 'protocol_sha256': boundary['protocol_sha256'],
    }
    save('HUMAN_REVIEW_RECEIPT.json', receipt)
    save('PENDING_REVIEW_UNITS.json', [unit for unit in units if unit['human_decision'] == '待核实'])
    validation = {
        'passed': True, 'parents': 250, 'units': 300,
        'source_form_readback_matches': FORM.read_bytes() == after,
        'snapshot_matches_current_form': (OUT / 'HUMAN_FORM_RECEIVED_SNAPSHOT.md').read_bytes() == after,
        'all_300_ids_match_historical_ledger_order': True,
        'all_parent_record_blocks_unchanged': re.findall(parent_re, updated, re.S) == parents,
        'all_human_review_blocks_unchanged': re.findall(UNIT_RE, updated, re.S) == re.findall(UNIT_RE, text, re.S),
        'historical_component_ledger_unchanged': (BASE / 'COMPONENT_LEDGER.json').read_bytes() == registered_bytes,
        'boundary_control_file_unchanged': boundary_path.read_bytes() == boundary_bytes,
        'human_decision_counts': counts, 'blank_decisions': 0,
        'reviewer_and_date_match_user_statement': True,
        'completion_date_not_fabricated_as_individual_examination_time': True,
        'formal_PASS_created': False, 'formal_closeout_performed': False,
    }
    assert all(validation[key] for key in (
        'source_form_readback_matches', 'snapshot_matches_current_form',
        'all_parent_record_blocks_unchanged', 'all_human_review_blocks_unchanged',
        'historical_component_ledger_unchanged', 'boundary_control_file_unchanged'))
    save('VALIDATION.json', validation)
    save('ARTIFACT_HASH_MANIFEST.json', {
        'created_utc': now.isoformat(),
        'artifacts': {path.name: sha(path.read_bytes()) for path in sorted(OUT.iterdir()) if path.is_file()},
        'current_source_form_sha256': sha(FORM.read_bytes()),
    })
    print(json.dumps({'received': True, 'reviewer': REVIEWER,
                      'completion_date': COMPLETION_DATE, 'counts': counts,
                      'receipt': str(OUT / 'HUMAN_REVIEW_RECEIPT.json')}, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
