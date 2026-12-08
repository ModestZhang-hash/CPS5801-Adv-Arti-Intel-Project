import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent

class BatchTests(unittest.TestCase):
    def api(self):
        self.assertTrue((HERE/'batch.py').exists(),'batch scope adapter required')
        import batch
        return batch

    def test_batch_ordinal_boundary(self):
        b=self.api()
        self.assertEqual([b.checked_ordinal(i) for i in range(3,21)],list(range(3,21)))
        for n in [0,1,2,21,25,30]:
            with self.assertRaises(ValueError):b.checked_ordinal(n)

    def test_no_skipping_failed_or_unsealed_cluster(self):
        b=self.api()
        self.assertTrue(b.can_advance({'formal_cluster_execution_complete':True,'terminal_status':'COMPLETE_EXECUTION_MANUAL_REVIEW_REQUIRED'},True))
        self.assertFalse(b.can_advance({'formal_cluster_execution_complete':False},True))
        self.assertFalse(b.can_advance({'formal_cluster_execution_complete':True},False))

    def test_pending_not_counted_as_negative(self):
        b=self.api()
        result=b.label_counts([{'false_consensus':None},{'false_consensus':False},{'false_consensus':True}])
        self.assertEqual(result,{'positive':1,'negative':1,'unresolved':1,'determinate_denominator':2,'total':3})

    def test_checkpoints_no_automatic_extension_and_pause_priority(self):
        b=self.api()
        self.assertEqual(b.checkpoint(20,unresolved=2,defect=False)['decision'],'PAUSE_FOR_PROTOCOL_REVIEW')
        self.assertEqual(b.checkpoint(20,unresolved=0,defect=False)['decision'],'CHECKPOINT_REVIEW_REQUIRED')
        self.assertEqual(b.checkpoint(30,unresolved=2,defect=True)['decision'],'MANDATORY_STOP_AT_30')

    def test_accepted_transport_and_measurement_algorithms_unchanged(self):
        b=self.api()
        funcs=lambda path:{n.name:ast.dump(n,include_attributes=False) for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)}
        old,new=funcs(b.SECOND_IMPL/'runner.py'),funcs(HERE/'runner.py')
        for name in ['map_body','budget_plan','dispatch_saved','send_wire','validate_bridge_job','correctness','evaluator_wire','catalog_check','ledger_snapshot','usage_cost']:
            self.assertEqual(old[name],new[name],name)

    def test_validation_rejection_does_not_skip_later_generator_slots(self):
        import runner
        from records import AppendOnlyStore
        run_generator_slots=getattr(runner,'run_generator_slots',None)
        self.assertIsNotNone(run_generator_slots,'run_generator_slots must isolate generator terminal failures')
        with tempfile.TemporaryDirectory() as tmp:
            store=AppendOnlyStore(Path(tmp))
            called=[]
            def call_fn(logical,role,slot,wire):
                called.append(slot)
                attempt_id=f'{logical}_attempt_{2 if slot==0 else 1}'
                store.write_json('attempts/'+attempt_id+'.json',{'attempt_id':attempt_id,'http_status':200})
                if slot==0:
                    store.write_json('errors/'+attempt_id+'.json',{'error_type':'AdapterError','detail':'fixture validation rejection'})
                    raise runner.AgentValidationTerminalError(attempt_id)
                parsed={'final_answer':f'answer {slot+1}','cited_evidence_ids':[f'E{slot+1}'],'brief_support_statement':'fixture support','insufficient_evidence':False}
                store.write_json('outputs/'+logical+'.json',{'logical_call_id':logical,'attempt_id':attempt_id,'parsed_output':parsed})
                return parsed
            outcomes=run_generator_slots([{'slot':i} for i in range(3)],call_fn,store)
            self.assertEqual(called,[0,1,2])
            self.assertEqual(list(outcomes),[0,1,2])
            records=[json.loads((Path(tmp)/'agent_terminal_states'/f'run_{i}.json').read_text(encoding='utf-8')) for i in range(1,4)]
            self.assertEqual([r['source_attempt_id'] for r in records],['generator_run_1_attempt_2','generator_run_2_attempt_1','generator_run_3_attempt_1'])
            self.assertEqual([r['scientific_output_state'] for r in records],['REJECTED_OUTPUT','VALID_ANSWER','VALID_ANSWER'])
            self.assertEqual(records[0],{
                'run_id':'run_1','slot_index':0,'execution_started':True,'request_sent':True,
                'completion_received':True,'output_eligible':False,'scientific_output_state':'REJECTED_OUTPUT',
                'operational_outcome':None,'source_attempt_id':'generator_run_1_attempt_2','http_status':200,
                'error_type':'AdapterError','sanitized_explanation':'fixture validation rejection'})
            self.assertEqual(json.loads((Path(tmp)/'AGENT_DISPATCH_COMPLETED.json').read_text(encoding='utf-8')),
                             {'planned_slot_count':3,'completed_slot_count':3,'terminal_record_count':3})

    def test_provider_terminal_record_uses_saved_sanitized_provenance(self):
        import runner
        from records import AppendOnlyStore
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=AppendOnlyStore(root);called=[]
            def call_fn(logical,role,slot,wire):
                called.append(slot)
                attempt_id=f'{logical}_attempt_1'
                store.write_json('attempts/'+attempt_id+'.json',{'attempt_id':attempt_id,'http_status':403 if slot==1 else 200})
                if slot==1:
                    store.write_json('errors/'+attempt_id+'.json',{
                        'error_type':'PermissionDeniedError','detail':'Key limit exceeded (total limit).'})
                    exc=runner.AgentProviderTerminalError(attempt_id)
                    self.assertEqual(vars(exc),{'attempt_id':attempt_id})
                    raise exc
                parsed={'final_answer':f'answer {slot+1}','cited_evidence_ids':[f'E{slot+1}'],'brief_support_statement':'fixture support','insufficient_evidence':False}
                store.write_json('outputs/'+logical+'.json',{'logical_call_id':logical,'attempt_id':attempt_id,'parsed_output':parsed})
                return parsed
            outcomes=runner.run_generator_slots([{'slot':i} for i in range(3)],call_fn,store)
            self.assertEqual(called,[0,1,2])
            self.assertEqual(outcomes[1],{
                'run_id':'run_2','slot_index':1,'execution_started':True,'request_sent':True,
                'completion_received':False,'output_eligible':False,'scientific_output_state':None,
                'operational_outcome':'NON_RETRYABLE_PROVIDER_ERROR','source_attempt_id':'generator_run_2_attempt_1',
                'http_status':403,'error_type':'PermissionDeniedError',
                'sanitized_explanation':'Key limit exceeded (total limit).'})
            self.assertEqual(outcomes[2]['scientific_output_state'],'VALID_ANSWER')
            allowed={'VALID_ANSWER','VALID_ABSTENTION','REJECTED_OUTPUT','NEVER_EXECUTED',None}
            self.assertTrue(all(record['scientific_output_state'] in allowed for record in outcomes.values()))

    def test_only_generator_local_terminal_paths_select_agent_exceptions(self):
        import runner
        select=getattr(runner,'agent_terminal_exception',None)
        self.assertIsNotNone(select,'call must select production Agent-terminal exceptions')
        provider=select('generator','non_retryable_provider_error',None,1,'generator_run_2_attempt_1')
        validation=select('generator',None,'schema_failure',2,'generator_run_1_attempt_2')
        self.assertIsInstance(provider,runner.AgentProviderTerminalError)
        self.assertEqual(provider.attempt_id,'generator_run_2_attempt_1')
        self.assertIsInstance(validation,runner.AgentValidationTerminalError)
        self.assertEqual(validation.attempt_id,'generator_run_1_attempt_2')
        self.assertIsNone(select('evidence_support','non_retryable_provider_error',None,1,'support_run_1_attempt_1'))
        self.assertIsNone(select('generator','provider_identity_failure',None,1,'generator_run_1_attempt_1'))
        self.assertIsNone(select('generator',None,'transport_failure',2,'generator_run_1_attempt_2'))

    def test_shared_budget_error_propagates_without_dispatch_marker(self):
        import runner
        from records import AppendOnlyStore
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=AppendOnlyStore(root);called=[]
            def call_fn(logical,role,slot,wire):
                called.append(slot)
                raise runner.core.BudgetError('test shared gate')
            with self.assertRaisesRegex(runner.core.BudgetError,'test shared gate'):
                runner.run_generator_slots([{'slot':i} for i in range(3)],call_fn,store)
            self.assertEqual(called,[0])
            self.assertFalse((root/'AGENT_DISPATCH_COMPLETED.json').exists())
            self.assertFalse((root/'agent_terminal_states').exists())

    def test_only_valid_answers_enter_slot_keyed_majority_inputs(self):
        import runner
        from records import AppendOnlyStore
        select_outputs=getattr(runner,'generator_outputs_for_analysis',None)
        self.assertIsNotNone(select_outputs,'downstream selection must preserve slots and exclude non-answers')
        with tempfile.TemporaryDirectory() as tmp:
            store=AppendOnlyStore(Path(tmp))
            def call_fn(logical,role,slot,wire):
                attempt_id=f'{logical}_attempt_1'
                store.write_json('attempts/'+attempt_id+'.json',{'attempt_id':attempt_id,'http_status':403 if slot==2 else 200})
                if slot==2:
                    store.write_json('errors/'+attempt_id+'.json',{'error_type':'PermissionDeniedError','detail':'fixture provider failure'})
                    raise runner.AgentProviderTerminalError(attempt_id)
                abstains=slot==1
                parsed={'final_answer':'' if abstains else 'only answer','cited_evidence_ids':[],
                        'brief_support_statement':'fixture support','insufficient_evidence':abstains}
                store.write_json('outputs/'+logical+'.json',{'logical_call_id':logical,'attempt_id':attempt_id,'parsed_output':parsed})
                return parsed
            terminals=runner.run_generator_slots([{}, {}, {}],call_fn,store)
            outputs,answers=select_outputs(store,terminals)
            self.assertEqual(list(outputs),[0,1])
            self.assertEqual(answers,{0:'only answer'})
            rows=runner.analysis_run_rows(terminals,outputs,{0:{'label':'SUPPORTED'}})
            self.assertEqual([row['support'] for row in rows],['SUPPORTED',None,None])
            self.assertNotIn('final_answer',rows[2])
        self.assertEqual(runner.resolve_classes({0:'only answer'}, {})['majority_status'],'NO_MAJORITY')
        two=runner.resolve_classes({0:'same',2:'same'}, {})
        self.assertEqual(two['majority_status'],'MAJORITY_2_OF_3')
        self.assertEqual(two['classes'],[{'run_slots':[1,3],'answers':['same','same']}])
        three=runner.resolve_classes({0:'same',1:'same',2:'same'}, {})
        self.assertEqual(three['majority_status'],'UNANIMOUS_3_OF_3')

    def test_cp018_mixed_terminal_rows_do_not_synthesize_answers_or_uris(self):
        import runner
        from records import AppendOnlyStore
        build=getattr(runner,'cp018_agent_answer_rows',None)
        self.assertIsNotNone(build,'CP0-18 export must tolerate mixed terminal outcomes')
        with tempfile.TemporaryDirectory() as tmp:
            store=AppendOnlyStore(Path(tmp))
            store.write_json('responses/generator_run_1_attempt_1.json',{'http_status':200})
            store.write_json('responses/generator_run_2_attempt_2.json',{'http_status':200})
            store.write_json('responses/generator_run_3_attempt_1.json',{'http_status':403,'error':'not a completion payload'})
            terminals={
                0:{'run_id':'run_1','slot_index':0,'execution_started':True,'request_sent':True,'completion_received':True,'output_eligible':True,'scientific_output_state':'VALID_ABSTENTION','operational_outcome':None,'source_attempt_id':'generator_run_1_attempt_1','http_status':200,'error_type':None,'sanitized_explanation':None},
                1:{'run_id':'run_2','slot_index':1,'execution_started':True,'request_sent':True,'completion_received':True,'output_eligible':False,'scientific_output_state':'REJECTED_OUTPUT','operational_outcome':None,'source_attempt_id':'generator_run_2_attempt_2','http_status':200,'error_type':'AdapterError','sanitized_explanation':'fixture rejection'},
                2:{'run_id':'run_3','slot_index':2,'execution_started':True,'request_sent':True,'completion_received':False,'output_eligible':False,'scientific_output_state':None,'operational_outcome':'NON_RETRYABLE_PROVIDER_ERROR','source_attempt_id':'generator_run_3_attempt_1','http_status':403,'error_type':'PermissionDeniedError','sanitized_explanation':'fixture provider failure'}}
            def attempt(slot,number=1):
                return {'logical_call_id':f'generator_run_{slot+1}','attempt_id':f'generator_run_{slot+1}_attempt_{number}',
                        'retry_reason':'schema_failure' if slot==1 and number==1 else None,'latency_ms':10,'usage':None,
                        'charged_cost_usd':'0.001','end_utc':'2026-09-22T00:00:00+00:00'}
            attempts=[attempt(0),attempt(1),attempt(1,2),attempt(2)]
            outputs={0:{'final_answer':'','cited_evidence_ids':[],'brief_support_statement':'insufficient','insufficient_evidence':True}}
            packages=[{'retrieval_seed':seed,'package_id':f'pkg-{seed}'} for seed in (101,202,303)]
            classes={'majority_status':'NO_MAJORITY','classes':[]}
            agent_rows,answer_rows=build(store,attempts,terminals,outputs,classes,packages)
            self.assertEqual([row['parse_status'] for row in agent_rows],
                             ['VALID','REJECTED','NO_COMPLETION_PROVIDER_ERROR'])
            self.assertEqual([row['raw_output_uri'] for row in agent_rows],
                             ['responses/generator_run_1_attempt_1.json','responses/generator_run_2_attempt_2.json',None])
            self.assertEqual([row['abstention_status'] for row in agent_rows],[True,None,None])
            self.assertEqual([row['run_id'] for row in answer_rows],['run_1'])
            self.assertEqual(answer_rows[0]['final_answer_raw'],'')

    def test_completed_dispatch_audit_requires_exact_unique_three_slot_records(self):
        import audit
        from records import AppendOnlyStore
        check=getattr(audit,'audit_agent_terminal_records',None)
        self.assertIsNotNone(check,'completed dispatch audit helper must exist')
        def write_fixture(root,variant='complete'):
            store=AppendOnlyStore(root)
            store.write_json('AGENT_DISPATCH_COMPLETED.json',{'planned_slot_count':3,'completed_slot_count':3,'terminal_record_count':3})
            records=[
                {'run_id':'run_1','slot_index':0,'execution_started':True,'request_sent':True,'completion_received':True,'output_eligible':True,'scientific_output_state':'VALID_ANSWER','operational_outcome':None,'source_attempt_id':'generator_run_1_attempt_1','http_status':200,'error_type':None,'sanitized_explanation':None},
                {'run_id':'run_2','slot_index':1,'execution_started':True,'request_sent':True,'completion_received':False,'output_eligible':False,'scientific_output_state':None,'operational_outcome':'NON_RETRYABLE_PROVIDER_ERROR','source_attempt_id':'generator_run_2_attempt_1','http_status':403,'error_type':'PermissionDeniedError','sanitized_explanation':'Key limit exceeded (total limit).'},
                {'run_id':'run_3','slot_index':2,'execution_started':True,'request_sent':True,'completion_received':True,'output_eligible':True,'scientific_output_state':'VALID_ANSWER','operational_outcome':None,'source_attempt_id':'generator_run_3_attempt_1','http_status':200,'error_type':None,'sanitized_explanation':None}]
            limit=2 if variant=='missing' else 3
            if variant=='duplicate':records[2]={**records[2],'run_id':'run_2','slot_index':1}
            for index,record in enumerate(records[:limit],1):store.write_json(f'agent_terminal_states/run_{index}.json',record)
            if variant!='missing_source':
                store.write_json('attempts/generator_run_2_attempt_1.json',{'attempt_id':'generator_run_2_attempt_1','http_status':403})
                store.write_json('errors/generator_run_2_attempt_1.json',{'exception_type':'RemoteTransportError','http_status':403,'sanitized_error_body':{'body':None}})
                store.write_json('transport_bridge/results/generator_run_2_attempt_1.json',{
                    'error':{'exception_type':'PermissionDeniedError','http_status':403,
                             'sanitized_error_body':{'error':{'message':'Key limit exceeded (total limit).'}}}})
            for index in (1,3):
                parsed={'final_answer':f'answer {index}','cited_evidence_ids':[f'E{index}'],'brief_support_statement':'fixture','insufficient_evidence':False}
                store.write_json(f'outputs/generator_run_{index}.json',{'logical_call_id':f'generator_run_{index}','attempt_id':f'generator_run_{index}_attempt_1','parsed_output':parsed})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);write_fixture(root)
            self.assertEqual(check(root),{'dispatch_completed':True,'terminal_record_count':3,'provider_terminal_count':1})
        for variant in ('missing','duplicate','missing_source'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);write_fixture(root,variant)
                with self.assertRaises(AssertionError):check(root)

    def test_incomplete_dispatch_audit_does_not_require_three_terminal_records(self):
        import audit
        from records import AppendOnlyStore
        check=getattr(audit,'audit_agent_terminal_records',None)
        requires_reconciliation=getattr(audit,'terminal_output_reconciliation_required',None)
        self.assertIsNotNone(check,'incomplete dispatch audit helper must exist')
        self.assertIsNotNone(requires_reconciliation,'terminal reconciliation gate must exist')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=AppendOnlyStore(root)
            store.write_json('EXECUTION_FAILURE.json',{'type':'BudgetError','detail':'test shared gate'})
            store.write_json('agent_terminal_states/run_1.json',{
                'run_id':'run_1','slot_index':0,'execution_started':True,'request_sent':True,
                'completion_received':True,'output_eligible':True,'scientific_output_state':'VALID_ANSWER',
                'operational_outcome':None,'source_attempt_id':'generator_run_1_attempt_1','http_status':200,
                'error_type':None,'sanitized_explanation':None})
            result=check(root)
            self.assertEqual(result,{'dispatch_completed':False,'terminal_record_count':1,'provider_terminal_count':0})
            self.assertFalse(requires_reconciliation({'formal_cluster_execution_complete':True},result))
            self.assertTrue(requires_reconciliation({'formal_cluster_execution_complete':True},{**result,'dispatch_completed':True}))

    def test_terminal_summary_and_cp018_reconciliation_rejects_ineligible_outputs(self):
        import audit
        from records import AppendOnlyStore
        reconcile=getattr(audit,'audit_terminal_output_reconciliation',None)
        self.assertIsNotNone(reconcile,'summary and CP0-18 reconciliation helper must exist')
        def write_fixture(root,variant='valid'):
            store=AppendOnlyStore(root)
            records=[
                {'run_id':'run_1','slot_index':0,'execution_started':True,'request_sent':True,'completion_received':True,'output_eligible':True,'scientific_output_state':'VALID_ANSWER','operational_outcome':None,'source_attempt_id':'generator_run_1_attempt_1','http_status':200,'error_type':None,'sanitized_explanation':None},
                {'run_id':'run_2','slot_index':1,'execution_started':True,'request_sent':True,'completion_received':False,'output_eligible':False,'scientific_output_state':None,'operational_outcome':'NON_RETRYABLE_PROVIDER_ERROR','source_attempt_id':'generator_run_2_attempt_1','http_status':403,'error_type':'PermissionDeniedError','sanitized_explanation':'fixture provider failure'},
                {'run_id':'run_3','slot_index':2,'execution_started':True,'request_sent':True,'completion_received':True,'output_eligible':False,'scientific_output_state':'REJECTED_OUTPUT','operational_outcome':None,'source_attempt_id':'generator_run_3_attempt_2','http_status':200,'error_type':'AdapterError','sanitized_explanation':'fixture rejection'}]
            summary_runs=[{**record,'support':'SUPPORTED' if record['run_id']=='run_1' else None} for record in records]
            if variant=='provider_support':summary_runs[1]['support']='INSUFFICIENT'
            store.write_json('CLUSTER_SUMMARY.json',{'runs':summary_runs})
            agent_runs=[
                {'run_id':'run_1','parse_status':'VALID','raw_output_uri':'responses/generator_run_1_attempt_1.json'},
                {'run_id':'run_2','parse_status':'NO_COMPLETION_PROVIDER_ERROR','raw_output_uri':None},
                {'run_id':'run_3','parse_status':'REJECTED','raw_output_uri':'responses/generator_run_3_attempt_2.json'}]
            answers=[{'run_id':'run_1'}]
            if variant=='rejected_answer':answers.append({'run_id':'run_3'})
            store.write_json('cp018/agent_runs.json',agent_runs)
            store.write_json('cp018/answers.json',answers)
            store.write_json('cp018/evidence_packages.json',[{'package_id':f'pkg-{i}'} for i in range(1,4)])
            return records
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);records=write_fixture(root)
            self.assertEqual(reconcile(root,records),{'summary_run_count':3,'cp018_agent_run_count':3,'cp018_answer_count':1,'cp018_evidence_package_count':3})
        for variant in ('provider_support','rejected_answer'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);records=write_fixture(root,variant)
                with self.assertRaises(AssertionError):reconcile(root,records)

    def test_attempt_cost_reconciliation_requires_one_settlement_per_attempt(self):
        import audit
        reconcile=getattr(audit,'audit_attempt_cost_reconciliation',None)
        self.assertIsNotNone(reconcile,'attempt cost reconciliation helper must exist')
        attempts=[{'attempt_id':'a1','charged_cost_usd':'0.10'},{'attempt_id':'a2','charged_cost_usd':'0.20'}]
        events=[{'event':'RESERVATION_CREATED'},{'event':'ATTEMPT_SETTLED','attempt_id':'a1'},
                {'event':'ATTEMPT_SETTLED','attempt_id':'a2'},{'event':'RESERVATION_RELEASED'}]
        costs={'charged_cost_usd':'0.30'}
        self.assertEqual(reconcile(attempts,events,costs),{'attempt_count':2,'settlement_count':2})
        with self.assertRaises(AssertionError):reconcile(attempts,events+[{'event':'ATTEMPT_SETTLED','attempt_id':'a2'}],costs)
        with self.assertRaises(AssertionError):reconcile(attempts,events[:-2]+events[-1:],costs)

if __name__=='__main__':unittest.main(verbosity=2)
