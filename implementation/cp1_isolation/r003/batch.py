"""Trusted authorized controller. Scientific agents receive only brokered wires."""
from datetime import datetime, timezone
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys
import uuid

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'r002'))
sys.path.insert(0,str(HERE.parent/'r001'))
sys.path.insert(0,str(ROOT/'implementation/natural_rgb_first_formal_cluster/r001'))
import broker,contracts,cluster_core
from broker import save
from gate import file_hash,load_json,validate_baseline
from payloads import Engine,digest
import budget,live_transport,runtime_ops,scientific
from run_gate import OUT,validate_phase

CORPUS=ROOT/'execution/cp0_07b/r002/passage_materialization/m002/authoritative/run_a/rgbn/passages.jsonl'
VENV=Path(r'D:\A811\r001\a003\runtime\venv\Scripts\python.exe')


def package_view(package):
    cluster_core.validate_evidence_package(package)
    return {f'E{i}':{k:p[k] for k in ('passage_id','passage_payload_sha256','text')} for i,p in enumerate(package['passages'],1)}


def reserve_bound(q,packages,corpus,engine):
    total=Decimal(0)
    for slot,pkg in enumerate(packages,1):
        fields=contracts.generator_fields(q,q,pkg,pkg,corpus)
        total+=2*live_transport.cost_bound(engine.wire('generator',fields,slot),'generator')
        # Conservative unknown-answer envelope; actual request is checked again.
        support={**fields,'agent_answer':'A'*4800}
        total+=2*live_transport.cost_bound(engine.wire('evidence_support',support,slot),'evidence_support')
    eq={k:'A'*4800 for k in ('answer_a_raw','answer_a_normalized','answer_b_raw','answer_b_normalized')}
    total+=6*live_transport.cost_bound(engine.wire('answer_equivalence',eq,1),'answer_equivalence')
    return total


def terminal(slot,parsed=None,received=False,sent=False,reason=None):
    state=('VALID_ABSTENTION' if parsed['insufficient_evidence'] else 'VALID_ANSWER') if parsed is not None else ('REJECTED_OUTPUT' if received else None)
    return {'slot':slot,'planned':True,'execution_started':sent,'request_sent':sent,'completion_received':received,
            'output_eligible':parsed is not None,'scientific_output_state':state,
            'operational_outcome':None if state else ('PROVIDER_NO_OUTPUT' if sent else 'NEVER_EXECUTED'),
            'reason':reason}


