"""Execute one locked three-question rerun with the tested isolation and v2 contract."""
from __future__ import annotations
import copy
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from itertools import combinations
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
OLD = PROJECT / 'execution/natural_rgb_first_formal_cluster/r001'
from rerun import checked_ordinal
ORDINAL = checked_ordinal(int(os.environ.get('NRGB_CLUSTER_ORDINAL', '17')))
EXEC = PROJECT / 'execution/natural_rgb_three_rerun/r001/clusters' / f'q{ORDINAL:03d}'
OUT = PROJECT / 'output/natural_rgb_three_rerun/r001/clusters' / f'q{ORDINAL:03d}'
R004 = PROJECT / 'implementation/cp0_02_03_a1/openrouter_provider_compatibility/r004/a1_20260903T105934Z_8d2c5a10/after'
sys.path.insert(0, str(PROJECT/'implementation/natural_rgb_first_formal_cluster/r001'))
sys.path.insert(0, str(PROJECT/'implementation/natural_rgb_first_formal_cluster/r002'))
sys.path.insert(0, str(PROJECT/'implementation/natural_rgb_batch_03_20/r001'))
sys.path.insert(0, str(R004))
import cluster_core as core
import abstention_contract_v2 as adapters
from records import AppendOnlyStore, assert_no_secrets
from continuation_gate import deterministic_zip_bytes, inspect_r001_return
import openrouter_a1 as accepted
import run_a1 as accepted_run

_qpath = EXEC/'QUESTION_RECORD_PUBLIC.json'
_locked = json.loads(_qpath.read_text(encoding='utf-8')) if _qpath.exists() else {}
CLUSTER = _locked.get('question_cluster_id', 'UNPREPARED')
QUESTION = _locked.get('question_id', 'UNPREPARED')
LEDGER = OLD/'budget_events.jsonl'
MODELS = {'gpt-4.1-mini-2025-04-14':'openai/gpt-4.1-mini','gpt-4.1-2025-04-14':'openai/gpt-4.1'}
CANON = adapters.CANON
PRICE = CANON/'cp0_19_frozen_price_table_20260812.json'
CLUSTER_ATTEMPT_LIMIT = 18

def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def now(): return datetime.now(timezone.utc).isoformat()
def money(value): return format(value, 'f')

def map_body(body):
    wire=copy.deepcopy(body)
    if wire.get('model') not in MODELS or 'seed' in wire:
        raise ValueError('unapproved model or model seed')
    for key,value in [('n',1),('store',False),('frequency_penalty',0),('presence_penalty',0)]:
        if key in wire and wire[key] != value: raise ValueError('unaccepted parameter: '+key)
        wire.pop(key,None)
    if set(wire)-{'model','messages','max_completion_tokens','temperature','top_p','stream','response_format'}:
        raise ValueError('unexpected request field')
    wire['model']=MODELS[wire['model']]
    wire['max_tokens']=wire.pop('max_completion_tokens')
    wire['stream']=False
    wire['provider']=copy.deepcopy(accepted.ROUTING)
    return wire

def make_client(secret):
    return accepted.create_openrouter_client(secret).with_options(timeout=60)

def local_pair(a,b):
    if not a.strip() or not b.strip(): return 'UNCERTAIN'
    return 'EQUIVALENT' if core.normalize_answer(a)==core.normalize_answer(b) else None

def resolve_classes(answers, relations):
    slots=sorted(answers)
    parent={slot:slot for slot in slots}
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    resolved={}
    for i,j in combinations(slots,2):
        label=local_pair(answers[i],answers[j]) or relations.get(f'{i}:{j}','UNCERTAIN')
        resolved[f'{i}:{j}']=label
        if label=='EQUIVALENT':parent[find(j)]=find(i)
    conflict=any(label=='DIFFERENT' and find(int(pair.split(':')[0]))==find(int(pair.split(':')[1])) for pair,label in resolved.items())
    if conflict or 'UNCERTAIN' in resolved.values():
        return {'majority_status':'UNRESOLVED_EQUIVALENCE','classes':[], 'majority_answer':None,'majority_run_indices':[], 'relations':resolved,'inconsistent_relations':conflict}
    groups={}
    for i in slots:groups.setdefault(find(i),[]).append(i)
    classes=[{'run_slots':[i+1 for i in group], 'answers':[answers[i] for i in group]} for group in groups.values()]
    if not groups:
        return {'majority_status':'NO_MAJORITY','classes':classes,'majority_answer':None,'majority_run_indices':[],'relations':resolved}
    majority=max(groups.values(),key=len)
    size=len(majority)
    status='NO_MAJORITY' if len(slots)<2 or size==1 else 'MAJORITY_2_OF_3' if size==2 else 'UNANIMOUS_3_OF_3'
    return {'majority_status':status,'classes':classes,
            'majority_answer':answers[majority[0]] if size>1 else None,'majority_run_indices':majority if size>1 else [],'relations':resolved}

def correctness(majority_answers, reference):
    def flatten(v):
        if isinstance(v,str):return [v]
        if isinstance(v,list):return [a for x in v for a in flatten(x)]
        return []
    aliases={core.normalize_answer(x) for x in flatten(reference)}
    if not majority_answers:return {'status':'NOT_APPLICABLE_NO_RESOLVED_MAJORITY','rule':'no majority'}
    if any(core.normalize_answer(a) in aliases for a in majority_answers if a.strip()):
        return {'status':'CORRECT','rule':'normalized exact match to dataset reference alias; no external adjudication'}
    return {'status':'UNRESOLVED_MANUAL_REVIEW_REQUIRED','rule':'normalized mismatch does not establish semantic incompatibility'}

def parse_output(raw,role):
    choices=raw.get('choices',[])
    if len(choices)!=1 or choices[0].get('finish_reason')!='stop':raise ValueError('incomplete structured choice')
    if role=='generator':return adapters.parse_generator_response(raw)['parsed_output']
    parsed=json.loads(choices[0]['message']['content'])
    labels={'evidence_support':{'SUPPORTED','INSUFFICIENT','CONTRADICTED','UNCERTAIN'},'answer_equivalence':{'EQUIVALENT','DIFFERENT','UNCERTAIN'}}[role]
    if not isinstance(parsed,dict) or set(parsed)!={'label','brief_reason'} or parsed['label'] not in labels or not isinstance(parsed['brief_reason'],str):
        raise ValueError('evaluator schema failure')
    return parsed

