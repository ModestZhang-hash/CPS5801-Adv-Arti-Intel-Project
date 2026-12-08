"""Build or verify an explicitly inactive, hash-bound run-manifest draft."""
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'r001'))
from gate import file_hash, load_json, screening_gate, validate_baseline
from payloads import BoundaryError, canonical
from broker import inventory, save

OUT = ROOT / 'outputs/cp1_preparation/20261102_r001'
OLD_DRAFT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/execution_gate_20261031_r001/RUN_MANIFEST_DRAFT.json'


def verify_release(seal_path):
    seal = load_json(seal_path)
    validate_baseline(seal)
    binding = load_json(seal['runtime_binding'])
    validate_baseline(binding)
    report = load_json(seal_path.parent / 'TRANSPORT_PREPARATION_REPORT.json')
    if report['passed'] is not True or report['real_dispatch_enabled'] is not False:
        raise BoundaryError('preparation report failed or was promoted to activation')
    return report


def inherited_bindings():
    if file_hash(OLD_DRAFT) != 'f81bd2a9cf57531fd02d5a6e3a6ccd6b5b52aae534b195d2e545b6c48fffc11d':
        raise BoundaryError('original draft identity differs from reviewed bytes')
    old = load_json(OLD_DRAFT)
    frame = old['question_frame']
    batch = OLD_DRAFT.parents[1]
    paths = {
        ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md': old['protocol']['v25_sha256'],
        ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.6_amendment_2026-10-26.md': old['protocol']['approved_v26_sha256'],
        ROOT / 'email/reply_to_Joe_update8.md': '59bda6429fca41ab3aee9f3658b637e87ef543610467c4233dece6d3725178f9',
        batch / 'family_ranking_20261031_r001/INPUT_FREEZE.json': frame['input_freeze_sha256'],
        batch / 'family_ranking_20261031_r001/FAMILY_RANKING.json': frame['family_ranking_sha256'],
        batch / 'selection_20261031_r001/SELECTION_MANIFEST_PROVISIONAL.json': frame['provisional_selection_manifest_sha256'],
        batch / 'reference_preparation_20261031_r001/INITIAL_REFERENCE_BASELINE_SEAL.json': frame['initial_reference_baseline_seal_sha256']}
    for path, expected in paths.items():
        if file_hash(path) != expected: raise BoundaryError('inherited protocol/frame identity changed: ' + str(path))
    return inventory(list(paths))


def assert_inactive(draft):
    expected = {
        'transport_preparation': {'actual_appcontainer_loopback_integration_validated': True,
            'external_provider_connection_validated': False, 'provider_model_version_identity_validated': False,
            'live_entry_activation_validated': False},
        'model_and_transport_identity': {'isolated_real_transport_integration_validated': False},
        'question_frame': {'planned_total': 41, 'planned_U': 21, 'planned_H': 20,
            'final_selection_manifest_sha256': None, 'final_reference_manifest_sha256': None,
            'pre_run_24_hour_truth_recheck_complete': False},
        'execution_gate': {'fresh_real_transport_recheck_passed': False, 'run_authorization_id': None,
            'real_dispatch_enabled': False, 'model_dispatch_count': 0, 'batch_start_utc': None, 'later_actions_authorized': False},
        'sealing_sequence': {'owner_review_status': 'PENDING', 'new_instructor_confirmation_obtained': False}}
    if draft.get('status') != 'PREPARATION_VERIFIED_AWAITING_OWNER_REVIEW_NOT_ACTIVATED':
        raise BoundaryError('draft status was promoted')
    for section, fields in expected.items():
        for key, value in fields.items():
            actual = draft.get(section, {}).get(key, 'MISSING')
            if type(actual) is not type(value) or actual != value:
                raise BoundaryError('draft improperly promotes/changes status: ' + section + '.' + key)