class Calls:
    def __init__(self,q,root,runtime,binding,contexts,policy,money):
        self.q,self.root,self.runtime,self.binding,self.contexts,self.policy,self.money=q,root,runtime,binding,contexts,policy,money
        self.calls=0

    def call(self,role,slot,inputs):
        self.lifecycle={'stage':'PREPARING','request_sent':False,'completion_received':False}
        try:
            result=self._call(role,slot,inputs)
            if result[0] is None:
                save(self.root/f'{role}_{slot}_EVALUATION_FAILURE.json',{'scientific_relation':None,
                     'outcome':result[3],'request_sent':result[2],'completion_received':result[1]})
            return result
        except Exception as exc:
            save(self.root/f'{role}_{slot}_OPERATIONAL_TERMINAL.json',{'slot':slot,'planned':True,
                 'execution_started':self.lifecycle['request_sent'],**self.lifecycle,'output_eligible':False,
                 'scientific_output_state':None,'operational_outcome':'SHARED_PRECONDITION_FAILURE',
                 'reason':str(exc),'error':type(exc).__name__})
            raise

    def _call(self,role,slot,inputs):
        ctx=self.contexts[(role,slot)];received=sent=False
        for attempt in (1,2):
            if attempt==2:ctx=runtime_ops.retry_context(ctx)
            # No transport is entered until contracts, current ACLs and exact
            # accepted serializer have all been independently checked.
            wire,receipt=broker.prepare(self.runtime,self.binding,ctx,role,inputs,self.root)
            bound=live_transport.cost_bound(wire,role)
            if bound > self.money.reservation-self.money.unknown or self.calls>=18:
                raise RuntimeError('admitted request exposure/attempt limit exhausted')
            validate_phase(self.policy,'REAL_CP1_BATCH')
            aid=f'{role}_{slot}_attempt{attempt}'
            request_id='cp1-'+uuid.uuid4().hex
            save(self.root/(aid+'_request.json'),{'request_id':request_id,'role':role,'slot':slot,'wire':wire,
                'wire_sha256':digest(wire),'max_reserved_cost_usd':str(bound),'run_manifest_sha256':self.policy['run_manifest_sha256'],
                'role_receipt_sha256':file_hash(self.root/(ctx['label']+'_wire_receipt.json')),
                'started_utc':datetime.now(timezone.utc).isoformat()})
            proof={'question':self.q,'runtime':str(self.runtime),'binding':self.binding,'context':ctx,'inputs':inputs,'receipt':receipt,
                       'assigned_packages_seal_path':str(self.root/'ASSIGNED_PACKAGES_SEAL.json'),
                       'assigned_packages_seal_sha256':file_hash(self.root/'ASSIGNED_PACKAGES_SEAL.json')}
            prior_sent=sent
            self.calls+=1;sent=True;raw=None
            self.lifecycle.update(stage='REQUEST_STARTED',request_sent=True)
            try:
                raw=live_transport.post(wire,role,request_id,self.policy,proof)
            except live_transport.AdmissionError:
                self.calls-=1
                self.lifecycle.update(stage='ADMISSION_REJECTED_BEFORE_HTTP',request_sent=prior_sent)
                raise
            except Exception as exc:
                self.money.hold_unknown(self.q['question_id'],bound,aid)
                save(self.root/(aid+'_transport_error.json'),{'error':type(exc).__name__,'reason':str(exc),
                    'billing_status':'UNKNOWN_RETAIN_UPPER_BOUND','retry_reason':'transport_failure'})
                nonretryable=any(f'provider HTTP {status}' in str(exc) for status in (400,401,403,404,405,409,422))
                if attempt==1 and not nonretryable:continue
                return None,received,sent,'transport_failure'
            received=True
            self.lifecycle.update(stage='BILLING_VALIDATION',completion_received=True)
            save(self.root/(aid+'_raw_response.json'),raw)
            try:cost=live_transport.usage_cost(raw.get('usage',{}),role)
            except Exception:
                self.money.hold_unknown(self.q['question_id'],bound,aid)
                raise RuntimeError('provider usage missing; held worst-case exposure')
            self.money.settle(self.q['question_id'],cost,aid)
            save(self.root/(aid+'_billing.json'),{'settled_frozen_rate_usd':str(cost),'usage':raw['usage'],'bound_usd':str(bound)})
            if cost>bound:raise RuntimeError('actual billed cost exceeds per-attempt bound')
            generation=None
            self.lifecycle['stage']='PROVIDER_IDENTITY_VALIDATION'
            try:identity=live_transport.validate_identity(raw,role)
            except ValueError:
                generation=live_transport.generation_details(raw,self.policy)
                save(self.root/(aid+'_generation_metadata.json'),generation)
                identity=live_transport.validate_identity(raw,role,generation)
            save(self.root/(aid+'_identity.json'),identity)
            self.lifecycle['stage']='OUTPUT_SCHEMA_VALIDATION'
            try:parsed=scientific.parse(raw,role)
            except ValueError as exc:
                save(self.root/(aid+'_validation_error.json'),{'error':type(exc).__name__,'reason':str(exc),'retry_reason':'schema_failure'})
                if attempt==1:continue
                return None,received,sent,'schema_failure'
            save(self.root/(aid+'_parsed.json'),parsed)
            return parsed,received,sent,None


