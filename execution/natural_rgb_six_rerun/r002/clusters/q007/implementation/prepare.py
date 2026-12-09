"""Run offline gates and prepare six immutable rerun inputs; no provider calls."""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

sys.dont_write_bytecode = True
import rerun as b
import runner as r


def test_gate():
    suites = [
        b.PROJECT/'implementation/natural_rgb_batch_03_20/r001/test_batch.py',
        b.PROJECT/'implementation/natural_rgb_batch_03_20/r001/test_abstention_amendment.py',
        b.HERE/'test_rerun.py',
    ]
    results = []
    for suite in suites:
        env = dict(os.environ)
        env.pop('OPENROUTER_API_KEY', None)
        result = subprocess.run([sys.executable, '-B', str(suite)], cwd=b.PROJECT,
                                env=env, capture_output=True, text=True, timeout=120)
        output = result.stdout + result.stderr
        count = re.search(r'Ran (\d+) tests?', output)
        if result.returncode or not count or 'OK' not in output:
            raise ValueError(f'offline test gate failed: {suite.name}: {output[-3000:]}')
        results.append({'suite':str(suite),'sha256':b.digest(suite),'tests':int(count.group(1)),'passed':True})
    return results


def frozen_inputs(ordinal):
    original = b.validate_original(ordinal)
    source = b.original_root(ordinal)
    reference = b.read(source/'restricted/REFERENCE_RECORD.json')
    selection = b.read(source/'SELECTION_MANIFEST.json')
    packages = [b.read(source/'evidence_packages'/f'run_{i}.json') for i in range(1,4)]
    for i, package in enumerate(packages,1):
        if package.get('question_id') != original['question_id'] or package.get('run_id') != f'run_{i}':
            raise ValueError('original evidence does not bind the locked question')
        b.core.validate_evidence_package(package)
    wires = [r.map_body(r.adapters.build_generator_body(p['run_id'],p['retrieval_seed'],
             original['question_text'],b.core.validate_evidence_package(p)['visible_evidence'])) for p in packages]
    supports = [r.evaluator_wire('evidence_support',question=original['question_text'],answer='',
                evidence=b.core.validate_evidence_package(p)['visible_evidence']) for p in packages]
    equivalents = [r.evaluator_wire('answer_equivalence',answer_a_raw='',answer_b_raw='',
                   answer_a_normalized='',answer_b_normalized='') for _ in range(3)]
    plan = r.budget_plan(wires,supports,equivalents)
    plan['reservation_id'] = f"res-six-rerun-q{ordinal:03d}-"+b.core.canonical_sha256({'plan':plan,'question':original['question_id']})[:24]
    if plan['attempt_limit'] != 18 or any(c['attempt_limit'] != 2 for c in plan['calls']):
        raise ValueError('attempt envelope drift')
    return original,reference,selection,wires,plan