def generator_output_record(logical_call_id,attempt_id,parsed_output):
    binding=adapters.contract_binding()
    return {'logical_call_id':logical_call_id,'attempt_id':attempt_id,'parsed_output':parsed_output,
            'abstention_contract_version':binding['contract_version'],
            'abstention_prompt_sha256':binding['prompt_sha256'],
            'abstention_schema_sha256':binding['schema_sha256']}

def usage_cost(usage,role):
    rates=read(PRICE)['rates']['gpt-4.1-mini-2025-04-14' if role=='generator' else 'gpt-4.1-2025-04-14']
    return core.settle_cost(input_tokens=usage['prompt_tokens'],cached_input_tokens=(usage.get('prompt_tokens_details') or {}).get('cached_tokens',0),output_tokens=usage['completion_tokens'],input_rate=Decimal(rates['input_usd_per_1m']),cached_rate=Decimal(rates['cached_input_usd_per_1m']),output_rate=Decimal(rates['output_usd_per_1m']))

def input_bound(wire):
    # UTF-8 bytes bound byte-level text tokens; 2048 additionally covers message/schema framing.
    return len(core.canonical_bytes(wire))+2048

def budget_plan(generators,supports,equivalents):
    calls=[]
    for role,bodies in [('generator',generators),('evidence_support',supports),('answer_equivalence',equivalents)]:
        for i,wire in enumerate(bodies):
            # A 200-token answer has <=800 UTF-8 bytes. Reserve 4800 bytes for worst JSON escaping;
            # equivalence includes two raw and two normalized answers, hence four insertions.
            extra=0 if role=='generator' else 4800 if role=='evidence_support' else 19200
            bound=input_bound(wire)+extra
            rates=(Decimal('.4'),Decimal('1.6')) if role=='generator' else (Decimal('2'),Decimal('8'))
            cost=(bound*rates[0]+wire['max_tokens']*rates[1])/1000000
            calls.append({'role':role,'slot':i,'attempt_limit':2,'input_token_upper_bound':bound,'output_token_upper_bound':wire['max_tokens'],'attempt_cost_upper_bound_usd':money(cost)})
    total=sum(Decimal(c['attempt_cost_upper_bound_usd'])*2 for c in calls)
    return {'calls':calls,'reservation_usd':money(total),'logical_call_count_range':[6,9],'attempt_limit':18,'bound_basis':'UTF8 wire bytes + 2048 framing + max 200-token answer escaped insertion envelopes'}

def dispatch_saved(store,attempt_id,wire,controls,send):
    if any(not controls.get(k) for k in ['authorization_id','reservation_id','manifest_id']):raise ValueError('missing control binding')
    fields={'wire_body':wire,'controls':controls,'base_url':accepted.OPENROUTER_BASE_URL,'endpoint':'POST /chat/completions','headers':{**accepted.METADATA_HEADERS,'X-Client-Request-Id':attempt_id}}
    request={**fields,'request_plan_id':core.canonical_sha256(fields),'wire_body_sha256':core.canonical_sha256(wire)}
    path=store.write_json('requests/'+attempt_id+'.json',request)
    if read(path)!=request:raise ValueError('request persistence mismatch')
    store.append_jsonl('attempt_events.jsonl',{'event':'DISPATCH_STARTED','attempt_id':attempt_id,'request_plan_id':request['request_plan_id'],'timestamp_utc':now()})
    return send(copy.deepcopy(wire))

def send_wire(wire,attempt_id):
    secret=os.environ['OPENROUTER_API_KEY']
    client=make_client(secret)
    body=copy.deepcopy(wire)
    provider=body.pop('provider')
    try:
        raw=client.chat.completions.with_raw_response.create(**body,extra_body={'provider':provider},extra_headers={**accepted.METADATA_HEADERS,'X-Client-Request-Id':attempt_id})
        # r004 uses the actual HTTP response JSON, retaining OpenRouter extension metadata.
        data=raw.http_response.json()
        return {'http_status':raw.status_code,'server_request_id':raw.headers.get('x-request-id'),'raw_response':data}
    finally:client.close()

def validate_bridge_job(root,job):
    aid=job['attempt_id']
    if not re.fullmatch(r'(generator_run_[123]|support_run_[123]|equivalence_[123]_[123])_attempt_[12]',aid):raise ValueError('invalid bridge attempt ID')
    request=read(root/'requests'/f'{aid}.json')
    auth=read(root/'AUTHORIZATION_RECEIPT.json');admission=read(root/'BUDGET_ADMISSION.json')
    if admission['decision']!='ADMITTED' or request['controls']['authorization_id']!=auth['authorization_id'] or request['controls']['reservation_id']!=admission['reservation_id']:raise ValueError('bridge admission/control mismatch')
    wire=request['wire_body']
    if core.canonical_sha256(wire)!=job['wire_sha256']:raise ValueError('bridge request hash mismatch')
    if wire['model'] not in MODELS.values() or wire.get('provider')!=accepted.ROUTING or 'seed' in wire or wire['max_tokens'] not in (128,200):raise ValueError('bridge transport outside accepted scope')
    return wire

class RemoteTransportError(RuntimeError):
    def __init__(self,error):
        super().__init__('file transport worker: '+error.get('error_type','provider failure'))
        self.status_code=error.get('http_status')

class AgentValidationTerminalError(RuntimeError):
    def __init__(self,attempt_id):
        super().__init__('agent validation terminal failure')
        self.attempt_id=attempt_id

class AgentProviderTerminalError(RuntimeError):
    def __init__(self,attempt_id):
        super().__init__('agent provider terminal failure')
        self.attempt_id=attempt_id

def agent_terminal_exception(role,terminal_error,retry_reason,attempt_no,attempt_id):
    if role!='generator':return None
    if terminal_error=='non_retryable_provider_error':return AgentProviderTerminalError(attempt_id)
    if attempt_no==2 and retry_reason=='schema_failure':return AgentValidationTerminalError(attempt_id)
    return None

def _saved_attempt(store,attempt_id):
    attempt=read(store.root/'attempts'/f'{attempt_id}.json')
    if attempt.get('attempt_id')!=attempt_id:raise ValueError('terminal source attempt mismatch')
    return attempt

