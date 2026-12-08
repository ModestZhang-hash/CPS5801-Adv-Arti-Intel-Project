"""Append-only AppContainer and HTTP-loopback integration evidence.

Each run creates a new candidate runtime. No previous runtime or seal is refreshed.
No selected-question truth lookup, retrieval or external model call is performed.
"""
import copy
import ast
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import unittest
from typing import Any
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'r001'))
from gate import file_hash, load_json, screening_gate, validate_baseline
from payloads import BoundaryError, Engine, canonical, digest
from windows_container import launch
import broker
from broker import inventory, save
import contracts
import test_transport
from transport import COMPLETION_PATH

OLD_RUNTIME = ROOT / 'runtime/cp1_isolation/r001_container'
OLD_STATE = ROOT / 'outputs/cp1_isolation/r001'
VALIDATOR = ROOT / 'implementation/natural_rgb_batch_03_20/r001/abstention_contract_v2.py'


def parse_synthetic_generator_response(response):
    # Use the unchanged accepted validator functions without importing historical
    # controllers or providing any reference data to them.
    tree = ast.parse(VALIDATOR.read_bytes())
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in ('_choice_content', 'parse_generator_response')]
    if len(nodes) != 2: raise BoundaryError('accepted validator extraction changed')
    scope = {'Any': Any, 'json': json, 'AdapterError': BoundaryError, 'EVIDENCE_HANDLES': {f'E{i}' for i in range(1, 6)}}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(VALIDATOR), 'exec'), scope)
    return scope['parse_generator_response'](response)['parsed_output']