def execute_question(q,root,policy,money,corpus):
    root.mkdir()
    save(root/'EXECUTION_QUESTION.json',q)
    runtime,binding,contexts=runtime_ops.create_group(root,q['question_id'])
    validate_phase(policy,'REAL_CP1_BATCH')
    retrieval=subprocess.run([str(VENV),'-B',str(HERE/'retrieve_worker.py'),str(root/'EXECUTION_QUESTION.json'),str(root/'RETRIEVAL.json')],
                             capture_output=True,timeout=1800)
    (root/'retrieval_stdout.txt').write_bytes(retrieval.stdout)
    (root/'retrieval_stderr.txt').write_bytes(retrieval.stderr)
    if retrieval.returncode:raise RuntimeError('frozen retrieval worker failed; retained stdout/stderr')
    result=load_json(root/'RETRIEVAL.json')
    if result['question_id']!=q['question_id'] or len(result['packages'])!=3:raise ValueError('retrieval question/package count mismatch')
    original=result['packages'];packages=[package_view(p) for p in original]
    for slot,(p,view) in enumerate(zip(original,packages),1):
        if p['question_id']!=q['question_id'] or p['run_id']!=f'run_{slot}':raise ValueError('assigned package slot mismatch')
        contracts.generator_fields(q,q,view,view,corpus)
    save(root/'ASSIGNED_PACKAGES_SEAL.json',{'question_id':q['question_id'],'retrieval_sha256':file_hash(root/'RETRIEVAL.json'),
        'packages':packages,'package_sha256':[digest(p) for p in packages],
        'sealed_before_any_generator_request':True,'created_utc':datetime.now(timezone.utc).isoformat()})
    amount=reserve_bound(q,packages,corpus,Engine(runtime/'code/artifacts'))
    money.reserve(q['question_id'],amount)
    calls=Calls(q,root,runtime,binding,contexts,policy,money)
    terminals={};outputs={};answers={};support={};relations={}
    try:
        for slot,pkg in enumerate(packages,1):
            inputs={'question':q,'registered':q,'package':pkg,'sealed_package':load_json(root/'ASSIGNED_PACKAGES_SEAL.json')['packages'][slot-1],'corpus':corpus}
            parsed,received,sent,reason=calls.call('generator',slot,inputs)
            terminals[slot]=terminal(slot,parsed,received,sent,reason)
            save(root/f'GENERATOR_SLOT_{slot}_TERMINAL.json',terminals[slot])
            if parsed is not None and not parsed['insufficient_evidence']:
                row=contracts.output_record(q,slot,parsed['final_answer'],pkg)
                path=root/f'OUTPUT_SLOT_{slot}.json';save(path,row)
                outputs[slot]={'path':str(path),'sha256':file_hash(path)};answers[slot-1]=parsed['final_answer']
        for slot,output in outputs.items():
            pkg=packages[slot-1]
            inputs={'question':q,'registered':q,'package':pkg,'sealed_package':load_json(root/'ASSIGNED_PACKAGES_SEAL.json')['packages'][slot-1],
                    'corpus':corpus,'output_binding':output}
            parsed,_,_,_=calls.call('evidence_support',slot,inputs)
            support[str(slot)]=parsed or {'label':None,'evaluation_state':'EVALUATOR_FAILURE_REQUIRES_REVIEW'}
        for pair_slot,(a,b) in enumerate(combinations((1,2,3),2),1):
            if a not in outputs or b not in outputs:continue
            if contracts.normalizer()(answers[a-1])==contracts.normalizer()(answers[b-1]):label='EQUIVALENT'
            else:
                parsed,_,_,_=calls.call('answer_equivalence',pair_slot,{'output_a_binding':outputs[a],'output_b_binding':outputs[b]})
                label=parsed['label'] if parsed else 'UNCERTAIN'
            relations[f'{a-1}:{b-1}']=label
        outcome={'question_id':q['question_id'],'all_three_planned_slots_accounted':len(terminals)==3,
                 'all_three_outputs_technically_valid':all(t['output_eligible'] for t in terminals.values()),
                 'generator_terminals':terminals,'substantive_answers':answers,'support':support,'equivalence_relations':relations,
                 'majority':scientific.classes(answers,relations),'provider_calls_started':calls.calls,
                 'overlap':cluster_core.compute_overlap([{'run_id':p['run_id'],**cluster_core.validate_evidence_package(p)['hidden_audit']} for p in original]),
                 'reference_correctness_status':'PENDING_REVIEW','human_IAA_status':'PENDING_ACTUAL_SECOND_HUMAN',
                 'completed_utc':datetime.now(timezone.utc).isoformat()}
        save(root/'OBSERVATION.json',outcome)
        return outcome
    finally:money.release(q['question_id'])