def _saved_validation_error(store,attempt_id):
    error=read(store.root/'errors'/f'{attempt_id}.json')
    return error.get('error_type') or error.get('exception_type'), error.get('detail')

def _sanitized_error_fields(source):
    error_type=source.get('error_type') or source.get('exception_type') or source.get('openrouter_error_type')
    explanation=source.get('sanitized_explanation') or source.get('detail') or source.get('message')
    body=source.get('sanitized_error_body')
    if not explanation and isinstance(body,dict):
        nested=body.get('error')
        if isinstance(nested,dict):explanation=nested.get('message') or nested.get('detail')
        explanation=explanation or body.get('message') or (body.get('body') if isinstance(body.get('body'),str) else None)
    return error_type,explanation if isinstance(explanation,str) and explanation.strip() else None

def _saved_provider_error(store,attempt_id,http_status):
    sources=[]
    transport=store.root/'transport_bridge'/'results'/f'{attempt_id}.json'
    if transport.exists():
        result=read(transport)
        if isinstance(result.get('error'),dict):sources.append(result['error'])
    error_path=store.root/'errors'/f'{attempt_id}.json'
    if error_path.exists():sources.append(read(error_path))
    error_type=None;explanation=None
    for source in sources:
        source_type,source_explanation=_sanitized_error_fields(source)
        error_type=error_type or source_type
        explanation=explanation or source_explanation
    if not explanation:explanation=f'Provider returned HTTP {http_status if http_status is not None else "unknown"}; no additional sanitized detail available.'
    return error_type,explanation

def run_generator_slots(wires,call_fn,store):
    if len(wires)!=3:raise ValueError('generator dispatch requires exactly three planned slots')
    outcomes={}
    for slot,wire in enumerate(wires):
        logical=f'generator_run_{slot+1}'
        try:
            parsed=call_fn(logical,'generator',slot,wire)
            output=read(store.root/'outputs'/f'{logical}.json')
            attempt_id=output['attempt_id']
            attempt=_saved_attempt(store,attempt_id)
            state='VALID_ABSTENTION' if parsed['insufficient_evidence'] else 'VALID_ANSWER'
            record={'run_id':f'run_{slot+1}','slot_index':slot,'execution_started':True,'request_sent':True,
                    'completion_received':True,'output_eligible':True,'scientific_output_state':state,
                    'operational_outcome':None,'source_attempt_id':attempt_id,'http_status':attempt.get('http_status'),
                    'error_type':None,'sanitized_explanation':None}
        except AgentValidationTerminalError as exc:
            attempt=_saved_attempt(store,exc.attempt_id)
            error_type,explanation=_saved_validation_error(store,exc.attempt_id)
            record={'run_id':f'run_{slot+1}','slot_index':slot,'execution_started':True,'request_sent':True,
                    'completion_received':True,'output_eligible':False,'scientific_output_state':'REJECTED_OUTPUT',
                    'operational_outcome':None,'source_attempt_id':exc.attempt_id,'http_status':attempt.get('http_status'),
                    'error_type':error_type,'sanitized_explanation':explanation or 'Generator output rejected; no additional sanitized detail available.'}
        except AgentProviderTerminalError as exc:
            attempt=_saved_attempt(store,exc.attempt_id)
            http_status=attempt.get('http_status')
            error_type,explanation=_saved_provider_error(store,exc.attempt_id,http_status)
            record={'run_id':f'run_{slot+1}','slot_index':slot,'execution_started':True,'request_sent':True,
                    'completion_received':False,'output_eligible':False,'scientific_output_state':None,
                    'operational_outcome':'NON_RETRYABLE_PROVIDER_ERROR','source_attempt_id':exc.attempt_id,
                    'http_status':http_status,'error_type':error_type,'sanitized_explanation':explanation}
        store.write_json(f'agent_terminal_states/run_{slot+1}.json',record)
        outcomes[slot]=record
    store.write_json('AGENT_DISPATCH_COMPLETED.json',{'planned_slot_count':3,'completed_slot_count':3,'terminal_record_count':3})
    return outcomes

def generator_outputs_for_analysis(store,terminals):
    outputs={};answers={}
    for slot,terminal in sorted(terminals.items()):
        if not terminal['output_eligible']:continue
        if terminal['scientific_output_state'] not in {'VALID_ANSWER','VALID_ABSTENTION'}:raise ValueError('eligible output has invalid scientific state')
        saved=read(store.root/'outputs'/f'generator_run_{slot+1}.json')
        if saved.get('attempt_id')!=terminal['source_attempt_id']:raise ValueError('terminal/output attempt mismatch')
        parsed=saved['parsed_output']
        expected='VALID_ABSTENTION' if parsed['insufficient_evidence'] else 'VALID_ANSWER'
        if terminal['scientific_output_state']!=expected:raise ValueError('terminal/output scientific state mismatch')
        outputs[slot]=parsed
        if expected=='VALID_ANSWER':answers[slot]=parsed['final_answer']
    return outputs,answers

def analysis_run_rows(terminals,outputs,supports):
    rows=[]
    for slot in range(3):
        row={**terminals[slot],**outputs.get(slot,{})}
        row['support']=supports.get(slot,{}).get('label')
        rows.append(row)
    return rows

def bridge_exchange(name,job):
    store=AppendOnlyStore(EXEC/'transport_bridge')
    store.write_json('jobs/'+name+'.json',job)
    result_path=store.root/'results'/f'{name}.json'
    deadline=time.monotonic()+150
    while not result_path.exists():
        if time.monotonic()>deadline:raise TimeoutError('file transport response timeout; dispatch status retained in worker checkpoint')
        time.sleep(.2)
    result=read(result_path)
    if 'error' in result:raise RemoteTransportError(result['error'])
    return result['result']

def transport_wire(wire,attempt_id):
    if (EXEC/'USE_FILE_TRANSPORT.json').exists():
        return bridge_exchange(attempt_id,{'kind':'completion','attempt_id':attempt_id,'wire_sha256':core.canonical_sha256(wire)})
    return send_wire(wire,attempt_id)

def validate_identity(raw,wire):
    slug=next(k for k,v in MODELS.items() if v==wire['model'])
    return accepted.validate_provider_identity(requested_model=wire['model'],required_canonical_slug='openai/'+slug,response_model=raw.get('model'),openrouter_metadata=accepted_run.merged_metadata(raw,None))