def build(seal_path):
    screening_gate()
    report = verify_release(seal_path)
    draft = copy.deepcopy(load_json(OLD_DRAFT))
    draft.update(version='cp1-v26-run-manifest-draft-r002', record_date_Asia_Shanghai='2026-11-02',
                 status='PREPARATION_VERIFIED_AWAITING_OWNER_REVIEW_NOT_ACTIVATED',
                 scope='Actions 1–3 only; actual AppContainer and synthetic loopback preparation evidence; no production activation')
    draft['prior_draft'] = {'path': str(OLD_DRAFT), 'sha256': file_hash(OLD_DRAFT)}
    draft['inherited_source_bindings'] = inherited_bindings()
    draft['sealing_sequence'] = {'record_path': str(ROOT / 'docs/CP1_sealing_sequence_reconciliation_2026-11-02.md'),
        'owner_review_status': 'PENDING', 'new_instructor_confirmation_obtained': False,
        'operational_interpretation': 'initial baseline -> within-24h truth recheck and permitted replacements -> final selection/reference seal -> final run gate and separate authorization'}
    draft['sealing_sequence']['record_sha256'] = file_hash(Path(draft['sealing_sequence']['record_path']))
    draft['transport_preparation'] = {'release_seal_path': str(seal_path), 'release_seal_sha256': file_hash(seal_path),
        'report_path': str(seal_path.parent / 'TRANSPORT_PREPARATION_REPORT.json'),
        'report_sha256': file_hash(seal_path.parent / 'TRANSPORT_PREPARATION_REPORT.json'),
        'runtime_path': report['runtime'], 'source_files': inventory(list(HERE.glob('*.py'))),
        'actual_appcontainer_loopback_integration_validated': True, 'external_provider_connection_validated': False,
        'provider_model_version_identity_validated': False, 'live_entry_activation_validated': False,
        'production_endpoint': 'https://openrouter.ai/api/v1/chat/completions',
        'request_serialization': 'accepted Engine wire; canonical UTF-8 JSON; shared HTTP POST implementation; no redirects/proxies/implicit retries',
        'normalization_source': {'path': str(ROOT / 'implementation/natural_rgb_first_formal_cluster/r001/cluster_core.py'),
                                 'sha256': file_hash(ROOT / 'implementation/natural_rgb_first_formal_cluster/r001/cluster_core.py')}}
    draft['model_and_transport_identity']['isolated_real_transport_integration_validated'] = False
    draft['model_and_transport_identity']['synthetic_isolated_transport_path_validated'] = True
    draft['execution_gate'].update(offline_preflight_report_sha256=report['prior_preflight_sha256'],
         offline_preflight_report_path=report['prior_preflight_path'], fresh_real_transport_recheck_passed=False,
         run_authorization_id=None, real_dispatch_enabled=False, model_dispatch_count=0,
         batch_start_utc=None, later_actions_authorized=False)
    draft['blocking_requirements'] = ['Owner review of actions 1–3 and sealing sequence',
       'Resolve instructor wording if owner requires external confirmation', 'Schedule batch only with later authority',
       'Actual 41-question truth recheck within 24 hours before start and permitted replacements',
       'Final selection/reference manifests and hashes', 'Bind final hashes in production run manifest',
       'Fresh audit of actual activated path and separate run authorization',
       'Validate live provider/model identity under later authority; loopback is not provider evidence']
    save(OUT / 'RUN_MANIFEST_DRAFT_r002.json', draft)
    return verify()


def verify():
    draft = load_json(OUT / 'RUN_MANIFEST_DRAFT_r002.json')
    prep = draft['transport_preparation']
    assert_inactive(draft)
    seal_path = Path(prep['release_seal_path'])
    if file_hash(seal_path) != prep['release_seal_sha256']: raise BoundaryError('preparation seal changed')
    verify_release(seal_path)
    validate_baseline({'files': prep['source_files']})
    if file_hash(Path(draft['sealing_sequence']['record_path'])) != draft['sealing_sequence']['record_sha256']:
        raise BoundaryError('sequence record changed')
    if file_hash(OLD_DRAFT) != draft['prior_draft']['sha256']: raise BoundaryError('prior draft changed')
    if canonical(inherited_bindings()) != canonical(draft['inherited_source_bindings']):
        raise BoundaryError('inherited bindings differ')
    q, gate = draft['question_frame'], draft['execution_gate']
    if (q['final_selection_manifest_sha256'] is not None or q['final_reference_manifest_sha256'] is not None or
        q['pre_run_24_hour_truth_recheck_complete'] is not False or gate['run_authorization_id'] is not None or
        gate['real_dispatch_enabled'] is not False or gate['batch_start_utc'] is not None or gate['later_actions_authorized'] is not False):
        raise BoundaryError('draft improperly claims a later gate')
    screening_gate()
    return {'passed': True, 'draft_sha256': file_hash(OUT / 'RUN_MANIFEST_DRAFT_r002.json'), 'real_dispatch_enabled': False,
            'final_selection_reference_seal_complete': False, 'owner_review_pending': True}


if __name__ == '__main__':
    try:
        result = verify() if sys.argv[1] == 'verify' else build(Path(sys.argv[2]).resolve())
        print(json.dumps(result))
    except Exception as exc:
        print(json.dumps({'passed': False, 'error': type(exc).__name__, 'reason': str(exc)})); sys.exit(2)
