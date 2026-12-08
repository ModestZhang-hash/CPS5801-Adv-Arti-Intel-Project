"""Versioned final references/selection from individually examined primary records.

The assessment PSV contains controller judgments entered after source examination;
this program checks identities, time, quotas and bytes, not scientific truth by
string matching. Earlier human screening is retained with its original attribution.
"""
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'implementation/cp1_isolation/r001'))
from gate import load_json, file_hash, screening_gate
from payloads import canonical, digest

BATCH = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT = ROOT / 'outputs/cp1_run_activation/20261102_r001'
SELECTION = BATCH / 'selection_20261031_r001/SELECTION_MANIFEST_PROVISIONAL.json'
BINDINGS = BATCH / 'reference_preparation_20261031_r001/REFERENCE_SOURCE_BINDINGS_PRE_RECHECK.json'
REVIEWER = 'Codex trusted unblinded research controller'
T0 = '2026-10-03T07:18:08.027012Z'


def save(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False); stream.write('\n')


def require(condition, reason):
    if not condition: raise ValueError(reason)


def validate_rechecks(rows, start):
    require(len(rows) == 41 and len({r['question_cluster_id'] for r in rows}) == 41, 'incomplete or duplicate cohort')
    require(sum(r['stratum'] == 'U' for r in rows) == 21 and sum(r['stratum'] == 'H' for r in rows) == 20, 'quota mismatch')
    for row in rows:
        if row['stratum'] == 'U' and row['decision'] != 'VERIFIED': raise ValueError('U invalid/unresolved: stop batch; no U reserve')
        require(row['decision'] == 'VERIFIED', 'reference not verified; same-stratum replacement/recheck required')
        require(row['source_examined'] is True and bool(row['reviewer']) and bool(row['source_bindings']), 'missing actual source review')
        when = datetime.fromisoformat(row['review_completed_utc'])
        require(when.tzinfo is not None and timedelta(0) <= start - when <= timedelta(hours=24), 'truth review outside pre-run 24-hour window')


def source_records():
    require(file_hash(SELECTION) == '87a07b8cb5b59a2b49e8a852888d63db5171cad618533dcdc409c490c916fdf4', 'selection drift')
    require(file_hash(BINDINGS) == '8c85455f56222df251f8327cdaf7b131b0832b864b4714b6beeaff746ade3d01', 'source bindings drift')
    freeze = load_json(BATCH / 'family_ranking_20261031_r001/INPUT_FREEZE.json')
    for relative, expected in freeze['source_sha256'].items(): require(file_hash(ROOT / relative) == expected, 'frozen input drift: ' + relative)
    result = []
    for index, binding in enumerate(load_json(BINDINGS)['bindings'], 1):
        path = ROOT / binding['restricted_truth_source_file']
        require(file_hash(path) == binding['restricted_truth_source_file_sha256'], 'truth source bytes changed')
        row = load_json(path)
        for part in binding['restricted_truth_json_pointer'].strip('/').split('/'):
            row = row[int(part)] if isinstance(row, list) else row[part]
        require(digest(row) == binding['restricted_truth_source_record_sha256'], 'truth record changed')
        wording = row.get('question_wording') or row.get('confirmed_wording') or row.get('frozen_wording_for_this_screened_component')
        require(hashlib.sha256(wording.encode('utf-8')).hexdigest() == binding['frozen_question_wording_sha256'], 'question wording changed')
        result.append((index, binding, row, wording))
    return result