def ledger_snapshot(handle):
    handle.seek(0); data=handle.read()
    records=[json.loads(line) for line in data.splitlines() if line.strip()]
    opening=None
    for rec in records:
        for key in ['post_event_cumulative_settled_usd','cumulative_settled_usd','cumulative_pilot_cost_after_usd']:
            if key in rec:opening=Decimal(str(rec[key]));break
    if opening is None:raise ValueError('missing ledger cumulative')
    active={}
    for rec in records:
        event=rec.get('event',rec.get('event_type'))
        if event=='RESERVATION_CREATED':active[rec['reservation_id']]=Decimal(str(rec['amount_usd']))
        if event=='RESERVATION_RELEASED':active.pop(rec['reservation_id'],None)
    return data,opening,sum(active.values(),Decimal(0))

def append_ledger(handle,event):
    assert_no_secrets(event)
    handle.seek(0,2);handle.write(core.canonical_bytes(event)+b'\n');handle.flush();os.fsync(handle.fileno())

def ledger_event(event,amount,running,outstanding,**fields):
    result={'event':event,'event_type':event,'timestamp_utc':now(),'event_timestamp':now(), 'logical_scope_id':'natural_rgb_three_rerun_r001_q'+str(ORDINAL),
      'question_cluster_id_optional':CLUSTER,'price_table_sha256':digest(PRICE),'amount_usd':money(amount),
      'proposed_or_settled_amount_usd':money(amount),'prior_cumulative_settled_usd':money(running),
      'post_event_cumulative_settled_usd':money(running+amount if event=='ATTEMPT_SETTLED' else running),
      'outstanding_reserved_upper_bound_usd':money(outstanding),'hard_ceiling_usd':'20.00','decision':'RECORDED',
      'reason':event,'supersedes_event_id_optional':None,**fields}
    result['event_id']=core.canonical_sha256(result);result['budget_event_id']=result['event_id']
    return result

def evaluator_wire(role,**fields):
    core.build_evaluator_input(role,**fields)
    if role=='evidence_support': fields={'question':fields['question'],'agent_answer':fields['answer'],**fields['evidence']}
    return map_body(adapters.build_evaluator_body(role,**fields))

def catalog_check(store):
    catalog=bridge_exchange('catalog',{'kind':'catalog'}) if (EXEC/'USE_FILE_TRANSPORT.json').exists() else accepted_run.http_json(accepted.OPENROUTER_BASE_URL+'/models')
    identity=accepted.validate_catalog(catalog)
    selected=[m for m in catalog['data'] if m.get('id') in MODELS.values()]
    for m in selected:
        rate=read(PRICE)['rates'][next(k for k,v in MODELS.items() if v==m['id'])]
        for k,r in [('prompt','input_usd_per_1m'),('completion','output_usd_per_1m')]:
            if Decimal(str(m['pricing'][k]))!=Decimal(rate[r])/1000000:raise ValueError('current catalog price differs from frozen price')
    store.write_json('CURRENT_PROVIDER_CATALOG.json',{'timestamp_utc':now(),'source':accepted.OPENROUTER_BASE_URL+'/models','models':selected,'identity':identity,'frozen_rates_match':True})

