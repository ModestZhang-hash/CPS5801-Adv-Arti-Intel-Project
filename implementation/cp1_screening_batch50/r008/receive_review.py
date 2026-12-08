"""Receive the user's completed review without changing the form or closing the batch."""
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001'
OUT = BASE / 'followup_20261014_r001'
FORM = BASE / 'CP1_batch150_screening.md'
DECISIONS = {'可采纳', '不采纳', '待核实'}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def save(name, value):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')

def main():
    OUT.mkdir(exist_ok=True)
    before = FORM.read_bytes()
    text = before.decode('utf-8-sig')
    session = re.search(r'<!-- cp1-review-session -->(.*?)<!-- /cp1-review-session -->', text, re.S).group(1)
    reviewer = re.search(r'^\| 审核人 \|([^|]*)\|', session, re.M).group(1).strip()
    original_date = re.search(r'^\| 实际审核日期 \|([^|]*)\|', session, re.M).group(1).strip()
    assert reviewer and original_date
    # 10/14/2026 is unambiguously MM/DD/YYYY: 14 cannot be a month.
    actual_date = datetime.strptime(original_date, '%m/%d/%Y').date().isoformat()
    registered = json.loads((BASE / 'REVIEW_ASSISTANT_RECORDS.json').read_text(encoding='utf-8'))['units']
    expected = [u['unit_id'] for u in registered]
    units = []
    blocks = re.findall(r'<a id="record-(\d+)"></a>(.*?)(?=<a id="record-|## 辅助记录|\Z)', text, re.S)
    assert len(blocks) == 150
    for rank_text, block in blocks:
        original_query = re.search(r'\*\*原始问题\*\*：(.*)', block).group(1).strip()
        for uid, fields in re.findall(r'<!-- cp1-review-unit: ([^\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->', block, re.S):
            decision = re.search(r'^\| 审核结论 \|([^|]*)\|', fields, re.M).group(1).strip()
            note = re.search(r'^\| 问题或修改 \|([^|]*)\|', fields, re.M).group(1).strip()
            assert decision in DECISIONS
            units.append({'unit_id': uid, 'batch_rank': int(rank_text), 'global_rank': int(rank_text) + 50,
                          'original_query': original_query, 'human_decision': decision, 'human_note': note,
                          'reviewer': reviewer, 'actual_review_date': actual_date,
                          'human_examination_attestation': '可采纳 — 本人查阅原始来源，确认题意、时间范围、参考答案及已列明的资格说明' if decision == '可采纳' else None,
                          'formal_PASS_created': False})
    assert [u['unit_id'] for u in units] == expected and len(set(expected)) == 180
    pending = [u for u in units if u['human_decision'] == '待核实']
    assert len(pending) == 13
    boundary = json.loads((ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json').read_text())
    assert boundary['real_dispatch_enabled'] is False
    receipt = {'version': 'cp1-next150-review-receipt-r008', 'received_utc': datetime.now(timezone.utc).isoformat(),
               'source_form': str(FORM.relative_to(ROOT)), 'source_form_sha256': digest(before),
               'reviewer': reviewer, 'actual_review_date_raw': original_date, 'actual_review_date': actual_date,
               'date_normalization_reason': 'Unambiguous month/day/year supplied by the human; precision is day, no examination time fabricated.',
               'parents': 150, 'units': 180, 'human_decision_counts': dict(Counter(u['human_decision'] for u in units)),
               'all_decisions_valid': True, 'blank_decisions': 0, 'units_received': units,
               'authorization': 'Receive identity/date and independently investigate 13 pending units; wait for user completion confirmation before requesting batch closeout authorization.',
               'batch_closeout_authorized': False, 'selection_authorized': False, 'real_dispatch_enabled': False,
               'T0_utc': boundary['T0_utc'], 'protocol_sha256': boundary['protocol_sha256']}
    save('HUMAN_REVIEW_RECEIPT.json', receipt)
    save('PENDING_13_INPUT.json', pending)
    with (OUT / 'HUMAN_FORM_RECEIVED_SNAPSHOT.md').open('xb') as stream:
        stream.write(before)
    save('TASK_PROGRESS.json', {'task1_complete': True, 'task2_completed': 0, 'task2_total': 13,
                                'batch_closeout_started': False, 'awaiting_user_completion_confirmation': False})
    assert FORM.read_bytes() == before
    print(json.dumps({k: receipt[k] for k in ('reviewer', 'actual_review_date', 'parents', 'units', 'human_decision_counts', 'source_form_sha256')}, ensure_ascii=False))

if __name__ == '__main__':
    main()
