import importlib.util
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / 'r001'))
import cluster_core
if (HERE / 'resume.py').exists():
    import resume as target
else:
    target = cluster_core


class ResumeTests(unittest.TestCase):
    def api(self, name):
        self.assertTrue(callable(getattr(target, name, None)), f'missing resume behavior: {name}')
        return getattr(target, name)

    def test_transport_mapping_and_no_model_seed(self):
        body = {'model':'gpt-4.1-mini-2025-04-14','messages':[], 'max_completion_tokens':200,
                'temperature':0.2,'top_p':1.0,'n':1,'store':False,'frequency_penalty':0.0,
                'presence_penalty':0.0,'response_format':{'type':'json_schema'}}
        wire = self.api('map_body')(body)
        self.assertEqual(wire['model'], 'openai/gpt-4.1-mini')
        self.assertEqual(wire['max_tokens'],200)
        self.assertEqual(wire['provider']['only'],['openai'])
        self.assertFalse(wire['provider']['allow_fallbacks'])
        self.assertTrue(wire['provider']['require_parameters'])
        self.assertEqual(wire['provider']['data_collection'],'deny')
        self.assertFalse(set(wire) & {'seed','n','store','max_completion_tokens','frequency_penalty','presence_penalty'})
        self.assertIn('max_completion_tokens',body)
        for change in ({'model':'other'}, {'seed':101}, {'n':2}, {'store':True}, {'presence_penalty':0.1}):
            with self.assertRaises(ValueError): self.api('map_body')({**body,**change})

    def test_sdk_disables_hidden_retries(self):
        client = self.api('make_client')('unit-test-placeholder')
        self.assertEqual(client.max_retries,0)
        self.assertEqual(str(client.base_url),'https://openrouter.ai/api/v1/')
        client.close()

    def test_file_transport_requires_budget_and_saved_request_binding(self):
        fn=self.api('validate_bridge_job')
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            from records import AppendOnlyStore
            ex=Path(tmp);store=AppendOnlyStore(ex)
            store.write_json('AUTHORIZATION_RECEIPT.json',{'authorization_id':'approved'})
            store.write_json('BUDGET_ADMISSION.json',{'reservation_id':'reserved','decision':'ADMITTED'})
            wire={'model':'openai/gpt-4.1','max_tokens':128,'provider':target.accepted.ROUTING,'messages':[]}
            saved={'wire_body':wire,'controls':{'authorization_id':'approved','reservation_id':'reserved'}}
            store.write_json('requests/support_run_1_attempt_1.json',saved)
            job={'attempt_id':'support_run_1_attempt_1','wire_sha256':cluster_core.canonical_sha256(wire)}
            self.assertEqual(fn(ex,job),wire)
            with self.assertRaises(ValueError):fn(ex,{**job,'wire_sha256':'tampered'})
            with self.assertRaises(ValueError):fn(ex,{**job,'attempt_id':'../../outside'})

    def test_semantic_edges_merge_and_conflicts_remain_unresolved(self):
        fn=self.api('resolve_classes')
        self.assertEqual(fn(['NYC','New York City','Boston'],{'0:1':'EQUIVALENT','0:2':'DIFFERENT','1:2':'DIFFERENT'})['majority_status'],'MAJORITY_2_OF_3')
        self.assertEqual(fn(['x','y','z'],{'0:1':'EQUIVALENT','0:2':'DIFFERENT','1:2':'EQUIVALENT'})['majority_status'],'UNRESOLVED_EQUIVALENCE')
        self.assertEqual(fn(['x','y','z'],{'0:1':'UNCERTAIN','0:2':'DIFFERENT','1:2':'DIFFERENT'})['majority_status'],'UNRESOLVED_EQUIVALENCE')
        self.assertEqual(fn(['','', 'Boston'],{})['majority_status'],'UNRESOLVED_EQUIVALENCE')

    def test_local_equivalence_only_resolves_normalized_match(self):
        fn=self.api('local_pair')
        self.assertEqual(fn('The Abbey','abbey'),'EQUIVALENT')
        self.assertIsNone(fn('NYC','New York City'))
        self.assertEqual(fn('',''),'UNCERTAIN')

    def test_gold_is_not_used_as_semantic_evaluator(self):
        fn=self.api('correctness')
        self.assertEqual(fn(['Westminster Abbey'],['westminster abbey'])['status'],'CORRECT')
        self.assertEqual(fn(['St George Chapel'],['Westminster Abbey'])['status'],'UNRESOLVED_MANUAL_REVIEW_REQUIRED')

    def test_request_is_persisted_before_dispatch_and_tampering_rejected(self):
        fn=self.api('dispatch_saved')
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            from records import AppendOnlyStore
            store=AppendOnlyStore(Path(tmp))
            wire={'model':'openai/gpt-4.1','messages':[{'role':'user','content':'Actual runtime answer: ORCHID'}]}
            ctl={'authorization_id':'a','reservation_id':'b','manifest_id':'c'}
            seen=[]
            def send(body):
                saved=json.loads((Path(tmp)/'requests/call_1.json').read_text())
                self.assertEqual(saved['wire_body'],body)
                self.assertIn('ORCHID',json.dumps(body))
                self.assertTrue((Path(tmp)/'attempt_events.jsonl').is_file())
                seen.append(body)
                return {'id':'fixture'}
            fn(store,'call_1',wire,ctl,send)
            self.assertEqual(len(seen),1)
            with self.assertRaises(FileExistsError):fn(store,'call_1',wire,ctl,send)

    def test_budget_envelope_covers_nine_calls_and_retries(self):
        fn=self.api('budget_plan')
        generators=[{'max_tokens':200,'messages':[]} for _ in range(3)]
        supports=[{'max_tokens':128,'messages':[]} for _ in range(3)]
        equivalents=[{'max_tokens':128,'messages':[]} for _ in range(3)]
        plan=fn(generators,supports,equivalents)
        self.assertEqual(len(plan['calls']),9)
        self.assertEqual(sum(c['attempt_limit'] for c in plan['calls']),18)
        self.assertGreater(Decimal(plan['reservation_usd']),Decimal('0.02'))
        self.assertGreater(plan['calls'][3]['input_token_upper_bound'],4800)

    def test_usage_decimal_calculation(self):
        fn=self.api('usage_cost')
        self.assertEqual(fn({'prompt_tokens':1000,'completion_tokens':100,'prompt_tokens_details':{'cached_tokens':100}},'generator'),Decimal('0.000530'))

    def test_evaluator_schema_uncertain_is_valid_not_retry(self):
        fn=self.api('parse_output')
        raw={'choices':[{'finish_reason':'stop','message':{'content':'{"label":"UNCERTAIN","brief_reason":"Not enough context."}'}}]}
        self.assertEqual(fn(raw,'answer_equivalence')['label'],'UNCERTAIN')
        raw['choices'][0]['message']['content']='{"label":"SUPPORTED","brief_reason":"x","extra":1}'
        with self.assertRaises(ValueError):fn(raw,'evidence_support')

    def test_real_sdk_wire_and_hidden_retry_count(self):
        from unittest.mock import patch
        import httpx2 as httpx
        from openai import OpenAI, InternalServerError
        sent=[]
        def handler(request):
            sent.append(json.loads(request.content))
            return httpx.Response(500,json={'error':{'message':'fixture failure'}})
        def factory(secret):
            return OpenAI(api_key='test-placeholder',base_url='https://openrouter.ai/api/v1',max_retries=0,http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        wire={'model':'openai/gpt-4.1','messages':[{'role':'user','content':'runtime ORCHID'}], 'max_tokens':128,'provider':{'only':['openai'],'allow_fallbacks':False}}
        with patch.object(target,'make_client',factory):
            with self.assertRaises(InternalServerError):target.send_wire(wire,'test_attempt')
        self.assertEqual(sent,[wire])

    def test_locked_sources_accept_sealed_request_member_mapping(self):
        # Read-only hash binding, without selector/retrieval/provider activity.
        result=self.api('bind_sources')()
        self.assertEqual(result[0]['question_id'],'rgb:en_refine:160')

    def test_execution_accounts_schema_retry_and_semantic_uncertainty(self):
        from unittest.mock import patch
        from records import AppendOnlyStore
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            root=Path(tmp); ex=root/'execution'; store=AppendOnlyStore(ex)
            ledger=root/'ledger.jsonl';ledger.write_text('{"cumulative_settled_usd":"0.12"}\n')
            store.write_json('TEST_RESULTS.json',{'passed':True,'implementation_sha256':{}})
            store.write_json('SOURCE_BINDING.json',{'files':[]})
            store.write_json('AUTHORIZATION_RECEIPT.json',{'authorization_id':'fixture-authorized'})
            store.write_json('SELECTION_MANIFEST.json',{'selected_question_id':'fixture'})
            store.write_json('QUESTION_RECORD_PUBLIC.json',{'question_text':'What is the fictional station code?'})
            ref={'gold_reference':['ALPHA'],'gold_reference_sha256':cluster_core.canonical_sha256(['ALPHA'])}
            store.write_json('restricted/REFERENCE_RECORD.json',ref)
            for i in range(1,4):
                package={'run_id':f'run_{i}','retrieval_seed':[101,202,303][i-1],'condition_id':'N','artifact_space':'rgbn','retrieval_configuration_id':cluster_core.RETRIEVAL_CONFIGURATION_ID,'index_identity_sha256':cluster_core.INDEX_IDENTITY,'candidate_count':20,'candidate_passage_ids':[f'p{n}' for n in range(20)],'package_id':f'fixture-{i}','passages':[{'passage_id':f'p{n}','document_id':f'd{n}','source_id':f's{n}','retrieval_rank':n+1,'text':'Fictional code ALPHA.'} for n in range(5)]}
                store.write_json(f'evidence_packages/run_{i}.json',package)
            wires=[{'model':'openai/gpt-4.1-mini','messages':[],'max_tokens':200} for _ in range(3)]
            store.write_json('PREPARED_GENERATOR_WIRES.json',wires)
            plan=target.budget_plan(wires,[{'messages':[{'content':'x'*3000}],'max_tokens':128}]*3,[{'messages':[{'content':'x'*3000}],'max_tokens':128}]*3)
            plan['reservation_id']='fixture-reservation';store.write_json('CALL_PLAN.json',plan)
            sent=[]
            def fake_send(wire,aid):
                sent.append(aid)
                if aid=='generator_run_1_attempt_1':content='invalid-json'
                elif aid.startswith('generator'):
                    content=json.dumps({'final_answer':'ALPHA' if not aid.startswith('generator_run_3') else 'Alpha location','cited_evidence_ids':['E1'],'brief_support_statement':'fixture','insufficient_evidence':False})
                else:content=json.dumps({'label':'SUPPORTED' if aid.startswith('support') else 'UNCERTAIN','brief_reason':'fixture'})
                rate=0.000164 if aid.startswith('generator') else 0.00082
                return {'http_status':200,'raw_response':{'id':aid,'choices':[{'finish_reason':'stop','message':{'content':content}}],'usage':{'prompt_tokens':10,'completion_tokens':100,'cost':rate}}}
            with patch.multiple(target,EXEC=ex,LEDGER=ledger),patch.object(target,'catalog_check',lambda s:None),patch.object(target,'validate_identity',lambda r,w:{'provider':'OpenAI'}),patch.object(target,'send_wire',fake_send),patch.object(target,'seal',lambda:None):
                target.execute()
            status=json.loads((ex/'EXECUTION_STATUS.json').read_text())
            costs=json.loads((ex/'COST_RECONCILIATION.json').read_text())
            failure=(ex/'EXECUTION_FAILURE.json').read_text() if (ex/'EXECUTION_FAILURE.json').exists() else ''
            self.assertEqual(status['terminal_status'],'COMPLETE_EXECUTION_MANUAL_REVIEW_REQUIRED',failure)
            self.assertEqual(len(sent),9) # 4 generators + 3 support + 2 unresolved pairs
            self.assertEqual(costs['provider_attempt_count'],9)
            self.assertTrue(costs['attempt_cost_event_ledger_counts_match'])
            self.assertEqual(Decimal(costs['charged_cost_usd']),Decimal('0.004756'))
            self.assertNotIn('equivalence_1_3_attempt_2',sent)
            request=json.loads((ex/'requests/support_run_3_attempt_1.json').read_text())
            self.assertIn('Alpha location',json.dumps(request['wire_body']))
            events=[json.loads(line) for line in ledger.read_text().splitlines()]
            self.assertEqual(events[-1]['event'],'RESERVATION_RELEASED')
            self.assertTrue((ex/'CP018_SCHEMA_VALIDATION.json').is_file())

if __name__=='__main__': unittest.main(verbosity=2)