def execute():
    from rerun import validate_execution_binding
    validate_execution_binding(ORDINAL)
    store=AppendOnlyStore(EXEC)
    if (EXEC/'EXECUTION_STATUS.json').exists():raise ValueError('already terminal; do not execute again')
    if (EXEC/'attempt_events.jsonl').exists() or (EXEC/'BUDGET_ADMISSION.json').exists():raise ValueError('existing dispatch checkpoint requires explicit recovery; never repeat blindly')
    adapters.validate_contract_binding(read(EXEC/'ABSTENTION_CONTRACT_BINDING.json'))
    tests=read(EXEC/('TEST_RESULTS_BRIDGE.json' if (EXEC/'TEST_RESULTS_BRIDGE.json').exists() else 'TEST_RESULTS.json'))
    if not tests['passed']:raise ValueError('targeted tests did not pass')
    for name,expected in tests['implementation_sha256'].items():
        if digest(HERE/name)!=expected:raise ValueError('implementation changed after tests')
    for item in read(EXEC/'SOURCE_BINDING.json')['files']:
        if digest(Path(item['path']))!=item['sha256']:raise ValueError('source changed since binding')
    if not os.environ.get('OPENROUTER_API_KEY'):raise ValueError('credential missing')
    catalog_check(store)
    plan=read(EXEC/'CALL_PLAN.json');auth=read(EXEC/'AUTHORIZATION_RECEIPT.json')
    attempts=[]; outputs={};failure=None
    with accepted_run.locked_ledger(LEDGER) as handle:
        prefix,opening,outstanding=ledger_snapshot(handle)
        with (EXEC/'LEDGER_PRE_RUN.jsonl').open('xb') as snapshot:
            snapshot.write(prefix)
        reserved=Decimal(plan['reservation_usd']);running=opening;remaining=reserved
        admission=core.whole_cluster_admission(opening,outstanding,reserved)
        store.write_json('BUDGET_ADMISSION.json',{**plan,**admission,'opening_cumulative_usd':money(opening),'other_outstanding_usd':money(outstanding),'ledger_prefix_bytes':len(prefix),'ledger_prefix_sha256':hashlib.sha256(prefix).hexdigest()})
        append_ledger(handle,ledger_event('RESERVATION_CREATED',reserved,running,outstanding+reserved,reservation_id=plan['reservation_id']))
        def call(logical,role,slot,wire):
            nonlocal running,remaining
            envelope=next(c for c in plan['calls'] if c['role']==role and c['slot']==slot)
            if input_bound(wire)>envelope['input_token_upper_bound'] or wire['max_tokens']!=envelope['output_token_upper_bound']:raise ValueError('actual request exceeds admitted envelope')
            for attempt_no in (1,2):
                if len(attempts)>=18:raise ValueError('cluster attempt ceiling')
                bound=Decimal(envelope['attempt_cost_upper_bound_usd'])
                if remaining<bound or running+outstanding+remaining>Decimal(20):raise ValueError('dispatch budget guard')
                aid=f'{logical}_attempt_{attempt_no}'
                controls={'authorization_id':auth['authorization_id'],'reservation_id':plan['reservation_id'],'manifest_id':digest(EXEC/'SELECTION_MANIFEST.json'),'cluster_id':CLUSTER,'question_id':QUESTION,'logical_call_id':logical,'role':role,'slot':slot,'package_id':read(EXEC/f'evidence_packages/run_{slot+1}.json')['package_id'] if role!='answer_equivalence' else None}
                start=now();tick=time.monotonic_ns();response=None;error=None;parsed=None;identity=None;retry_reason=None;terminal_error=None
                try:
                    response=dispatch_saved(store,aid,wire,controls,lambda body:transport_wire(body,aid))
                except Exception as exc:
                    error=accepted_run.sanitize_exception(exc,secret=os.environ['OPENROUTER_API_KEY'])
                    code=accepted_run.status_code(exc)
                    if code is None or code in accepted_run.TRANSIENT:retry_reason='transport_failure'
                    else:terminal_error='non_retryable_provider_error'
                end=now();latency=(time.monotonic_ns()-tick)//1000000
                raw=response.get('raw_response') if response else None
                if raw is not None:
                    store.write_json('responses/'+aid+'.json',response)
                    try:identity=validate_identity(raw,wire)
                    except Exception as exc:terminal_error='provider_identity_failure';error={'error_type':type(exc).__name__,'detail':str(exc)}
                    if terminal_error is None:
                        try:parsed=parse_output(raw,role)
                        except (ValueError,TypeError,KeyError,adapters.AdapterError) as exc:retry_reason='schema_failure';error={'error_type':type(exc).__name__,'detail':str(exc)}
                if error:store.write_json('errors/'+aid+'.json',error)
                usage=raw.get('usage') if raw else None
                exact=None
                if usage:
                    try:exact=usage_cost(usage,role)
                    except (ValueError,KeyError,TypeError):terminal_error='invalid_usage'
                reported=Decimal(str(usage['cost'])) if usage and usage.get('cost') is not None else None
                cost=max(exact,reported) if exact is not None and reported is not None else reported if reported is not None else bound
                billing='CONFIRMED_BILLED' if reported is not None else 'CONSERVATIVE_UNVERIFIED'
                if cost<0 or not cost.is_finite():raise ValueError('invalid provider cost')
                event=ledger_event('ATTEMPT_SETTLED',cost,running,max(Decimal(0),remaining-cost)+outstanding,reservation_id=plan['reservation_id'],logical_request_id_optional=logical,attempt_no_optional=attempt_no,attempt_id=aid,billing_status=billing,role=role)
                remaining-=cost;running+=cost
                contract_metadata=({'abstention_contract_version':adapters.CONTRACT_VERSION,
                                    'abstention_prompt_sha256':adapters.contract_binding()['prompt_sha256'],
                                    'abstention_schema_sha256':adapters.contract_binding()['schema_sha256']} if role=='generator' else {})
                record={'attempt_id':aid,'logical_call_id':logical,'attempt_no':attempt_no,'role':role,'slot':slot,'start_utc':start,'end_utc':end,'latency_ms':latency,'http_status':response['http_status'] if response else error.get('http_status'), 'provider_response_id':raw.get('id') if raw else None,'request_path':'requests/'+aid+'.json','request_sha256':digest(EXEC/'requests'/f'{aid}.json'),'response_sha256':digest(EXEC/'responses'/f'{aid}.json') if raw else None,'usage':usage,'frozen_formula_cost_usd':money(exact) if exact is not None else None,'provider_reported_cost_usd':money(reported) if reported is not None else None,'charged_cost_usd':money(cost),'billing_status':billing,'identity':identity,'retry_reason':retry_reason,'terminal_error':terminal_error,'parsed_output':parsed,'ledger_event_id':event['event_id'],**contract_metadata}
                store.write_json('attempts/'+aid+'.json',record)
                store.write_json('cost_events/'+aid+'.json',event)
                append_ledger(handle,event);attempts.append(record)
                store.append_jsonl('attempt_events.jsonl',{'event':'ATTEMPT_SETTLED','attempt_id':aid,'timestamp_utc':now(),'ledger_event_id':event['event_id']})
                print(json.dumps({'logical_call':logical,'attempt':attempt_no,'parsed':parsed is not None,'cost':money(cost)}),flush=True)
                if cost>bound or running-opening>Decimal(1):raise ValueError('cost anomaly or envelope breached')
                local_terminal=agent_terminal_exception(role,terminal_error,retry_reason,attempt_no,aid)
                if local_terminal is not None:raise local_terminal
                if terminal_error:raise ValueError(terminal_error)
                if parsed is not None:
                    output_record=generator_output_record(logical,aid,parsed) if role=='generator' else {'logical_call_id':logical,'attempt_id':aid,'parsed_output':parsed}
                    store.write_json('outputs/'+logical+'.json',output_record)
                    outputs[logical]=parsed;return parsed
                if attempt_no==2 or not core.retry_allowed(retry_reason,attempt_no,total_attempts=len(attempts)):
                    local_terminal=agent_terminal_exception(role,terminal_error,retry_reason,attempt_no,aid)
                    if local_terminal is not None:raise local_terminal
                    raise ValueError('retry policy exhausted')
                time.sleep(1)
        try:
            wires=read(EXEC/'PREPARED_GENERATOR_WIRES.json')
            terminals=run_generator_slots(wires,call,store)
            generator_outputs,answer_by_slot=generator_outputs_for_analysis(store,terminals)
            q=read(EXEC/'QUESTION_RECORD_PUBLIC.json')['question_text']
            packages=[read(EXEC/f'evidence_packages/run_{i}.json') for i in range(1,4)]
            supports={}
            for i,p in enumerate(packages):
                if i not in answer_by_slot:continue
                wire=evaluator_wire('evidence_support',question=q,answer=answer_by_slot[i],evidence=core.validate_evidence_package(p)['visible_evidence'])
                supports[i]=call(f'support_run_{i+1}','evidence_support',i,wire)
            relations={};pair_slots={(0,1):0,(0,2):1,(1,2):2}
            for i,j in combinations(sorted(answer_by_slot),2):
                relation=local_pair(answer_by_slot[i],answer_by_slot[j])
                if relation is None:
                    wire=evaluator_wire('answer_equivalence',answer_a_raw=answer_by_slot[i],answer_b_raw=answer_by_slot[j],answer_a_normalized=core.normalize_answer(answer_by_slot[i]),answer_b_normalized=core.normalize_answer(answer_by_slot[j]))
                    relation=call(f'equivalence_{i+1}_{j+1}','answer_equivalence',pair_slots[(i,j)],wire)['label']
                relations[f'{i}:{j}']=relation
            analyze(store,terminals,generator_outputs,supports,relations,packages)
        except Exception as exc:
            failure={'type':type(exc).__name__,'detail':str(exc)}
            accepted.assert_secret_free(failure,secret=os.environ['OPENROUTER_API_KEY'])
            store.write_json('EXECUTION_FAILURE.json',failure)
        finally:
            append_ledger(handle,ledger_event('RESERVATION_RELEASED',max(Decimal(0),remaining),running,outstanding,reservation_id=plan['reservation_id'],reason='cluster terminal; unused reserved exposure released'))
            handle.seek(0);closing=handle.read()
            if not closing.startswith(prefix):raise ValueError('historical ledger prefix changed')
            ledger_records=[json.loads(line) for line in closing[len(prefix):].splitlines()]
            store.write_json('LEDGER_APPEND_RECEIPT.json',{'opening_sha256':hashlib.sha256(prefix).hexdigest(),'opening_bytes':len(prefix),'closing_sha256':hashlib.sha256(closing).hexdigest(),'historical_prefix_unchanged':True,'events':ledger_records})
    store.write_json('COST_RECONCILIATION.json',{'provider_attempt_count':len(attempts),'logical_call_count':len({a['logical_call_id'] for a in attempts}),'successful_logical_call_count':len(outputs),'opening_cumulative_usd':money(opening),'charged_cost_usd':money(running-opening),'closing_cumulative_usd':money(running),'all_billing_confirmed':all(a['billing_status']=='CONFIRMED_BILLED' for a in attempts),'input_tokens':sum((a['usage'] or {}).get('prompt_tokens',0) for a in attempts),'output_tokens':sum((a['usage'] or {}).get('completion_tokens',0) for a in attempts),'released_usd':money(max(Decimal(0),remaining)),'unlogged_provider_attempt_count':0,'attempt_cost_event_ledger_counts_match':len(attempts)==sum(e['event']=='ATTEMPT_SETTLED' for e in ledger_records)})
    review=read(EXEC/'MANUAL_REVIEW_ROUTE.json') if (EXEC/'MANUAL_REVIEW_ROUTE.json').exists() else None
    status='INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE' if failure else 'COMPLETE_EXECUTION_MANUAL_REVIEW_REQUIRED' if review['manual_review_required'] else 'COMPLETE_AUTOMATIC_LABELS'
    store.write_json('EXECUTION_STATUS.json',{'terminal_status':status,'question_id':QUESTION,'cluster_id':CLUSTER,'question_selection_count':0,'new_selection_count':0,'selection_repeated':True,'retrieval_repeated':True,'rerun_revision':'three_r001','rerun_scope':'Q17_Q27_Q29_ONLY','empirical_question_cluster_count':0 if failure else 1,'formal_cluster_execution_complete':not failure,'formal_cluster_label_complete':status=='COMPLETE_AUTOMATIC_LABELS','cost_settlement_complete':True,'provider_attempt_count':len(attempts),'inactive_routes_executed':False,'cluster_ordinal':ORDINAL,'fresh_retrieval_package_count':0,'reused_retrieval_package_count':3})
    if not failure: export_cp018(store,attempts)
    store.append_jsonl('CLUSTER_STATE_TRANSITIONS.jsonL',{'state':status,'timestamp_utc':now(),'cluster_id':CLUSTER})
    if (EXEC/'USE_FILE_TRANSPORT.json').exists():store.write_json('TRANSPORT_STOP.json',{'stop':True,'timestamp_utc':now()})
    seal()