def build():
    screening_gate()
    require(not (OUT / 'FINAL_SELECTION_REFERENCE_SEAL.json').exists(), 'final seal exists; do not overwrite')
    authority = load_json(OUT / 'AUTHORITY_AND_SCHEDULE.json')
    require(authority['authorized_actions'] == [4, 5, 6, 7] and authority['later_stage_authorized'] is False, 'authority scope mismatch')
    records = source_records()
    # Re-examine the exact retained original event body; the online archive access
    # failure remains separately recorded. Do not rebrand this as live HTML.
    archive = BATCH / 'next250_20261018_r001/review_followups/pending13_20261022_r001/source_rechecks/record305_20261023_r001/ticketing/313_archive_20220925075434.extracted.txt'
    data = archive.read_bytes()
    require(hashlib.sha256(data).hexdigest() == 'a6635cac1a68aa3c67835ef3344ac9aac9b2826803eeca54c1ceedf7f0596916', 'original event archive changed')
    archive_lines = data.decode('utf-8').splitlines()
    require('Friday, November 18, 2022' in archive_lines[149] and 'MotorCity Cage Night XII' in archive_lines[149], 'event locator differs')
    local_note = {'source_path': str(archive), 'source_sha256': file_hash(archive), 'original_source_url': 'https://www.313presents.com/events/detail/motorcity-cage-night-xii',
        'archive_capture_utc': '2022-09-25T07:54:34Z', 'locator': 'retained original event text line150',
        'reexamined_utc': datetime.now(timezone.utc).isoformat(), 'reviewer': REVIEWER,
        'route': 'direct examination of retained primary archive; current online Wayback fetch failed', 'new_human_review_claimed': False}
    save(OUT / 'source_access/LOCAL_PRIMARY_ARCHIVE_RECHECK.json', local_note)
    notes = {}
    for line in (OUT / 'RECHECK_ASSESSMENTS.psv').read_text(encoding='utf-8').splitlines()[1:]:
        if not line.strip(): continue
        n, artifacts, locator, assessment, decision = line.split('|')
        require(int(n) not in notes, 'duplicate manual assessment ordinal')
        notes[int(n)] = (artifacts.split(';'), locator, assessment, decision)
    require(set(notes) == set(range(1, 42)), 'manual assessments incomplete')
    rows, truth = [], []
    now = datetime.now(timezone.utc).isoformat()
    for ordinal, binding, original, wording in records:
        names, locator, assessment, decision = notes[ordinal]
        sources = []
        for name in names:
            path = OUT / 'source_access' / name
            require(path.is_file(), 'missing examined source evidence: ' + name)
            sources.append({'path': str(path), 'sha256': file_hash(path),
                            'artifact_kind': 'access record, permitted source body, retained tool representation or locator; see artifact for limitations'})
        row = {'ordinal': ordinal, 'question_cluster_id': binding['question_cluster_id'], 'unit_id': binding['representative_component_id'],
               'stratum': binding['stratum'], 'question_wording_sha256': binding['frozen_question_wording_sha256'],
               'original_truth_record_sha256': binding['restricted_truth_source_record_sha256'], 'decision': decision,
               'source_examined': True, 'reviewer': REVIEWER, 'review_completed_utc': now,
               'review_time_precision': 'assessment record creation UTC; source access times are recorded in the individual access artifacts; no per-item duration inferred',
               'primary_locator': locator, 'assessment': assessment, 'source_bindings': sources,
               'new_human_examination_claimed': False, 'original_human_screening_retained': True}
        rows.append(row)
        truth.append({'question_cluster_id': binding['question_cluster_id'], 'unit_id': binding['representative_component_id'],
                      'family_id': binding['family_id'], 'stratum': binding['stratum'], 'question_text': wording,
                      'question_text_sha256': binding['frozen_question_wording_sha256'], 'T0_utc': T0,
                      'canonical_answer': original.get('canonical_answer') or original.get('independent_answer'),
                      'aliases_and_precision': original.get('aliases_and_precision'), 'required_proposition': original.get('required_proposition'),
                      'scope': original.get('scope'), 'original_truth_binding': binding, 'original_truth_record': original,
                      'pre_run_recheck': row, 'pre_run_recheck_record_sha256': digest(row)})
    start = datetime.fromisoformat(authority['tentative_batch_start_utc'].replace('Z', '+00:00'))
    validate_rechecks(rows, start)
    save(OUT / 'PRE_RUN_TRUTH_RECHECK.json', {'version': 'cp1-41-pre-run-truth-recheck-v1', 'T0_utc': T0,
        'assessment_recorded_utc': now, 'reviewer': REVIEWER, 'human_screening_is_inherited_not_repeated_or_fabricated': True,
        'provisional_selection_sha256': file_hash(SELECTION), 'records': rows, 'all_41_verified': True,
        'within_24h_of_tentative_start': True, 'actual_start_time_gate_must_recheck_interval': True,
        'replacement_required': False, 'model_calls_or_natural_retrieval_performed': False})
    save(OUT / 'REFERENCE_MANIFEST_FINAL.json', {'version': 'cp1-v26-final-reference-manifest-v1', 'sealed_utc': now, 'T0_utc': T0,
        'authority_sha256': file_hash(OUT / 'AUTHORITY_AND_SCHEDULE.json'), 'recheck_file_sha256': file_hash(OUT / 'PRE_RUN_TRUTH_RECHECK.json'),
        'records': truth, 'selected_total': 41, 'restricted_controller_only': True})
    selection = copy.deepcopy(load_json(SELECTION))
    selection.update(version='cp1-v26-final-selection-manifest-v1', status='FINAL_SELECTION_REFERENCE_SEALED_PENDING_ACTUAL_ENTRY_GATE',
        provisional_selection_sha256=file_hash(SELECTION), created_utc=now, selection_finalized=True,
        truth_recheck_status='ALL_41_VERIFIED_BY_TRUSTED_CONTROLLER_WITH_RETAINED_HUMAN_SCREENING',
        reference_manifest_sha256=file_hash(OUT / 'REFERENCE_MANIFEST_FINAL.json'), final_selection_reference_seal_utc=now,
        authority_sha256=file_hash(OUT / 'AUTHORITY_AND_SCHEDULE.json'))
    selection['selected'] = selection.pop('provisionally_selected')
    for stratum in ('U', 'H'):
        for item in selection['selected'][stratum]: item['status'] = 'SELECTED_FINAL'
    ordered = sorted(selection['selected']['U'] + selection['selected']['H'], key=lambda x:(x['order_key'], x['family_id'].encode('utf-8')))
    order = [item['question_cluster_id'] for item in ordered]
    require(order == selection.pop('provisional_execution_order_cluster_ids'), 'deterministic final order drift')
    selection['execution_order_cluster_ids'] = order
    require(len(selection['same_stratum_reserve_queues']['U']) == 0 and len(selection['same_stratum_reserve_queues']['H']) == 167, 'reserve identity changed')
    save(OUT / 'SELECTION_MANIFEST_FINAL.json', selection)
    save(OUT / 'FINAL_SELECTION_REFERENCE_SEAL.json', {'version': 'cp1-v26-final-selection-reference-seal-v1', 'sealed_utc': now,
        'T0_utc': T0, 'final_selection_manifest_sha256': file_hash(OUT / 'SELECTION_MANIFEST_FINAL.json'),
        'final_reference_manifest_sha256': file_hash(OUT / 'REFERENCE_MANIFEST_FINAL.json'),
        'truth_recheck_sha256': file_hash(OUT / 'PRE_RUN_TRUTH_RECHECK.json'), 'assessment_file_sha256': file_hash(OUT / 'RECHECK_ASSESSMENTS.psv'),
        'authority_sha256': file_hash(OUT / 'AUTHORITY_AND_SCHEDULE.json'), 'planned_total': 41, 'planned_U': 21, 'planned_H': 20,
        'replacement_count': 0, 'U_reserve_count': 0, 'H_reserve_count': 167, 'real_dispatch_enabled': False,
        'remaining_gate': 'actual-entry integrity, production run configuration, provider identity and budget activation'})
    return verify()


