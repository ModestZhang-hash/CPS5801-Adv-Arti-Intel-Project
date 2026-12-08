"""Fresh AppContainer -> accepted broker -> actual provider, synthetic inputs only."""
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import shutil
import sys
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'r002'))
sys.path.insert(0, str(HERE.parent / 'r001'))
import broker, contracts, test_transport
from broker import save, inventory
from gate import load_json, file_hash, validate_baseline
from payloads import digest
import live_transport
from run_gate import OUT, prerequisites


def main():
    prerequisites()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    evidence = OUT / 'provider_probes' / stamp; evidence.mkdir(parents=True)
    policy = {'phase': 'PROVIDER_PROBE_ONLY', 'authority_sha256': file_hash(OUT / 'AUTHORITY_AND_SCHEDULE.json'),
              'final_reference_selection_seal_sha256': file_hash(OUT / 'FINAL_SELECTION_REFERENCE_SEAL.json'),
              'code_bindings': inventory(list(HERE.glob('*.py')) + list((HERE.parent / 'r002').glob('*.py'))),
              'real_observation_dispatch_authorized': False, 'probe_budget_ceiling_usd': '1.00'}
    save(evidence / 'PROBE_PHASE_POLICY.json', policy)
    runtime = ROOT / 'runtime/cp1_isolation/r003_provider_probe' / stamp
    runtime.mkdir(parents=True)
    old = ROOT / 'runtime/cp1_isolation/r001_container'
    shutil.copytree(old / 'python', runtime / 'python')
    shutil.copytree(old / 'code/artifacts', runtime / 'code/artifacts')
    for name, source in [('payloads.py', HERE.parent / 'r001'), ('container_worker.py', HERE.parent / 'r001'),
                         ('worker.py', HERE.parent / 'r002'), ('transport.py', HERE.parent / 'r002')]:
        shutil.copyfile(source / name, runtime / 'code' / name)
    roles = [('generator', n) for n in (1, 2, 3)] + [('evidence_support', 1), ('answer_equivalence', 1)]
    contexts = [broker.context(runtime, role, slot, f'{role}_{slot}') for role, slot in roles]
    binding = broker.runtime_binding(runtime, contexts)
    save(evidence / 'RUNTIME_BINDING.json', binding)
    save(evidence / 'CONTEXTS.json', contexts)
    q, package, corpus = test_transport.fixture()
    generator = {'question': q, 'registered': q, 'package': package, 'sealed_package': package, 'corpus': corpus}
    outputs, costs, calls = {}, Decimal(0), 0
    try:
        for ctx in contexts:
            if ctx['role'] == 'generator': inputs = generator
            elif ctx['role'] == 'evidence_support': inputs = {**generator, 'output_binding': outputs[1]}
            else: inputs = {'output_a_binding': outputs[1], 'output_b_binding': outputs[2]}
            wire, prepared = broker.prepare(runtime, binding, ctx, ctx['role'], inputs, evidence)
            bound = live_transport.cost_bound(wire, ctx['role'])
            if costs + bound > Decimal('1.00'): raise ValueError('provider probe budget cap')
            request_id = 'probe-' + uuid.uuid4().hex
            attempt = {'request_id': request_id, 'role': ctx['role'], 'slot': ctx['slot'], 'wire': wire,
                       'wire_sha256': digest(wire), 'max_reserved_cost_usd': str(bound), 'phase': policy['phase'],
                       'started_utc': datetime.now(timezone.utc).isoformat()}
            save(evidence / (ctx['label'] + '_request.json'), attempt)
            calls += 1
            raw = live_transport.post(wire, ctx['role'], request_id, policy)
            save(evidence / (ctx['label'] + '_raw_response.json'), raw)
            cost = live_transport.usage_cost(raw.get('usage', {}), ctx['role'])
            if cost > bound: raise ValueError('actual usage exceeds reserved envelope')
            costs += cost
            save(evidence / (ctx['label'] + '_billing.json'), {'usage': raw.get('usage'), 'settled_frozen_rate_usd': str(cost), 'reserved_usd': str(bound)})
            generation = None
            try: identity = live_transport.validate_identity(raw, ctx['role'])
            except ValueError:
                generation = live_transport.generation_details(raw, policy)
                save(evidence / (ctx['label'] + '_generation_metadata.json'), generation)
                identity = live_transport.validate_identity(raw, ctx['role'], generation)
            save(evidence / (ctx['label'] + '_identity.json'), identity)
            if ctx['role'] == 'generator':
                # Same accepted generator validator used in the preparation release.
                import verify as preparation_verify
                parsed = preparation_verify.parse_synthetic_generator_response(raw)
                if parsed['insufficient_evidence']: raise ValueError('synthetic generator probe abstained; evaluator binding not established')
                output = contracts.output_record(q, ctx['slot'], parsed['final_answer'], package)
                path = evidence / f'output_slot{ctx["slot"]}.json'; save(path, output)
                outputs[ctx['slot']] = {'path': str(path), 'sha256': file_hash(path)}
            validate_baseline(binding)
        report = {'passed': True, 'scope': 'ACTUAL_PROVIDER_SYNTHETIC_PROBE_ONLY', 'calls_started': calls,
                  'external_provider_identity_validated': True, 'settled_frozen_rate_usd': str(costs),
                  'code_bindings': policy['code_bindings'], 'real_question_dispatch_count': 0,
                  'candidate_specific_retrieval_count': 0, 'created_utc': datetime.now(timezone.utc).isoformat()}
        save(evidence / 'PROVIDER_PROBE_REPORT.json', report)
        print(json.dumps({'passed': True, 'evidence': str(evidence), 'calls_started': calls, 'settled_usd': str(costs)}))
        return 0
    except Exception as exc:
        save(evidence / 'PROVIDER_PROBE_BLOCKED.json', {'passed': False, 'error': type(exc).__name__, 'reason': str(exc),
             'calls_started': calls, 'confirmed_settled_frozen_rate_usd': str(costs),
             'real_question_dispatch_count': 0, 'created_utc': datetime.now(timezone.utc).isoformat()})
        print(json.dumps({'passed': False, 'evidence': str(evidence), 'error': type(exc).__name__, 'reason': str(exc), 'calls_started': calls}))
        return 2


if __name__ == '__main__': sys.exit(main())