def prepare_all():
    tests = test_gate()
    r.adapters.validate_contract_binding(r.adapters.contract_binding())
    dry_report = b.PROJECT/'execution/cascade_isolation_task3/r001/TASK3_FORMAL_FAULT_INJECTION_RESULT.md'
    if 'PASS — both isolated dry runs audited' not in dry_report.read_text(encoding='utf-8'):
        raise ValueError('formal fault-injection result gate failed')
    if any(b.root(n).exists() for n in b.ORDINALS) or (b.EXEC_ROOT/'RECOVERY_AUTHORIZATION.json').exists():
        raise ValueError('rerun namespace already exists; no overwrite or blind retry')
    frozen = {n:frozen_inputs(n) for n in b.ORDINALS}
    reservations = [Decimal(frozen[n][4]['reservation_usd']) for n in b.ORDINALS]
    with r.accepted_run.locked_ledger(b.LEDGER) as handle:
        prefix,opening,outstanding = r.ledger_snapshot(handle)
    for value in reservations:
        b.core.whole_cluster_admission(opening,outstanding,value)
    if opening + outstanding + sum(reservations) > Decimal('20.00'):
        raise ValueError('Q7 recovery budget ceiling exceeded')
    implementation = sorted(b.HERE.glob('*.py'))
    implementation_hashes = {p.name:b.digest(p) for p in implementation}
    authority = {
        'authorization_id':b.core.canonical_sha256({'authority_sha256':b.digest(b.HERE/'AUTHORIZATION.md'),
                         'ordinals':b.ORDINALS,'revision':b.REVISION}),
        'authority_sha256':b.digest(b.HERE/'AUTHORIZATION.md'),
        'scope_ordinals':list(b.ORDINALS),'revision':b.REVISION,
        'contract_version':r.adapters.CONTRACT_VERSION,
        'dry_run_report_sha256':b.digest(dry_report),
        'per_cluster_attempt_limit':18,'per_logical_call_attempt_limit':2,
        'provider_route':r.accepted.ROUTING,
        'total_reservation_usd':r.money(sum(reservations)),
        'opening_cumulative_usd':r.money(opening),
        'outstanding_reserved_usd':r.money(outstanding),
        'hard_ceiling_usd':'20.00',
    }
    store = b.AppendOnlyStore(b.EXEC_ROOT)
    store.write_json('RECOVERY_AUTHORIZATION.json',authority)
    store.write_json('PRE_DISPATCH_GATE.json',{'passed':True,'tests':tests,
        'test_count':sum(item['tests'] for item in tests),'provider_calls':0,
        'dry_run_report_sha256':b.digest(dry_report),
        'aggregate_budget_exposure_usd':r.money(opening+outstanding+sum(reservations)),
        'implementation_sha256':implementation_hashes})
    for n in b.ORDINALS:
        original,reference,selection,wires,plan = frozen[n]
        ex,source = b.root(n),b.original_root(n)
        target = b.AppendOnlyStore(ex)
        identity = b.core.canonical_sha256({'original_cluster_id':original['question_cluster_id'],
                   'question_id':original['question_id'],'revision':b.REVISION})
        q = {**original,'question_cluster_id':'nrgc-six-rerun-'+identity[:20],
             'rerun_of_cluster_id':original['question_cluster_id'],'rerun_revision':b.REVISION,
             'selection_reused':True,'retrieval_reused':True}
        ref = {**reference,'question_cluster_id':q['question_cluster_id'],
               'rerun_of_cluster_id':original['question_cluster_id'],'rerun_revision':b.REVISION}
        manifest = {**selection,'question_record_hash':b.core.canonical_sha256(q),
                    'separate_gold_reference_hash':b.core.canonical_sha256(ref),
                    'selection_reused':True,'retrieval_reused':True,'rerun_revision':b.REVISION}
        child_auth = {'authorization_id':b.core.canonical_sha256({'parent':authority['authorization_id'],'ordinal':n}),
            'batch_authorization_id':authority['authorization_id'],'cluster_ordinal':n,'question_limit':1,
            'rerun_revision':b.REVISION,'selection_reused':True,'retrieval_reused':True}
        target.write_json('QUESTION_RECORD_PUBLIC.json',q)
        target.write_json('restricted/REFERENCE_RECORD.json',ref)
        target.write_json('SELECTION_MANIFEST.json',manifest)
        target.write_json('AUTHORIZATION_RECEIPT.json',child_auth)
        target.write_json('RERUN_MANIFEST.json',{'rerun_revision':b.REVISION,'ordinal':n,
            'question_id':q['question_id'],'original_cluster_id':original['question_cluster_id'],
            'rerun_cluster_id':q['question_cluster_id'],'selection_reused':True,'retrieval_reused':True,
            'rerun_scope':'Q7_RECOVERY_ONLY'})
        for i in range(1,4):
            path = ex/'evidence_packages'/f'run_{i}.json'
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as output:
                output.write((source/'evidence_packages'/f'run_{i}.json').read_bytes())
        target.write_json('ABSTENTION_CONTRACT_BINDING.json',r.adapters.contract_binding())
        target.write_json('CALL_PLAN.json',plan)
        target.write_json('PREPARED_GENERATOR_WIRES.json',wires)
        target.write_json('USE_FILE_TRANSPORT.json',{'enabled':True,'protocol':'saved immutable request and atomic worker result',
                          'question_limit':1,'attempt_limit':18})
        target.write_json('TEST_RESULTS.json',{'passed':True,'test_count':sum(item['tests'] for item in tests),
                          'suites':tests,'implementation_sha256':implementation_hashes})
        b.validate_execution_binding(n)
        protected = b.original_files(n) + implementation + [b.HERE/'AUTHORIZATION.md',dry_report,
            *sorted((b.PROJECT/'implementation/natural_rgb_batch_03_20/r001/protocol').glob('*v2*')),
            b.EXEC_ROOT/'RECOVERY_AUTHORIZATION.json',b.EXEC_ROOT/'PRE_DISPATCH_GATE.json',
            *(ex/name for name in ('QUESTION_RECORD_PUBLIC.json','restricted/REFERENCE_RECORD.json',
               'SELECTION_MANIFEST.json','AUTHORIZATION_RECEIPT.json','RERUN_MANIFEST.json',
               'ABSTENTION_CONTRACT_BINDING.json','CALL_PLAN.json','PREPARED_GENERATOR_WIRES.json',
               'USE_FILE_TRANSPORT.json','TEST_RESULTS.json')),
            *(ex/'evidence_packages'/f'run_{i}.json' for i in range(1,4))]
        if n == 7:
            prior=b.PROJECT/'execution/natural_rgb_six_rerun/r001/clusters/q007'
            protected.extend([prior/'EXECUTION_STATUS.json',prior/'COST_RECONCILIATION.json',
                              prior/'RERUN_MANIFEST.json'])
        target.write_json('SOURCE_BINDING.json',{'files':[{'path':str(p),'sha256':b.digest(p),'bytes':p.stat().st_size} for p in protected]})
    print({'prepared':list(b.ORDINALS),'tests':sum(item['tests'] for item in tests),
           'opening_usd':r.money(opening),'aggregate_reservation_usd':r.money(sum(reservations)),
           'provider_calls':0},flush=True)


if __name__ == '__main__':
    prepare_all()
