"""Synthetic contract and transport tests; never uses provider credentials."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'implementation/cp1_isolation/r001'))
from payloads import BoundaryError, Engine, canonical, digest


class ReleaseExists(unittest.TestCase):
    def test_preparation_implementation_exists(self):
        for name in ('contracts.py', 'transport.py', 'worker.py', 'broker.py', 'verify.py', 'manifest.py'):
            with self.subTest(name=name):
                self.assertTrue((HERE / name).is_file(), 'authorized preparation implementation is missing')


def fixture():
    q = {'question_id': 'synthetic-question', 'cluster_id': 'synthetic-cluster',
         'question_text': 'Which synthetic entity has property P?', 'condition_id': 'N', 'replicate_id': 'cp1_first'}
    import hashlib
    q['question_text_sha256'] = hashlib.sha256(q['question_text'].encode()).hexdigest()
    corpus, package = {}, {}
    for n in range(1, 6):
        payload = {'body': f'SYNTHETIC passage {n}: ENTITY_A has property P.'}
        pid = f'synthetic-{n}'
        corpus[pid] = {'artifact_space': 'rgbn', 'passage_id': pid, 'payload': payload, 'passage_payload_sha256': digest(payload)}
        package[f'E{n}'] = {'passage_id': pid, 'passage_payload_sha256': digest(payload), 'text': payload['body']}
    return q, package, corpus


@unittest.skipUnless(importlib.util.find_spec('contracts'), 'release not implemented yet')
class Contracts(unittest.TestCase):
    def setUp(self):
        import contracts
        self.c = contracts
        self.q, self.p, self.corpus = fixture()

    def test_generator_cp1_first_and_natural_provenance(self):
        fields = self.c.generator_fields(self.q, self.q, self.p, self.p, self.corpus)
        self.assertEqual(fields['question'], self.q['question_text'])
        self.assertEqual(set(fields), {'question', 'evidence'})
        poisoned = copy.deepcopy(self.p)
        poisoned['E1']['text'] = 'screener discovery'
        with self.assertRaises(BoundaryError):
            self.c.generator_fields(self.q, self.q, poisoned, self.p, self.corpus)

    def test_question_metadata_and_wrong_replicate_rejected(self):
        for field, value in [('aliases', ['secret']), ('replicate_id', 1), ('condition_id', 'PAT')]:
            q = {**self.q, field: value}
            with self.subTest(field=field), self.assertRaises(BoundaryError):
                self.c.generator_fields(q, q, self.p, self.p, self.corpus)

    def test_support_binds_own_slot_answer_and_evidence(self):
        result = self.c.output_record(self.q, 1, 'ENTITY_A', self.p)
        fields = self.c.support_fields(self.q, 1, result, self.p, self.p, self.corpus)
        self.assertEqual(fields['agent_answer'], 'ENTITY_A')
        with self.assertRaises(BoundaryError):
            self.c.support_fields(self.q, 2, result, self.p, self.p, self.corpus)
        changed = copy.deepcopy(self.p)
        changed['E1']['text'] += ' changed'
        with self.assertRaises(BoundaryError):
            self.c.support_fields(self.q, 1, result, changed, changed, self.corpus)

    def test_equivalence_normalizes_only_actual_answers(self):
        a = self.c.output_record(self.q, 1, 'January 2, 2020', self.p)
        b = self.c.output_record(self.q, 2, '2020-01-02', self.p)
        fields = self.c.equivalence_fields(a, b)
        self.assertEqual(fields['answer_a_normalized'], '2020-01-02')
        self.assertEqual(fields['answer_b_normalized'], '2020-01-02')
        with self.assertRaises(BoundaryError):
            self.c.equivalence_fields({**a, 'aliases': ['correct']}, b)
        with self.assertRaises(BoundaryError):
            self.c.equivalence_fields(a, {**b, 'question_id': 'another'})


@unittest.skipUnless(importlib.util.find_spec('transport'), 'release not implemented yet')
class Transport(unittest.TestCase):
    def test_duplicate_keys_and_nonfinite_rejected(self):
        from transport import strict_json
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'[]'):
            with self.subTest(raw=raw), self.assertRaises(BoundaryError):
                strict_json(raw)

    def test_live_dispatch_fails_before_credential_or_network(self):
        from transport import send_live
        with self.assertRaisesRegex(BoundaryError, 'locked'):
            send_live({'model': 'openai/gpt-4.1-mini'}, {'run_authorization_id': 'hand-written'})

    def test_synthetic_route_rejects_external_hosts_and_wrong_paths(self):
        from transport import send_synthetic
        for url in ('https://openrouter.ai/api/v1/chat/completions', 'http://localhost:1234/api/v1/chat/completions',
                    'http://127.0.0.1:1234/wrong', 'http://user@127.0.0.1:1234/api/v1/chat/completions'):
            with self.subTest(url=url), self.assertRaises(BoundaryError):
                send_synthetic({}, url)

    def test_exact_http_bytes_and_no_redirect_or_retry(self):
        from transport import send_synthetic
        seen = []
        statuses = [200, 302, 503]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_POST(self):
                seen.append((self.path, self.rfile.read(int(self.headers['Content-Length'])), dict(self.headers)))
                self.send_response(statuses.pop(0))
                self.send_header('Location', 'https://example.invalid')
                self.end_headers()
                self.wfile.write(b'{"id":"synthetic-response","choices":[]}')
        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        wire = {'model': 'synthetic', 'messages': [{'role': 'user', 'content': '合成'}]}
        try:
            url = f'http://127.0.0.1:{server.server_port}/api/v1/chat/completions'
            self.assertEqual(send_synthetic(wire, url)['id'], 'synthetic-response')
            for _ in range(2):
                with self.assertRaises(BoundaryError): send_synthetic(wire, url)
            self.assertEqual(len(seen), 3)
            self.assertTrue(all(body == canonical(wire) for _, body, _ in seen))
            self.assertTrue(all(not any(k.lower() == 'authorization' for k in h) for _, _, h in seen))
        finally:
            server.shutdown(); server.server_close(); thread.join()


class BrokerBindings(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'outputs/cp1_preparation/20261102_r001')
        self.addCleanup(self.temp.cleanup)

    def output_binding(self, name, row):
        from gate import file_hash
        path = Path(self.temp.name) / name
        path.write_bytes(canonical(row))
        return {'path': str(path), 'sha256': file_hash(path)}

    def test_broker_constructs_equivalence_from_bound_outputs_only(self):
        import broker, contracts
        q, p, _ = fixture()
        a, b = contracts.output_record(q, 1, 'January 2, 2020', p), contracts.output_record(q, 2, '2020-01-02', p)
        inputs = {'output_a_binding': self.output_binding('a.json', a), 'output_b_binding': self.output_binding('b.json', b)}
        actual = broker.role_fields('answer_equivalence', 1, inputs)
        self.assertEqual(actual['answer_a_normalized'], '2020-01-02')
        with self.assertRaises(BoundaryError):
            broker.role_fields('answer_equivalence', 1, {**inputs, 'answer_a_normalized': 'truth alias'})

    def test_broker_constructs_support_from_own_bound_output_only(self):
        import broker, contracts
        q, p, corpus = fixture()
        inputs = {'question': q, 'registered': q, 'package': p, 'sealed_package': p, 'corpus': corpus,
                  'output_binding': self.output_binding('a.json', contracts.output_record(q, 1, 'ENTITY_A', p))}
        self.assertEqual(broker.role_fields('evidence_support', 1, inputs)['agent_answer'], 'ENTITY_A')
        with self.assertRaises(BoundaryError): broker.role_fields('evidence_support', 2, inputs)
        with self.assertRaises(BoundaryError): broker.role_fields('evidence_support', 1, {**inputs, 'agent_answer': 'unbound'})
        Path(inputs['output_binding']['path']).write_bytes(canonical(contracts.output_record(q, 1, 'CHANGED_ANSWER', p)))
        with self.assertRaises(BoundaryError): broker.role_fields('evidence_support', 1, inputs)

    def test_host_rejects_substituted_identity_or_wire(self):
        import broker
        engine = Engine(ROOT / 'runtime/cp1_isolation/r001_container/code/artifacts')
        fields = {'question': 'Synthetic?', 'evidence': {f'E{i}': 'Synthetic passage' for i in range(1, 6)}}
        wire = engine.wire('generator', fields, 1)
        ctx = {'slot': 1, 'sid': 'synthetic-sid'}
        result = {'request_id': 'id', 'role': 'generator', 'slot': 1, 'fields_sha256': digest(fields),
                  'identity': {'is_appcontainer': True, 'package_sid': 'synthetic-sid'}, 'wire': wire, 'wire_sha256': digest(wire)}
        for kind in ('identity', 'wire', 'role', 'fields'):
            bad = copy.deepcopy(result)
            if kind == 'identity': bad['identity']['is_appcontainer'] = False
            elif kind == 'wire': bad['wire']['messages'][1]['content'] += ' unbound material'; bad['wire_sha256'] = digest(bad['wire'])
            elif kind == 'role': bad['role'] = 'evidence_support'
            else: bad['fields_sha256'] = 'changed'
            with self.subTest(kind=kind), self.assertRaises(BoundaryError):
                broker.verify_result(bad, ctx, 'id', 'generator', fields, engine)

    def test_source_and_runtime_tree_drift_rejected(self):
        from gate import public_tree, validate_baseline, file_hash
        with tempfile.TemporaryDirectory(dir=ROOT / 'outputs/cp1_preparation/20261102_r001') as temp:
            root = Path(temp); source = root / 'code.py'; source.write_text('original')
            baseline = {'files': [{'path': str(source), 'resolved_path': str(source.resolve()), 'sha256': file_hash(source)}],
                        'directory_trees': [{'path': str(root), 'nodes': public_tree(root)}]}
            source.write_text('changed')
            with self.assertRaises(BoundaryError): validate_baseline(baseline)
            source.write_text('original'); (root / 'unexpected.py').write_text('injection')
            with self.assertRaises(BoundaryError): validate_baseline(baseline)

    def test_inactive_manifest_rejects_promoted_identity_flags(self):
        import manifest
        base = json.loads(manifest.OLD_DRAFT.read_text())
        base['status'] = 'PREPARATION_VERIFIED_AWAITING_OWNER_REVIEW_NOT_ACTIVATED'
        base['transport_preparation'] = {'actual_appcontainer_loopback_integration_validated': True,
             'external_provider_connection_validated': False, 'provider_model_version_identity_validated': False,
             'live_entry_activation_validated': False}
        base['sealing_sequence'] = {'owner_review_status': 'PENDING', 'new_instructor_confirmation_obtained': False}
        base['execution_gate'].update(batch_start_utc=None, later_actions_authorized=False)
        for section, key in [('transport_preparation', 'external_provider_connection_validated'),
                             ('transport_preparation', 'provider_model_version_identity_validated'),
                             ('transport_preparation', 'live_entry_activation_validated'),
                             ('model_and_transport_identity', 'isolated_real_transport_integration_validated'),
                             ('execution_gate', 'fresh_real_transport_recheck_passed'),
                             ('execution_gate', 'later_actions_authorized'),
                             ('sealing_sequence', 'new_instructor_confirmation_obtained')]:
            value = copy.deepcopy(base); value[section][key] = True
            with self.subTest(key=key), self.assertRaises(BoundaryError): manifest.assert_inactive(value)


if __name__ == '__main__': unittest.main(verbosity=2)
