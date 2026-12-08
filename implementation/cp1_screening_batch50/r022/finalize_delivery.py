"""Validate source provenance, preserved history and the new blank re-review form."""
from collections import Counter
from datetime import datetime, timezone, timedelta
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


def save(name, value):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def main():
    now = datetime.now(timezone.utc)
    historical = read(OUT / 'HISTORICAL_PRESERVATION_BASELINE.json')['files']
    drift = [row['path'] for row in historical if not (ROOT / row['path']).is_file()
             or sha(ROOT / row['path']) != row['sha256']]
    assert not drift, drift
    targets = read(OUT / 'TARGETS_BEFORE_NEW_LOOKUP.json')['components']
    ledger = read(OUT / 'COMPONENT_FOLLOWUP_LEDGER.json')['components']
    expected = [unit['unit_id'] for unit in targets]
    assert [unit['unit_id'] for unit in ledger] == expected
    assert len(set(expected)) == 13
    counts = dict(Counter(unit['assistant_suggested_decision'] for unit in ledger))
    assert counts == {'待核实': 8, '可采纳': 3, '不采纳': 2}
    assert all(unit['formal_status'] == 'PENDING_SCREEN' and unit['formal_PASS_created'] is False
               and unit['wording_frozen'] is False and unit['new_human_reviewer'] is None
               and unit['new_human_review_date'] is None and unit['new_human_decision'] is None
               for unit in ledger)
    receipt = read(BASE / 'review_followups/receipt_20261022_r001/HUMAN_REVIEW_RECEIPT.json')
    original_form = BASE / 'CP1_batch250_screening.md'
    assert sha(original_form) == receipt['source_form_sha256']
    new_form = OUT / 'CP1_pending13_re_review.md'
    text = new_form.read_text(encoding='utf-8')
    units = re.findall(r'<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->', text, re.S)
    assert [uid for uid, _ in units] == expected
    for uid, fields in units:
        assert re.findall(r'^\| 审核结论 \|([^|\r\n]*)\|\s*$', fields, re.M) == ['  '], uid
        assert re.findall(r'^\| 问题或修改 \|([^|\r\n]*)\|\s*$', fields, re.M) == ['  '], uid
    assert '| 审核人 |  |' in text and '| 实际审核日期 |  |' in text
    contexts = read(OUT / 'FORM_INITIAL_CONTEXTS.json')
    assert contexts['initial_form_sha256'] == sha(new_form)
    expected_contexts = {row['unit_id']: row['context_sha256'] for row in contexts['units']}
    for section in re.split(r'(?=\n<a id="review-)', text)[1:]:
        uid = re.search(r'<!-- cp1-review-unit: (.*?) -->', section).group(1)
        context = section.split('<!-- cp1-review-unit:')[0]
        assert hashlib.sha256(context.encode()).hexdigest() == expected_contexts[uid]
    local_links = []
    for target in re.findall(r'\]\(([^\n]+?)\)', text):
        target = target.strip('<>')
        if target.startswith(('https://', 'http://', '#')):
            continue
        path = Path(target)
        if not path.is_absolute():
            path = OUT / path
        assert path.is_file(), str(path)
        local_links.append(str(path))
    source_files_verified = 0
    for unit in ledger:
        for source in unit['primary_sources'] + unit['access_attempts']:
            for path_key, hash_key in [('snapshot_path', 'snapshot_sha256'), ('access_record_path', 'access_record_sha256')]:
                if source.get(path_key):
                    assert sha(source[path_key]) == source[hash_key]
                    source_files_verified += 1
    seal = read(OUT / 'SOURCE_ASSESSMENT_SEAL.json')
    for row in seal['findings_files']:
        assert sha(ROOT / row['path']) == row['sha256']
    pf_path = ROOT / 'outputs/cp1_isolation/r001/checks/20261022T154452736908Z/ISOLATION_PREFLIGHT.json'
    pf = read(pf_path)
    assert pf['passed'] is True and pf['model_dispatch_count'] == 0 and pf['real_retrieval_performed'] is False
    assert all(slot['passed'] and slot['protected_file_read_denials'] == 2446 for slot in pf['slots'])
    boundary = read(ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    assert boundary['real_dispatch_enabled'] is False
    save('ISOLATION_FINAL_VERIFICATION.json', {
        'recorded_utc': now.isoformat(), 'full_preflight_passed': True,
        'preflight_report': str(pf_path.relative_to(ROOT)), 'preflight_sha256': sha(pf_path),
        'private_file_count': pf['private_file_count'],
        'per_slot_protected_file_read_denials': [slot['protected_file_read_denials'] for slot in pf['slots']],
        'post_preflight_gate_passed': True,
        'gate_stdout': {'screening_boundary_verified': True, 'real_dispatch_enabled': False,
                        'T0_utc': boundary['T0_utc'], 'preflight_report': boundary['preflight_report']},
        'gate_pointer_note': 'Gate reports the original accepted control-report pointer; the fresh full preflight is separately bound above. No sealed control pointer/baseline was refreshed.',
        'scope': pf['scope'], 'future_real_experiments_not_certified': True,
    })
    save('DELIVERY_VALIDATION.json', {
        'passed': True, 'validated_utc': now.isoformat(),
        'historical_files_checked': len(historical), 'historical_drift': drift,
        'original_human_form_unchanged': True, 'original_human_form_sha256': sha(original_form),
        'target_components': 13, 'target_raw_parents': len(set(unit['global_rank'] for unit in ledger)),
        'target_ids_exact': True, 'assistant_suggested_decision_counts': counts,
        'all_new_human_decisions_blank': True, 'new_review_identity_and_date_blank': True,
        'all_form_context_hashes_match': True, 'all_source_findings_hashes_match_seal': True,
        'source_file_references_and_hashes_checked': source_files_verified,
        'local_link_occurrences_checked': len(local_links), 'local_links_valid': True,
        'independent_read_only_review': 'All 13 IDs and suggestions checked by another trusted research assistant; broadcast-source statements consistent. Separate peer review addressed and resolved the 494 T0 referent evidence gap with added primary programme records and explicit inference.',
        'preflight_and_post_gate_passed': True, 'protocol_sha256': boundary['protocol_sha256'],
        'T0_utc': boundary['T0_utc'], 'formal_PASS_created': 0,
        'formal_closeout_performed': False, 'selection_or_ranking_performed': False,
        'real_retrieval_performed': False, 'experimental_model_dispatches': 0,
    })
    save('TASK_STATUS.json', {
        'created_utc': now.isoformat(), 'date_shanghai': now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        'authorized_source_supplementation_complete': True, 'supplemented_components': 13,
        'human_re_review_required': True, 'human_re_review_form': 'CP1_pending13_re_review.md',
        'suggested_acceptance': ['261 c001', '280 c001', '494 c001'],
        'suggested_scope_exclusion': ['320 c001', '408 c001'],
        'still_pending': ['258 c001', '284 c001', '305 c001', '345 c001', '347 c002', '357 c001', '462 c001', '462 c002'],
        'human_new_decisions_recorded': 0, 'formal_PASS_created': 0,
        'formal_closeout_started': False, 'selection_authorized': False, 'real_dispatch_enabled': False,
    })
    files = [path for path in OUT.rglob('*') if path.is_file()]
    save('DELIVERY_MANIFEST.json', {
        'created_utc': now.isoformat(), 'human_editable_form': 'CP1_pending13_re_review.md',
        'hash_semantics': 'Delivery-time hashes; later human edits to the designated form require a new receipt version and must not be overwritten.',
        'files': [{'path': str(path.relative_to(OUT)), 'bytes': path.stat().st_size, 'sha256': sha(path)}
                  for path in sorted(files)],
        'implementation_files': [{'path': str(path.relative_to(ROOT)), 'sha256': sha(path)}
                                 for path in sorted(Path(__file__).parent.glob('*.py'))],
    })
    print(json.dumps({'passed': True, 'historical_files_unchanged': len(historical),
                      'new_artifacts': len(files) + 1, 'source_hash_references_checked': source_files_verified,
                      'suggestions': counts, 'form': str(new_form)}, ensure_ascii=False))


if __name__ == '__main__':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    main()
