"""No provider calls: exercise admission, error accounting and slot semantics."""
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
import uuid
from contextlib import contextmanager
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).parent))
import batch,budget,test_transport


@contextmanager
def retained_test_directory():
    folder=batch.OUT/'control_test_evidence'/uuid.uuid4().hex
    folder.mkdir(parents=True)
    yield str(folder)


class BatchControls(unittest.TestCase):
    def money(self):
        m=budget.Budget.__new__(budget.Budget)
        m.running=Decimal('.3');m.outstanding=m.reservation=m.unknown=Decimal(0)
        m.events=[];m.event=lambda *a,**k:m.events.append((a,k))
        return m

    def test_unknown_billing_remains_reserved_after_other_settlement(self):
        m=self.money();m.reserve('q',Decimal('.8'))
        m.hold_unknown('q',Decimal('.2'),'a1');m.settle('q',Decimal('.1'),'a2');m.release('q')
        self.assertEqual(m.running,Decimal('.4'));self.assertEqual(m.outstanding,Decimal('.2'))

    def test_question_and_shared_caps_and_billed_overrun_are_not_hidden(self):
        m=self.money()
        with self.assertRaises(ValueError):m.reserve('q',Decimal('1.01'))
        m.running=Decimal('19.9')
        with self.assertRaises(ValueError):m.reserve('q',Decimal('.2'))
        m.running=Decimal('.3');m.reserve('q',Decimal('.1'))
        with self.assertRaises(ValueError):m.settle('q',Decimal('.2'),'overrun')
        self.assertEqual(m.running,Decimal('.5'));self.assertEqual(m.events[-1][0][0],'ATTEMPT_SETTLED')

    def test_abstention_rejection_provider_failure_and_unstarted_are_distinct(self):
        self.assertEqual(batch.terminal(1,{'insufficient_evidence':True},True,True)['scientific_output_state'],'VALID_ABSTENTION')
        self.assertEqual(batch.terminal(1,None,True,True)['scientific_output_state'],'REJECTED_OUTPUT')
        self.assertEqual(batch.terminal(1,None,False,True)['operational_outcome'],'PROVIDER_NO_OUTPUT')
        self.assertEqual(batch.terminal(1)['operational_outcome'],'NEVER_EXECUTED')

    def test_exhausted_admission_rejects_before_http(self):
        q,pkg,corpus=test_transport.fixture();m=self.money()
        with retained_test_directory() as folder:
            ctx={'role':'generator','slot':1,'label':'generator_1_attempt1'}
            calls=batch.Calls(q,Path(folder),None,None,{('generator',1):ctx},{},m)
            with patch.object(batch.broker,'prepare',return_value=({'model':'openai/gpt-4.1-mini','max_tokens':200},{})),patch.object(batch.live_transport,'post') as post:
                with self.assertRaises(RuntimeError):calls.call('generator',1,{})
                post.assert_not_called()

    def test_schema_retry_is_identical_and_all_actual_costs_settle(self):
        q,pkg,corpus=test_transport.fixture();m=self.money();m.reserve(q['question_id'],Decimal('.5'))
        raw={'choices':[{'finish_reason':'length','message':{'content':'{}'}}],
             'usage':{'prompt_tokens':1,'completion_tokens':1}}
        wire={'model':'openai/gpt-4.1-mini','max_tokens':200}
        with retained_test_directory() as folder:
            ctx={'role':'generator','slot':1,'label':'generator_1_attempt1'}
            calls=batch.Calls(q,Path(folder),None,None,{('generator',1):ctx},{'run_manifest_sha256':'test-only'},m)
            with patch.object(batch.broker,'prepare',return_value=(wire,{})),patch.object(batch.runtime_ops,'retry_context',return_value={**ctx,'label':'generator_1_attempt2'}),patch.object(batch,'validate_phase'),patch.object(batch,'file_hash',return_value='synthetic-hash'),patch.object(batch.live_transport,'post',return_value=raw) as post,patch.object(batch.live_transport,'validate_identity',return_value={'valid':True}):
                parsed,received,sent,reason=calls.call('generator',1,{})
                self.assertIsNone(parsed);self.assertTrue(received and sent);self.assertEqual(reason,'schema_failure')
                self.assertEqual(post.call_count,2);self.assertEqual(post.call_args_list[0].args[0],post.call_args_list[1].args[0])
                self.assertEqual(sum(e[0][0]=='ATTEMPT_SETTLED' for e in m.events),2)


if __name__=='__main__':unittest.main(verbosity=2)
