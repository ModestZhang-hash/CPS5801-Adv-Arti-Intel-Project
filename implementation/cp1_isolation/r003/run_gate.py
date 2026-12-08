"""Current authority, final reference, code, timing and phase checks."""
from datetime import datetime, timezone
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'implementation/cp1_reference/r002'))
sys.path.insert(0, str(HERE.parent / 'r002'))
sys.path.insert(0, str(HERE.parent / 'r001'))
import finalize
from gate import load_json, file_hash, validate_baseline, screening_gate
from payloads import canonical

OUT = ROOT / 'outputs/cp1_run_activation/20261102_r001'


def prerequisites():
    finalize.verify()
    authority = load_json(OUT / 'AUTHORITY_AND_SCHEDULE.json')
    if authority['authorized_actions'] != [4, 5, 6, 7] or authority['later_stage_authorized'] is not False:
        raise ValueError('owner authority mismatch')
    rows = load_json(OUT / 'PRE_RUN_TRUTH_RECHECK.json')['records']
    # Actual current time is independently checked, not merely the tentative start.
    finalize.validate_rechecks(rows, datetime.now(timezone.utc))
    screening_gate()
    return authority


def validate_phase(policy, required):
    if required not in ('PROVIDER_PROBE_ONLY', 'REAL_CP1_BATCH') or policy.get('phase') != required:
        raise ValueError('invalid activated phase')
    prerequisites()
    for name, field in [('AUTHORITY_AND_SCHEDULE.json', 'authority_sha256'),
                        ('FINAL_SELECTION_REFERENCE_SEAL.json', 'final_reference_selection_seal_sha256')]:
        if file_hash(OUT / name) != policy[field]: raise ValueError('phase authority/final seal changed')
    validate_baseline({'files': policy['code_bindings']})
    if required == 'REAL_CP1_BATCH':
        manifest_path, report_path = Path(policy['run_manifest_path']), Path(policy['actual_gate_report_path'])
        if file_hash(manifest_path) != policy['run_manifest_sha256'] or file_hash(report_path) != policy['actual_gate_report_sha256']:
            raise ValueError('activated manifest/gate drift')
        report = load_json(report_path)
        if report.get('passed') is not True or report.get('external_provider_identity_validated') is not True:
            raise ValueError('actual entry gate incomplete')
        if report.get('run_manifest_sha256') != policy['run_manifest_sha256']:
            raise ValueError('gate belongs to another run configuration')
    return True