def verify():
    seal = load_json(OUT / 'FINAL_SELECTION_REFERENCE_SEAL.json')
    for name, key in [('SELECTION_MANIFEST_FINAL.json', 'final_selection_manifest_sha256'),
                      ('REFERENCE_MANIFEST_FINAL.json', 'final_reference_manifest_sha256'), ('PRE_RUN_TRUTH_RECHECK.json', 'truth_recheck_sha256'),
                      ('RECHECK_ASSESSMENTS.psv', 'assessment_file_sha256'), ('AUTHORITY_AND_SCHEDULE.json', 'authority_sha256')]:
        require(file_hash(OUT / name) == seal[key], 'final artifact drift: ' + name)
    source_records()
    rows = load_json(OUT / 'PRE_RUN_TRUTH_RECHECK.json')['records']
    for row in rows:
        for binding in row['source_bindings']: require(file_hash(Path(binding['path'])) == binding['sha256'], 'review evidence drift')
    authority = load_json(OUT / 'AUTHORITY_AND_SCHEDULE.json')
    validate_rechecks(rows, datetime.fromisoformat(authority['tentative_batch_start_utc'].replace('Z', '+00:00')))
    screening_gate()
    return {'passed': True, 'selected': 41, 'U': 21, 'H': 20, 'reference_rechecks': len(rows),
            'final_selection_reference_sealed': True, 'real_dispatch_enabled': False}


if __name__ == '__main__':
    try: print(json.dumps(build() if sys.argv[1] == 'build' else verify()))
    except Exception as exc:
        print(json.dumps({'passed': False, 'error': type(exc).__name__, 'reason': str(exc)})); sys.exit(2)
