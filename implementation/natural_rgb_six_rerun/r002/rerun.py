"""Frozen input and authority bindings for Q7 recovery."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
EXEC_ROOT = PROJECT / 'execution/natural_rgb_six_rerun/r002'
OUT = PROJECT / 'output/natural_rgb_six_rerun/r002'
LEDGER = PROJECT / 'execution/natural_rgb_first_formal_cluster/r001/budget_events.jsonl'
ORDINALS = (7,)
REVISION = 'six_r002'
sys.path.insert(0, str(PROJECT / 'implementation/natural_rgb_first_formal_cluster/r001'))
import cluster_core as core
from records import AppendOnlyStore


def checked_ordinal(value: int) -> int:
    if type(value) is not int or value not in ORDINALS:
        raise ValueError('outside approved Q7 recovery scope')
    return value


def root(ordinal: int) -> Path:
    return EXEC_ROOT / 'clusters' / f'q{checked_ordinal(ordinal):03d}'


def original_root(ordinal: int) -> Path:
    batch = 'natural_rgb_batch_03_20' if checked_ordinal(ordinal) <= 20 else 'natural_rgb_batch_21_30'
    return PROJECT / 'execution' / batch / 'r001' / 'clusters' / f'q{ordinal:03d}'


def read(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def original_files(ordinal: int) -> list[Path]:
    source = original_root(ordinal)
    return [source/'QUESTION_RECORD_PUBLIC.json', source/'restricted/REFERENCE_RECORD.json',
            source/'SELECTION_MANIFEST.json', source/'EXECUTION_STATUS.json',
            *(source/'evidence_packages'/f'run_{i}.json' for i in range(1, 4))]


def validate_original(ordinal: int):
    source = original_root(ordinal)
    if not all(path.is_file() for path in original_files(ordinal)):
        raise ValueError(f'q{ordinal:03d} predecessor input missing')
    status = read(source/'EXECUTION_STATUS.json')
    question = read(source/'QUESTION_RECORD_PUBLIC.json')
    selection = read(source/'SELECTION_MANIFEST.json')
    if (status.get('terminal_status') != 'INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE'
        or status.get('formal_cluster_execution_complete') is not False
        or status.get('cost_settlement_complete') is not True):
        raise ValueError(f'q{ordinal:03d} predecessor not a settled terminal failure')
    if (question.get('cluster_ordinal') != ordinal or status.get('question_id') != question.get('question_id')
        or selection.get('selected_question_id') != question.get('question_id')
        or selection.get('selection_locked') is not True):
        raise ValueError(f'q{ordinal:03d} predecessor lock mismatch')
    previous = PROJECT/'execution/natural_rgb_six_rerun/r001/clusters/q007'
    prior_status = read(previous/'EXECUTION_STATUS.json')
    if (prior_status.get('terminal_status') != 'INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE'
        or prior_status.get('cost_settlement_complete') is not True
        or prior_status.get('question_id') != question['question_id']):
        raise ValueError('Q7 first rerun is not a settled incomplete predecessor')
    return question


def validate_execution_binding(ordinal: int):
    original = validate_original(ordinal)
    source, target = original_root(ordinal), root(ordinal)
    q, manifest, ref = (read(target/name) for name in
        ('QUESTION_RECORD_PUBLIC.json', 'SELECTION_MANIFEST.json', 'restricted/REFERENCE_RECORD.json'))
    auth, rerun_manifest = (read(target/name) for name in ('AUTHORIZATION_RECEIPT.json', 'RERUN_MANIFEST.json'))
    if (q.get('question_id') != original.get('question_id') or q.get('question_text') != original.get('question_text')
        or q.get('rerun_of_cluster_id') != original.get('question_cluster_id')
        or q.get('cluster_ordinal') != ordinal or q.get('rerun_revision') != REVISION):
        raise ValueError('rerun question drift')
    if (manifest.get('selected_question_id') != q['question_id'] or
        manifest.get('question_record_hash') != core.canonical_sha256(q) or
        manifest.get('separate_gold_reference_hash') != core.canonical_sha256(ref) or
        ref.get('question_cluster_id') != q['question_cluster_id']):
        raise ValueError('rerun manifest or reference drift')
    if (auth.get('cluster_ordinal') != ordinal or auth.get('question_limit') != 1 or
        auth.get('batch_authorization_id') != read(EXEC_ROOT/'RECOVERY_AUTHORIZATION.json')['authorization_id'] or
        rerun_manifest.get('rerun_cluster_id') != q['question_cluster_id'] or
        rerun_manifest.get('original_cluster_id') != original['question_cluster_id']):
        raise ValueError('rerun authority or lineage drift')
    packages = []
    for i in range(1, 4):
        src, dst = source/'evidence_packages'/f'run_{i}.json', target/'evidence_packages'/f'run_{i}.json'
        if dst.read_bytes() != src.read_bytes():
            raise ValueError('frozen evidence changed')
        package = read(dst)
        if package.get('question_id') != q['question_id'] or package.get('run_id') != f'run_{i}' or package.get('retrieval_seed') != (101,202,303)[i-1]:
            raise ValueError('evidence binding mismatch')
        core.validate_evidence_package(package)
        packages.append(package)
    return q, packages