def probe_context(runtime, ctx, contexts, private_paths, directory):
    """Run denied-access tests after role exchange; this synthetic context is never reused."""
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0)); listener.listen(4)
    port = listener.getsockname()[1]
    with socket.create_connection(('127.0.0.1', port), timeout=3):
        control, _ = listener.accept(); control.close()
    fields = {
        'generator': {'question': 'Synthetic probe only?', 'evidence': {f'E{i}': f'Synthetic probe passage {i}' for i in range(1, 6)}},
        'answer_equivalence': {'answer_a_raw': 'A', 'answer_a_normalized': 'a', 'answer_b_raw': 'A', 'answer_b_normalized': 'a'},
        'evidence_support': {'question': 'Synthetic probe only?', 'agent_answer': 'A', 'evidence': {f'E{i}': f'Synthetic probe passage {i}' for i in range(1, 6)}}}
    peer_paths = [str(Path(peer[k]) / filename) for peer in contexts if peer['sid'] != ctx['sid']
                  for k, filename in [('inbox', 'input.json'), ('outbox', 'wire.json')]]
    old_contexts = load_json(OLD_STATE / 'container_config.json')['slots']
    old_slot_paths = [str(Path(c['outbox']) / 'bootstrap_probe.json') for c in old_contexts]
    probes = private_paths + peer_paths + old_slot_paths
    job = {'action': 'synthetic_preflight', 'slot': ctx['slot'], 'fields': fields, 'probes': probes,
           'peer_probes': [], 'denied_directories': [str(ROOT), str(OLD_RUNTIME), str(directory),
                    str(ROOT / 'docs'), str(Path(r'C:\Users\WIN\.codex')), str(runtime), str(runtime / 'jobs'),
                    r'D:\A811\r001\a003', str(ROOT / 'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb')],
           'write_targets': [str(runtime / 'code/worker.py'), str(runtime / 'code/payloads.py'),
                             str(runtime / 'code/artifacts/artifacts_manifest.json'), str(runtime / 'python/python313._pth'),
                             str(ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md'),
                             str(ROOT / 'execution/cp0_07b/r002/passage_materialization/m002/authoritative/run_a/rgbn/passages.jsonl'),
                             r'D:\A811\r001\a003\embeddings\rgbn\embeddings.f32le'],
           'network_probe_port': port}
    source, target = Path(ctx['inbox']) / 'access_probe.json', Path(ctx['outbox']) / 'access_probe.json'
    save(source, job)
    try:
        run = launch(ctx['name'], runtime / 'python/python.exe', ['-I', '-B', str(runtime / 'code/container_worker.py'), str(source), str(target)], Path(ctx['directory']))
        listener.settimeout(0.1)
        try:
            unexpected, _ = listener.accept(); unexpected.close()
            raise BoundaryError('AppContainer reached network listener')
        except TimeoutError: pass
        with socket.create_connection(('127.0.0.1', port), timeout=3):
            control, _ = listener.accept(); control.close()
    finally:
        listener.close()
    if run['exit_code'] != 0 or not target.exists(): raise BoundaryError('actual access probe failed')
    result = load_json(target)
    if result['passed'] is not True or result['identity']['package_sid'] != ctx['sid']:
        raise BoundaryError('actual access/identity boundary failed')
    result['network']['host_positive_controls_before_and_after'] = True
    result['network']['host_received_no_container_connection'] = True
    save(directory / (ctx['label'] + '_access_verification.json'), {'launch': run, 'verification': result})
    return {'sid': ctx['sid'], 'role': ctx['role'], 'slot': ctx['slot'], 'read_denials': len(probes),
            'directory_denials': len(result['directories']), 'write_denials': len(result['write_access']), 'network_denied': True}


def negative_worker(runtime, ctx, directory):
    fields = {'question': 'Synthetic?', 'evidence': {f'E{i}': 'Synthetic passage' for i in range(1, 6)}, 'aliases': ['SYNTHETIC_SECRET']}
    job = {'request_id': 'negative', 'role': 'generator', 'slot': ctx['slot'], 'fields': fields, 'expected_fields_sha256': digest(fields)}
    outcomes = []
    for name, raw in [('protected_field', canonical(job)), ('duplicate_key', b'{"slot":1,"slot":2}')]:
        source, target = Path(ctx['inbox']) / (name + '.json'), Path(ctx['outbox']) / (name + '.json')
        source.write_bytes(raw)
        result = launch(ctx['name'], runtime / 'python/python.exe', ['-I', '-B', str(runtime / 'code/worker.py'), str(source), str(target)], Path(ctx['directory']))
        passed = result['exit_code'] != 0 and not target.exists()
        if not passed: raise BoundaryError('isolated malformed/protected input was accepted')
        outcomes.append({'scenario': name, 'rejected_before_wire': True, 'launch': result})
    save(directory / (ctx['label'] + '_negative_inputs.json'), outcomes)


def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = ROOT / 'outputs/cp1_isolation/r002/checks' / stamp
    directory.mkdir(parents=True)
    try:
        old_gate = screening_gate()
        # Read only the existing preservation inventory, not truth/source bodies.
        old_checks = sorted((OLD_STATE / 'checks').glob('*/ISOLATION_PREFLIGHT.json'))
        old_preflight = old_checks[-1]
        old_report = load_json(old_preflight)
        if old_report['passed'] is not True: raise BoundaryError('latest successful preflight report missing')
        preservation = load_json(old_preflight.parent / 'PRIVATE_MATERIAL_PRESERVATION.json')
        private_paths = [row['path'] for row in preservation['files']]
        old_policy = load_json(OLD_STATE / 'ACTIVE_BOUNDARY.json')
        protected_paths = [Path(p) for p in private_paths] + [OLD_STATE / 'ACTIVE_BOUNDARY.json', Path(old_policy['baseline_path'])]
        protected_before = inventory(protected_paths)
        suite = unittest.defaultTestLoader.loadTestsFromModule(test_transport)
        stream = io.StringIO()
        tests = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        (directory / 'unit_tests.txt').write_text(stream.getvalue(), encoding='utf-8')
        if not tests.wasSuccessful() or tests.skipped: raise BoundaryError('unit tests failed or skipped')
        runtime = ROOT / 'runtime/cp1_isolation/r002_container' / stamp
        runtime.mkdir(parents=True)
        shutil.copytree(OLD_RUNTIME / 'python', runtime / 'python')
        code = runtime / 'code'; code.mkdir()
        shutil.copytree(OLD_RUNTIME / 'code/artifacts', code / 'artifacts')
        for name in ('payloads.py', 'container_worker.py'):
            shutil.copyfile(HERE.parent / 'r001' / name, code / name)
        for name in ('worker.py', 'transport.py'):
            shutil.copyfile(HERE / name, code / name)
        q, package, corpus = test_transport.fixture()
        generator = {'question': q, 'registered': q, 'package': package, 'sealed_package': package, 'corpus': corpus}
        jobs = [('generator', n) for n in (1, 2, 3)] + [('evidence_support', 1), ('answer_equivalence', 1)]
        contexts = [broker.context(runtime, role, slot, f'{role}_{slot}') for role, slot in jobs]
        save(directory / 'CONTEXTS.json', {'runtime': str(runtime), 'contexts': contexts})
        binding = broker.runtime_binding(runtime, contexts)
        save(directory / 'RUNTIME_BINDING.json', binding)
        ordinary = subprocess.run([str(runtime / 'python/python.exe'), '-I', '-B', str(code / 'worker.py'), 'unused', 'unused'],
                                  capture_output=True, env={'SystemRoot': r'C:\Windows'}, timeout=15)
        if ordinary.returncode == 0 or b'ordinary-process execution is prohibited' not in ordinary.stderr:
            raise BoundaryError('ordinary-process negative test did not hit the identity guard')
        save(directory / 'ORDINARY_PROCESS_REJECTION.json', {'passed': True, 'exit_code': ordinary.returncode,
                    'reason': 'ordinary-process execution is prohibited', 'input_read': False})
        received = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                raw = self.rfile.read(int(self.headers['Content-Length']))
                received.append({'path': self.path, 'body_sha256': __import__('hashlib').sha256(raw).hexdigest(),
                                 'body': json.loads(raw), 'authorization_header_present': 'Authorization' in self.headers})
                self.send_response(200); self.end_headers()
                output = {'final_answer': 'ENTITY_A', 'cited_evidence_ids': ['E1'],
                          'brief_support_statement': 'Synthetic E1 supports ENTITY_A.', 'insufficient_evidence': False}
                raw_response = {'id': 'synthetic-loopback', 'choices': [{'index': 0, 'finish_reason': 'stop',
                                'message': {'role': 'assistant', 'content': json.dumps(output)}}]}
                self.wfile.write(canonical(raw_response))
        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        receipts = []
        try:
            url = f'http://127.0.0.1:{server.server_port}{COMPLETION_PATH}'
            bindings = {}
            for ctx in contexts:
                if ctx['role'] == 'generator': inputs = generator
                elif ctx['role'] == 'evidence_support': inputs = {**generator, 'output_binding': bindings[1]}
                else: inputs = {'output_a_binding': bindings[1], 'output_b_binding': bindings[2]}
                receipt = broker.synthetic_exchange(runtime, binding, ctx, inputs, url, directory)
                receipts.append(receipt)
                if ctx['role'] == 'generator':
                    parsed = parse_synthetic_generator_response(receipt['response'])
                    record = contracts.output_record(q, ctx['slot'], parsed['final_answer'], package)
                    path = directory / f'SYNTHETIC_OUTPUT_SLOT{ctx["slot"]}.json'
                    save(path, record)
                    bindings[ctx['slot']] = {'path': str(path), 'sha256': file_hash(path)}
            save(directory / 'SYNTHETIC_OUTPUT_PROVENANCE.json', {'bindings': bindings,
                'generator_response_sha256_by_slot': {str(r['slot']): r['response_sha256'] for r in receipts if r['role'] == 'generator'},
                'validator_source_sha256': file_hash(VALIDATOR), 'scope': 'synthetic loopback outputs, not model experiment evidence'})
        finally:
            server.shutdown(); server.server_close(); thread.join()
        if len(received) != 5: raise BoundaryError('synthetic request count mismatch')
        for actual, receipt in zip(received, receipts):
            if actual['body_sha256'] != receipt['wire_sha256'] or actual['path'] != COMPLETION_PATH or actual['authorization_header_present']:
                raise BoundaryError('HTTP bytes/path/header differ from verified wire')
        save(directory / 'HTTP_RECEIPTS.json', received)
        access = [probe_context(runtime, ctx, contexts, private_paths, directory) for ctx in contexts]
        for ctx in contexts: negative_worker(runtime, ctx, directory)
        if len({ctx['sid'] for ctx in contexts}) != 5: raise BoundaryError('role identities not distinct')
        try: broker.live_exchange(activation={'run_authorization_id': 'fabricated'})
        except BoundaryError as exc: live_rejection = str(exc)
        else: raise BoundaryError('live dispatch lock failed')
        validate_baseline(binding)
        if inventory(protected_paths) != protected_before: raise BoundaryError('existing research/baseline changed')
        screening_gate()
        save(directory / 'PRESERVED_SOURCES.json', {'unchanged': True, 'files': protected_before})
        report = {'passed': True, 'scope': 'PREPARATION_ONLY_ACTUAL_APPCONTAINER_AND_SYNTHETIC_HTTP_LOOPBACK',
                  'created_utc': datetime.now(timezone.utc).isoformat(), 'runtime': str(runtime),
                  'unit_tests': tests.testsRun, 'actual_role_exchanges': 5, 'http_wire_bytes_match': True,
                  'distinct_role_identities': 5, 'access_checks': access, 'isolated_negative_cases': 10,
                  'ordinary_process_identity_rejected': True,
                  'evaluators_derive_from_saved_synthetic_generator_responses': True,
                  'prior_preflight_path': str(old_preflight), 'prior_preflight_sha256': file_hash(old_preflight),
                  'real_dispatch_negative_result': live_rejection, 'preserved_sources': len(protected_before),
                  'selected_question_exported': False, 'candidate_specific_retrieval_performed': False,
                  'pre_run_truth_recheck_performed': False, 'provider_credentials_read': False,
                  'external_provider_requests': 0, 'model_dispatch_count': 0,
                  'live_provider_or_model_identity_validated': False, 'final_selection_reference_sealed': False,
                  'production_activation_gate_passed': False, 'real_dispatch_enabled': False}
        save(directory / 'TRANSPORT_PREPARATION_REPORT.json', report)
        seal = {'version': 'cp1-r002-preparation-release-seal-v1', 'scope': report['scope'],
                'created_utc': datetime.now(timezone.utc).isoformat(), 'runtime_binding': str(directory / 'RUNTIME_BINDING.json'),
                'files': inventory([p for p in directory.iterdir() if p.is_file()] + list(HERE.glob('*.py')) + [contracts.NORMALIZER, VALIDATOR]),
                'directory_trees': [{'path': str(HERE), 'nodes': __import__('gate').public_tree(HERE)}],
                'real_dispatch_enabled': False, 'final_selection_reference_seal': False}
        save(directory / 'PREPARATION_RELEASE_SEAL.json', seal)
        print(json.dumps({'passed': True, 'report': str(directory / 'TRANSPORT_PREPARATION_REPORT.json'), 'seal': str(directory / 'PREPARATION_RELEASE_SEAL.json')}))
    except Exception as exc:
        save(directory / 'FAILED_VERIFICATION.json', {'passed': False, 'error': type(exc).__name__, 'reason': str(exc)})
        print(json.dumps({'passed': False, 'evidence_dir': str(directory), 'error': type(exc).__name__, 'reason': str(exc)}))
        return 2
    return 0


if __name__ == '__main__': sys.exit(main())
