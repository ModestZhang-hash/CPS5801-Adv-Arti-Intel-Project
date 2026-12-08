"""Transcribe the user's actual first re-review without creating formal PASS."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001'
FOLLOWUP = BASE / 'review_followups/pending13_20261022_r001'
FORM = FOLLOWUP / 'CP1_pending13_re_review.md'
OUT = FOLLOWUP / 'human_review_receipts/record258_20261022_r001'
UID = 'rgb:en_refine:30#c001'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, data):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main():
    before = FORM.read_bytes()
    text = before.decode('utf-8-sig')
    pattern = r'(<!-- cp1-review-unit: ' + re.escape(UID) + r' -->\s*)(.*?)(<!-- /cp1-review-unit -->)'
    matches = list(re.finditer(pattern, text, re.S))
    assert len(matches) == 1
    match = matches[0]
    fields = match.group(2)
    assert re.findall(r'^\| 审核结论 \|([^|\r\n]*)\|', fields, re.M) == ['  ']
    assert re.findall(r'^\| 问题或修改 \|([^|\r\n]*)\|', fields, re.M) == ['  ']
    new_fields = fields.replace('| 审核结论 |  |', '| 审核结论 | 可采纳 |', 1)
    note = ('用户报告已查阅参考链接并完成人工审核，确认挪威为北京2022冬奥会奖牌总数量最多的国家。'
            '审核人：Xiaoqian Zhang (Joe)；本次实际审核日期：2026-10-22。')
    new_fields = new_fields.replace('| 问题或修改 |  |', '| 问题或修改 | ' + note + ' |', 1)
    # Preserve the source byte encoding and line endings by replacing only
    # this explicitly identified human field block.
    old_bytes = fields.encode('utf-8')
    assert before.count(old_bytes) >= 1
    field_start = len(text[:match.start(2)].encode('utf-8')) + (3 if before.startswith(b'\xef\xbb\xbf') else 0)
    field_end = field_start + len(old_bytes)
    assert before[field_start:field_end] == old_bytes
    after = before[:field_start] + new_fields.encode('utf-8') + before[field_end:]
    unit_re = r'<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->'
    old_units = dict(re.findall(unit_re, text, re.S))
    new_units = dict(re.findall(unit_re, after.decode('utf-8-sig'), re.S))
    assert len(old_units) == len(new_units) == 13
    assert [uid for uid in old_units if old_units[uid] != new_units[uid]] == [UID]
    historical_form = BASE / 'CP1_batch250_screening.md'
    historical_hash = sha(historical_form.read_bytes())
    sealed_ledger = FOLLOWUP / 'COMPONENT_FOLLOWUP_LEDGER.json'
    ledger_hash = sha(sealed_ledger.read_bytes())
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / 'FORM_BEFORE_THIS_REVIEW.md').open('xb').write(before)
    now = datetime.now(timezone.utc)
    record = {
        'version': 'cp1-chat-human-re-review258-r023',
        'recorded_utc': now.isoformat(),
        'recorded_date_shanghai': now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        'unit_id': UID, 'global_rank': 258,
        'original_query': 'Which country won the most medals at the 2022 Winter Olympics?',
        'reviewer': 'Xiaoqian Zhang (Joe)',
        'reviewer_identity_source': 'User supplied identity earlier in this same chat; same user continuing the review.',
        'actual_human_review_date': '2026-10-22', 'date_precision': 'day',
        'actual_human_review_clock_time': None,
        'user_decision_message_verbatim': '经过我对参考链接的查阅和人工审核，最终的审核结论为：可采纳。挪威确实为获得奖牌总数量最多的国家。',
        'user_date_reply_verbatim': '2026-10-22',
        'human_decision': '可采纳', 'human_primary_source_review_attested': True,
        'human_confirmed_answer': 'Norway / 挪威',
        'human_confirmed_scope': '2022 Winter Olympics, total number of medals',
        'previously_presented_urls': [
            'https://www.olympics.com/en/olympic-games/beijing-2022/medals',
            'https://www.olympics.com.au/games/beijing-2022/'],
        'individually_attested_source_urls': None,
        'source_attestation_limit': 'User attests reading reference links collectively; no exact per-URL locator or examination clock time is invented.',
        'wording_frozen': False, 'formal_PASS_created': False, 'formal_closeout_performed': False,
        'form': str(FORM.relative_to(ROOT)), 'form_sha256_before': sha(before),
        'form_sha256_after': sha(after), 'only_unit_human_fields_changed': UID,
        'shared_form_session_header_unchanged': True,
        'metadata_note': 'This item identity/date is recorded in its note and receipt; the shared blank session header is not applied to other unreviewed items.',
        'prior_source_assessments_and_initial_delivery_manifest_unchanged': True,
        'new_source_lookup_or_screening': False, 'selection_or_dispatch_performed': False,
    }
    save('HUMAN_REVIEW_RECEIPT.json', record)
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    (OUT / 'FORM_AFTER_THIS_REVIEW.md').open('xb').write(after)
    assert sha(historical_form.read_bytes()) == historical_hash
    assert sha(sealed_ledger.read_bytes()) == ledger_hash
    pending_ledger = json.loads(sealed_ledger.read_text(encoding='utf-8'))['components']
    pending_ids = [u['unit_id'] for u in pending_ledger
                   if u['assistant_suggested_decision'] == '待核实' and u['unit_id'] != UID]
    assert len(pending_ids) == 7
    save('REVIEW_PROGRESS_AFTER_THIS_RECEIPT.json', {
        'created_utc': now.isoformat(), 'source_supplement_assessment_is_historical': True,
        'previously_pending_components': 8, 'newly_human_resolved_components': [UID],
        'remaining_pending_components': 7, 'remaining_pending_ids': pending_ids,
        'current_form_sha256': sha(after), 'receipt': 'HUMAN_REVIEW_RECEIPT.json',
        'existing_three_acceptance_and_two_exclusion_suggestions_not_reinterpreted_as_new_per_item_source_attestations': True,
        'formal_PASS_created': 0, 'formal_closeout_performed': False,
    })
    save('VALIDATION.json', {
        'passed': FORM.read_bytes() == after, 'changed_human_blocks': [UID],
        'other_12_human_blocks_unchanged': True,
        'shared_header_not_used_to_backfill_other_review_dates': True,
        'human_review_date_from_explicit_reply': '2026-10-22',
        'historical_batch_form_unchanged': True, 'historical_batch_form_sha256': historical_hash,
        'sealed_source_followup_ledger_unchanged': True, 'sealed_source_followup_ledger_sha256': ledger_hash,
        'source_delivery_manifest_now_historical_for_human_editable_form': True,
        'formal_PASS_created': False,
    })
    save('ARTIFACT_HASH_MANIFEST.json', {
        'created_utc': now.isoformat(),
        'files': {p.name: sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file()},
    })
    print(json.dumps({'registered': UID, 'decision': '可采纳', 'review_date': '2026-10-22',
                      'remaining_pending': len(pending_ids), 'receipt': str(OUT)}, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