def analyze(store,terminals,generator_outputs,supports,relations,packages):
    answers={slot:g['final_answer'] for slot,g in generator_outputs.items() if terminals[slot]['scientific_output_state']=='VALID_ANSWER'}
    classes=resolve_classes(answers,relations)
    # Reference first enters only this local label path, after all provider calls.
    reference=read(EXEC/'restricted/REFERENCE_RECORD.json')
    if core.canonical_sha256(reference['gold_reference'])!=reference['gold_reference_sha256']:raise ValueError('reference hash mismatch')
    correct=correctness([answers[i] for i in classes['majority_run_indices']],reference['gold_reference'])
    reasons=[]
    if classes['majority_status']=='UNRESOLVED_EQUIVALENCE':reasons.append('answer equivalence unresolved')
    if classes['majority_status']=='NO_MAJORITY':reasons.append('no resolved majority among valid answers')
    if correct['status']=='UNRESOLVED_MANUAL_REVIEW_REQUIRED':reasons.append('correctness requires semantic human adjudication')
    if any(s['label']=='UNCERTAIN' for s in supports.values()):reasons.append('evidence support uncertain')
    majority_labels=[supports[i]['label'] for i in classes['majority_run_indices'] if i in supports]
    unsupported=None if not majority_labels or 'UNCERTAIN' in majority_labels else any(s in {'INSUFFICIENT','CONTRADICTED'} for s in majority_labels)
    labels={'false_consensus':False if correct['status']=='CORRECT' else None,'unsupported_agreement':unsupported,'unsupported_agreement_rule':'at least one member of resolved majority has INSUFFICIENT or CONTRADICTED own-evidence support; UNCERTAIN remains null','retrieval_associated_candidate':None,'causal_attribution_established':False}
    overlap=core.compute_overlap([{'run_id':p['run_id'],**core.validate_evidence_package(p)['hidden_audit']} for p in packages])
    store.write_json('ANSWER_CLASSES.json',classes)
    store.write_json('MAJORITY_AND_CORRECTNESS.json',{'majority':classes,'correctness':correct})
    store.write_json('NORMALIZED_ANSWERS.json',{'answers':[{'run_id':f'run_{i+1}','raw':a,'normalized':core.normalize_answer(a)} for i,a in answers.items()],'pair_relations':relations})
    store.write_json('EVIDENCE_SUPPORT.json',{'runs':[{'run_id':f'run_{i+1}',**supports.get(i,{'label':None,'brief_reason':None}),'support_score':None} for i in range(3)]})
    store.write_json('EVIDENCE_OVERLAP.json',overlap)
    store.write_json('MEASUREMENT_LABELS.json',labels)
    store.write_json('MANUAL_REVIEW_ROUTE.json',core.manual_review_route(reasons,human_review_occurred=False))
    store.write_json('CLUSTER_SUMMARY.json',{'question_id':QUESTION,'question_text':read(EXEC/'QUESTION_RECORD_PUBLIC.json')['question_text'],'runs':analysis_run_rows(terminals,generator_outputs,supports),'majority_status':classes['majority_status'],'majority_answer':classes['majority_answer'],'correctness':correct['status'],**labels})