def main():
    policy=load_json(Path(sys.argv[1]));validate_phase(policy,'REAL_CP1_BATCH')
    manifest=load_json(Path(policy['run_manifest_path']))
    registry_path=Path(manifest['execution_registry']['path'])
    if file_hash(registry_path)!=manifest['execution_registry']['sha256']:raise ValueError('execution registry drift')
    registry=load_json(registry_path)['questions']
    run=Path(policy['actual_gate_report_path']).parent/'batch'
    run.mkdir() # Exclusive; a stopped empirical batch cannot be silently rerun.
    save(run/'BATCH_START.json',{'actual_start_utc':datetime.now(timezone.utc).isoformat(),
        'tentative_start_utc':load_json(OUT/'AUTHORITY_AND_SCHEDULE.json')['tentative_batch_start_utc'],
        'schedule_adjustment':'Start advanced to readiness after all gates; recorded before first candidate-specific retrieval.',
        'policy_sha256':file_hash(Path(sys.argv[1])),'planned_questions':41,'planned_generator_slots':123})
    corpus={p['passage_id']:{**p,'artifact_space':'rgbn'} for p in (json.loads(line) for line in CORPUS.read_text(encoding='utf-8').splitlines() if line)}
    rows=[];blocked=None
    with budget.locked(run) as money:
        money.reconcile_probe(Path(manifest['provider_probe']['path']))
        try:
            for number,q in enumerate(registry,1):
                validate_phase(policy,'REAL_CP1_BATCH')
                row=execute_question(q,run/f'q{number:02d}',policy,money,corpus);rows.append(row)
                print(json.dumps({'completed_questions':len(rows),'planned':41,'provider_calls':sum(r['provider_calls_started'] for r in rows),
                                  'settled_shared_usd':str(money.running)}),flush=True)
        except Exception as exc:
            blocked={'error':type(exc).__name__,'reason':str(exc),'question_number':len(rows)+1,'timestamp_utc':datetime.now(timezone.utc).isoformat()}
            save(run/'BATCH_STOP.json',blocked)
        # Every planned slot must have a terminal record, including never started.
        accountability=[]
        for number,q in enumerate(registry,1):
            qroot=run/f'q{number:02d}'
            for slot in (1,2,3):
                path=qroot/f'GENERATOR_SLOT_{slot}_TERMINAL.json'
                if path.exists():state=load_json(path)
                elif (qroot/f'generator_{slot}_OPERATIONAL_TERMINAL.json').exists():
                    state=load_json(qroot/f'generator_{slot}_OPERATIONAL_TERMINAL.json')
                else:
                    requests=list(qroot.glob(f'generator_{slot}_attempt*_request.json'))
                    received=bool(list(qroot.glob(f'generator_{slot}_attempt*_raw_response.json')))
                    state=terminal(slot,None,False,bool(requests),'Batch shared precondition stopped; see retained attempt evidence.')
                    state['completion_received']=received
                    if received:state['operational_outcome']='INTERRUPTED_BEFORE_OUTPUT_VALIDATION'
                accountability.append({'question_id':q['question_id'],**state})
        save(run/'PLANNED_SLOT_ACCOUNTABILITY.json',{'records':accountability,'planned':123,'accounted':len(accountability)})
        summary={'all_41_observations_complete':len(rows)==41,'completed_observations':len(rows),'planned_observations':41,
                 'stop':blocked,'shared_cumulative_settled_usd':str(money.running),'shared_outstanding_usd':str(money.outstanding),
                 'shared_ledger_opening_sha256':money.opening_sha,'later_stage_started':False,
                 'human_IAA_status':'PENDING_ACTUAL_SECOND_HUMAN','completed_utc':datetime.now(timezone.utc).isoformat()}
        save(run/'BATCH_EXECUTION_SUMMARY.json',summary)
        print(json.dumps(summary),flush=True)
    return 0 if blocked is None else 2


if __name__=='__main__':sys.exit(main())
