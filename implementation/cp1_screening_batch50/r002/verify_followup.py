"""Verify batch follow-up coverage, file preservation and the new isolation evidence."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT = BATCH / 'source_followup_20261003'
CHECK = ROOT / 'outputs/cp1_isolation/r001/checks/20261003T141015144690Z'

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    auth = load(OUT / 'SESSION_AUTHORIZATION_AND_PRESERVATION.json')
    changed = [r['path'] for r in auth['original_files'] if digest(Path(r['path'])) != r['sha256']]
    manifest = load(OUT / 'FOLLOWUP_ARTIFACT_HASHES.json')
    altered_new = [r['path'] for r in manifest['files'] if digest(Path(r['path'])) != r['sha256']]
    audit = load(OUT / 'COMPLETION_AUDIT.json')
    rows = load(OUT / 'PARENT_FOLLOWUP_50.json')
    page = (OUT / 'CP1_batch50_followup.html').read_text(encoding='utf-8')
    anchors = re.findall(r'<section id="(r[0-9]+)"', page)
    targets = re.findall(r'href="#(r[0-9]+)"', page)
    assert not changed and not altered_new
    assert len(rows) == len(anchors) == len(set(anchors)) == 50 and set(targets) == set(anchors)
    assert sum(r['component_count'] for r in rows) == 57
    assert audit['markdown_human_review_section_count'] == 59
    assert audit['new_human_records_created'] == audit['PASS_created'] == 0
    preflight = load(CHECK / 'ISOLATION_PREFLIGHT.json')
    assert preflight['passed'] and preflight['protocol_sha256'] == auth['protocol_sha256']
    assert preflight['T0_utc'] == auth['T0_utc'] and preflight['model_dispatch_count'] == 0
    assert not preflight['real_retrieval_performed']
    private = load(CHECK / 'PRIVATE_MATERIAL_PRESERVATION.json')
    assert private['unchanged']
    probed = {r['path'] for r in private['files']}
    protected_followup = [str(p.resolve()) for p in OUT.iterdir() if p.is_file()]
    assert set(protected_followup) <= probed
    for slot in preflight['slots']:
        evidence = load(Path(slot['evidence']))
        assert evidence['verification']['passed'] and slot['protected_file_read_denials'] == len(probed) + 4
    result = {'verified_utc': datetime.now(timezone.utc).isoformat(), 'passed': True,
              'scope': 'Current 50-parent assistant follow-up preservation, coverage and actual denied-read verification; human screening remains incomplete.',
              'parent_count': 50, 'component_count': 57, 'human_form_records': 59,
              'original_files_unchanged': len(auth['original_files']), 'new_artifact_hashes_valid': True,
              'all_current_followup_files_in_actual_denied_read_probes': len(protected_followup),
              'denied_read_count_per_slot': [s['protected_file_read_denials'] for s in preflight['slots']],
              'preflight_report': str((CHECK / 'ISOLATION_PREFLIGHT.json').resolve()),
              'human_signoffs_created': 0, 'PASS_created': 0, 'goal_complete': False,
              'remaining': 'Actual human direct examination, scope/family/benchmark decisions, source snapshots or limitations, identity and active minutes.'}
    with (CHECK / 'SOURCE_FOLLOWUP_FINAL_VERIFICATION.json').open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