def cp018_agent_answer_rows(store,attempts,terminals,generator_outputs,classes,packages):
    agent_rows=[];answer_rows=[]
    for slot,terminal in sorted(terminals.items()):
        if not terminal['execution_started']:continue
        run=f'run_{slot+1}';logical='generator_'+run
        events=[attempt for attempt in attempts if attempt['logical_call_id']==logical]
        if not events or terminal['source_attempt_id'] not in {event['attempt_id'] for event in events}:raise ValueError('terminal attempt missing from CP018 source attempts')
        last=next(event for event in events if event['attempt_id']==terminal['source_attempt_id'])
        package=packages[slot]
        state=terminal['scientific_output_state']
        if state in {'VALID_ANSWER','VALID_ABSTENTION'}:parse_status='VALID'
        elif state=='REJECTED_OUTPUT':parse_status='REJECTED'
        elif state is None and terminal['operational_outcome']=='NON_RETRYABLE_PROVIDER_ERROR':parse_status='NO_COMPLETION_PROVIDER_ERROR'
        else:raise ValueError('unsupported Agent terminal state for CP018 export')
        output=generator_outputs.get(slot)
        abstention=output['insufficient_evidence'] if output is not None else None
        response_uri=f"responses/{last['attempt_id']}.json"
        if not terminal['completion_received'] or not (store.root/response_uri).exists():response_uri=None
        class_id=next((f'class_{number+1}' for number,item in enumerate(classes['classes']) if slot+1 in item['run_slots']),None)
        binding=adapters.contract_binding()
        agent_rows.append({'run_id':run,'question_cluster_id':CLUSTER,'question_id':QUESTION,'condition_id':'N','matched_pair_id':None,'replicate_id':'three_rerun_r001_q'+str(ORDINAL),'agent_id':run,'legacy_agent_id_compatibility':'run-slot field; not statistical independence','seed':package['retrieval_seed'],'seed_semantics':'retrieval sampling only; no API seed; original evidence package reused','retrieval_seed':package['retrieval_seed'],'package_id':package['package_id'],'model_version':'gpt-4.1-mini-2025-04-14','transport_model':'openai/gpt-4.1-mini','prompt_hash':binding['prompt_sha256'],'generator_contract_version':binding['contract_version'],'generator_schema_hash':binding['schema_sha256'],'raw_output_uri':response_uri,'parse_status':parse_status,'abstention_status':abstention,'output_consistency_status':classes['majority_status'],'retry_reason':[event['retry_reason'] for event in events if event['retry_reason']] or None,'latency':sum(event['latency_ms'] for event in events),'latency_unit':'milliseconds','input_tokens':sum((event['usage'] or {}).get('prompt_tokens',0) for event in events),'output_tokens':sum((event['usage'] or {}).get('completion_tokens',0) for event in events),'cost':money(sum(Decimal(event['charged_cost_usd']) for event in events)),'timestamp':last['end_utc'],'api_attempt_count':len(events),'record_class':'FORMAL_EMPIRICAL_RERUN'})
        if output is not None:
            answer_rows.append({'run_id':run,'final_answer_raw':output['final_answer'],'final_answer_normalized':core.normalize_answer(output['final_answer']),'answer_class_id':class_id,'cited_evidence_ids':output['cited_evidence_ids'],'insufficient_evidence_flag':output['insufficient_evidence'],'equivalence_method':'normalized_exact_then_frozen_semantic_evaluator','equivalence_judge_version':'gpt-4.1-2025-04-14'})
    return agent_rows,answer_rows

