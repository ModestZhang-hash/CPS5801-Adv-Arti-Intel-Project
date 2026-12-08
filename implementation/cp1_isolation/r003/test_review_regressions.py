import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import live_transport,batch,test_batch_controls,test_transport


class ReviewRegressions(unittest.TestCase):
    def test_undated_alias_without_endpoint_version_rejected(self):
        raw={'model':'openai/gpt-4.1-mini','provider':'OpenAI','openrouter_metadata':{
             'requested':'openai/gpt-4.1-mini','routing_strategy':'direct','fallback':False,
             'provider_attempts':[{'provider':'OpenAI'}]}}
        with self.assertRaisesRegex(ValueError,'dated model evidence'):live_transport.validate_identity(raw,'generator')
        raw['openrouter_metadata']['provider_attempts'][0]['model']='openai/gpt-4.1-mini-2025-04-14'
        self.assertTrue(live_transport.validate_identity(raw,'generator')['affirmative_actual_dated_model_evidence'])

    def test_direct_production_post_without_provenance_never_enters_http(self):
        policy={'phase':'REAL_CP1_BATCH'}
        with patch('run_gate.validate_phase'),patch.object(live_transport,'_http') as http:
            with self.assertRaisesRegex(live_transport.AdmissionError,'mandatory broker provenance'):
                live_transport.post({'model':'openai/gpt-4.1-mini','max_tokens':200},'generator','test',policy)
            http.assert_not_called()

    def test_identity_failure_remains_operational_and_billed(self):
        q,_,_=test_transport.fixture();m=test_batch_controls.BatchControls().money();m.reserve(q['question_id'],batch.Decimal('.5'))
        raw={'choices':[{'finish_reason':'stop','message':{'content':'{}'}}],'usage':{'prompt_tokens':1,'completion_tokens':1}}
        wire={'model':'openai/gpt-4.1-mini','max_tokens':200}
        with test_batch_controls.retained_test_directory() as folder:
            root=Path(folder);ctx={'role':'generator','slot':1,'label':'generator_1_attempt1'}
            calls=batch.Calls(q,root,None,None,{('generator',1):ctx},{'run_manifest_sha256':'test-only'},m)
            with patch.object(batch.broker,'prepare',return_value=(wire,{})),patch.object(batch,'validate_phase'),patch.object(batch,'file_hash',return_value='synthetic'),patch.object(live_transport,'post',return_value=raw),patch.object(live_transport,'validate_identity',side_effect=ValueError('identity drift')),patch.object(live_transport,'generation_details',side_effect=ValueError('metadata unavailable')):
                with self.assertRaises(ValueError):calls.call('generator',1,{})
            terminal=json.loads((root/'generator_1_OPERATIONAL_TERMINAL.json').read_text(encoding='utf-8'))
            self.assertIsNone(terminal['scientific_output_state']);self.assertEqual(terminal['stage'],'PROVIDER_IDENTITY_VALIDATION')
            self.assertTrue(terminal['completion_received']);self.assertGreater(m.running,batch.Decimal('.3'))

    def test_controller_admission_failure_stops_without_billing_or_retry(self):
        q,_,_=test_transport.fixture();m=test_batch_controls.BatchControls().money();m.reserve(q['question_id'],batch.Decimal('.5'))
        wire={'model':'openai/gpt-4.1-mini','max_tokens':200}
        with test_batch_controls.retained_test_directory() as folder:
            root=Path(folder);ctx={'role':'generator','slot':1,'label':'generator_1_attempt1'}
            calls=batch.Calls(q,root,None,None,{('generator',1):ctx},{'run_manifest_sha256':'test-only'},m)
            with patch.object(batch.broker,'prepare',return_value=(wire,{})),patch.object(batch,'validate_phase'),patch.object(batch,'file_hash',return_value='synthetic'),patch.object(live_transport,'post',side_effect=live_transport.AdmissionError('package proof mismatch')) as post:
                with self.assertRaises(live_transport.AdmissionError):calls.call('generator',1,{})
                self.assertEqual(post.call_count,1)
            terminal=json.loads((root/'generator_1_OPERATIONAL_TERMINAL.json').read_text(encoding='utf-8'))
            self.assertIsNone(terminal['scientific_output_state']);self.assertFalse(terminal['request_sent'])
            self.assertEqual(m.unknown,0);self.assertEqual(calls.calls,0)


if __name__=='__main__':unittest.main(verbosity=2)