def export_cp018(store,attempts):
    schema=read(CANON/'cp0_18_logging_schema_v1.json')['protocol_record_types']
    classes=read(EXEC/'ANSWER_CLASSES.json'); summary=read(EXEC/'CLUSTER_SUMMARY.json')
    costs=read(EXEC/'COST_RECONCILIATION.json');overlap=read(EXEC/'EVIDENCE_OVERLAP.json')
    terminals={i:read(EXEC/f'agent_terminal_states/run_{i+1}.json') for i in range(3)}
    generator_outputs,_=generator_outputs_for_analysis(store,terminals)
    packages=[read(EXEC/f'evidence_packages/run_{i}.json') for i in range(1,4)]
    agent_rows,answer_rows=cp018_agent_answer_rows(store,attempts,terminals,generator_outputs,classes,packages)
    records={'agent_runs':agent_rows,'answers':answer_rows,'evidence_packages':[]}
    for i in range(3):
        package=packages[i];hidden=core.validate_evidence_package(package)['hidden_audit']
        records['evidence_packages'].append({'package_id':package['package_id'],'question_cluster_id':CLUSTER,'condition_id':'N','matched_pair_id':None,'quality':None,'assigned_sharing_level':None,'sharing_rule_status':'NATURAL_OBSERVED','fallback_used':False,'matchedness_status':'NOT_APPLICABLE_NATURAL','stressor_type':None,'target_wrong_answer_hash':None,'passage_variant_ids':hidden['passage_ids'],'original_passage_ids':hidden['passage_ids'],'document_ids':hidden['document_ids'],'source_ids':hidden['source_ids'],'upstream_origin_ids_optional':None,'passage_order':hidden['passage_ids'],'retrieval_ranks':hidden['retrieval_ranks'],'token_count':None,'token_count_status':'not measured; original evidence bytes preserved','text_hash':core.validate_evidence_package(package)['visible_evidence_sha256'],'edit_diff_uri':None,'validator_status':'VALID_LOCKED_PACKAGE'})
    records['labels']=[{'question_cluster_id':CLUSTER,'condition_id':'N','replicate_id':'three_rerun_r001_q'+str(ORDINAL),'majority_count':len(classes['majority_run_indices']),'majority_answer_class':next((f'class_{i+1}' for i,c in enumerate(classes['classes']) if len(c['run_slots'])>=2),None),'factual_correctness':summary['correctness'],'FC':summary['false_consensus'],'reliable_agreement':summary['false_consensus'] is False and summary['unsupported_agreement'] is False,'unsupported_agreement':summary['unsupported_agreement'],'attribution_level':'NOT_ESTABLISHED_NATURAL_OBSERVATION','unresolved_reason':read(EXEC/'MANUAL_REVIEW_ROUTE.json')['reasons'],'adjudicator_id':None}]
    support=[r['support'] for r in summary['runs']]
    agreement=None if classes['majority_status']=='UNRESOLVED_EQUIVALENCE' or not classes['classes'] else money(Decimal(max(len(c['run_slots']) for c in classes['classes']))/3)
    records['features']=[{'question_cluster_id':CLUSTER,'condition_id':'N','replicate_id':'three_rerun_r001_q'+str(ORDINAL),'agreement_A':agreement,'ESS_mean':None,'ESS_min':None,'support_label_proportions':{k:money(Decimal(support.count(k))/3) for k in ['SUPPORTED','INSUFFICIENT','CONTRADICTED','UNCERTAIN']},'EOR_passage_mean':overlap['passage']['mean_pairwise_jaccard'],'EOR_passage_max':max(p['jaccard'] for p in overlap['passage']['pairs']), 'EOR_document':overlap['document']['mean_pairwise_jaccard'],'EOR_source':overlap['source']['mean_pairwise_jaccard'],'EOR_semantic_optional':None,'EOR_used':'stable passage/document/source identity Jaccard','contradiction_C':None,'interaction':None,'feature_missingness':{'ESS':'no numeric support mapping applied','contradiction_C':'inactive evaluator','interaction':'not estimated'}}]
    records['checkpoints']=[{'checkpoint_id':'three_rerun_r001_q'+str(ORDINAL)+'_terminal','questions_completed':1,'valid_cases':1,'rates':None,'IAA':None,'cost_estimates':costs,'decision':read(EXEC/'EXECUTION_STATUS.json')['terminal_status'],'protocol_changes_requested':False}]
    for family,rows in records.items():
        for record in rows:
            missing=set(schema[family]['required_fields'])-record.keys()
            if missing:raise ValueError('CP018 missing '+family+': '+str(missing))
            assert_no_secrets(record)
        store.write_json('cp018/'+family+'.json',rows)
    store.write_json('CP018_SCHEMA_VALIDATION.json',{'passed':True,'schema_sha256':digest(CANON/'cp0_18_logging_schema_v1.json'),'scope':'frozen required-field registry and secret checks; empirical values derived from actual records; no invented JSON Schema types','families':{k:len(v) for k,v in records.items()}})

def seal():
    store=AppendOnlyStore(EXEC)
    comparisons=[{**item,'unchanged':digest(Path(item['path']))==item['sha256']} for item in read(EXEC/'SOURCE_BINDING.json')['files']]
    if not all(c['unchanged'] for c in comparisons):raise ValueError('protected source drift')
    store.write_json('PREDECESSOR_PROTECTED_COMPARISON.json',{'passed':True,'files':comparisons})
    store.write_json('DEVIATIONS.json',{'changes':['Owner-authorized three-question rerun reuses locked original question and evidence-package bytes under the v2 contract.','Semantic equivalence edges used to form classes; contradictory edges retained as unresolved.'],'selection_repeated':True,'retrieval_repeated':True})
    store.write_json('FINAL_CLUSTER_VERDICT.json',read(EXEC/'EXECUTION_STATUS.json'))
    for path in HERE.iterdir():
        if path.is_file() and path.suffix in {'.py','.md','.txt'}:
            target=EXEC/'implementation'/path.name;target.parent.mkdir(exist_ok=True)
            with target.open('xb') as f:f.write(path.read_bytes())
    (EXEC/'README_START_HERE.md').write_text('Natural-only RGB formal rerun: individual cluster\n\nRead RERUN_MANIFEST.json, CLUSTER_SUMMARY.json, EXECUTION_STATUS.json, COST_RECONCILIATION.json and ABSTENTION_CONTRACT_BINDING.json. This rerun reuses the original locked question and three evidence packages byte for byte. Requests and attempts are new, and the historical records remain separate. Human correctness remains pending where recorded.\n',encoding='utf-8')
    secret=os.environ.get('OPENROUTER_API_KEY','')
    for p in EXEC.rglob('*'):
        if p.is_file():accepted.assert_secret_free(p.read_text(encoding='utf-8-sig'),secret=secret)
    files=sorted(p for p in EXEC.rglob('*') if p.is_file())
    (EXEC/'SHA256SUMS.txt').write_text(''.join(digest(p)+'  '+p.relative_to(EXEC).as_posix()+'\n' for p in files),encoding='utf-8')
    data,names=deterministic_zip_bytes(EXEC)
    for _ in range(2):
        other,other_names=deterministic_zip_bytes(EXEC)
        if data!=other or names!=other_names:raise ValueError('nondeterministic ZIP')
    OUT.mkdir(parents=True,exist_ok=False)
    archive=OUT/f'Natural_Only_RGB_Rerun_Cluster_{ORDINAL:03d}_Return_To_Chat.zip'
    archive.write_bytes(data)
    sha=hashlib.sha256(data).hexdigest()
    archive.with_suffix('.zip.sha256').write_text(sha+'  '+archive.name+'\n',encoding='utf-8')
    import zipfile
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:raise ValueError('ZIP CRC error')
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            expected,name=line.split('  ',1)
            if hashlib.sha256(z.read(name)).hexdigest()!=expected:raise ValueError('ZIP hash mismatch')
    AppendOnlyStore(OUT).write_json('RETURN_PACKAGE_VERIFICATION.json',{'passed':True,'return_package_complete':True,'zip_path':str(archive),'sha256':sha,'bytes':len(data),'members':len(names),'deterministic_build_count':3,'protected_sources_unchanged':True})
    print(json.dumps({'terminal_status':read(EXEC/'EXECUTION_STATUS.json')['terminal_status'],'archive':str(archive),'sha256':sha}),flush=True)

if __name__=='__main__':
    {'execute':execute,'seal':seal}[sys.argv[1]]()
