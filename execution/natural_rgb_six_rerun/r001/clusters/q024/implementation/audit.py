"""Independent audit of each isolated six-question rerun."""
import hashlib
import json
import zipfile
from collections import Counter
from decimal import Decimal
from pathlib import Path
import rerun as b

def _sanitized_error_fields(source):
    error_type=source.get('error_type') or source.get('exception_type') or source.get('openrouter_error_type')
    explanation=source.get('sanitized_explanation') or source.get('detail') or source.get('message')
    body=source.get('sanitized_error_body')
    if not explanation and isinstance(body,dict):
        nested=body.get('error')
        if isinstance(nested,dict):explanation=nested.get('message') or nested.get('detail')
        explanation=explanation or body.get('message') or (body.get('body') if isinstance(body.get('body'),str) else None)
    return error_type,explanation if isinstance(explanation,str) and explanation.strip() else None

def _provider_error_facts(ex,attempt_id,http_status):
    sources=[]
    transport=ex/'transport_bridge'/'results'/f'{attempt_id}.json'
    if transport.exists():
        result=b.read(transport)
        if isinstance(result.get('error'),dict):sources.append(result['error'])
    error_path=ex/'errors'/f'{attempt_id}.json'
    if error_path.exists():sources.append(b.read(error_path))
    error_type=None;explanation=None
    for source in sources:
        source_type,source_explanation=_sanitized_error_fields(source)
        error_type=error_type or source_type
        explanation=explanation or source_explanation
    if not explanation:explanation=f'Provider returned HTTP {http_status if http_status is not None else "unknown"}; no additional sanitized detail available.'
    return error_type,explanation

def audit_agent_terminal_records(ex:Path)->dict:
    marker_path=ex/'AGENT_DISPATCH_COMPLETED.json'
    completed=marker_path.exists()
    paths=sorted((ex/'agent_terminal_states').glob('*.json')) if (ex/'agent_terminal_states').exists() else []
    if completed:
        marker=b.read(marker_path)
        assert marker=={'planned_slot_count':3,'completed_slot_count':3,'terminal_record_count':3}
        assert {path.name for path in paths}=={'run_1.json','run_2.json','run_3.json'}
    records=[]
    for path in paths:
        record=b.read(path);index=int(path.stem.split('_')[1])
        assert record['run_id']==f'run_{index}' and record['slot_index']==index-1
        records.append(record)
    assert len({record['run_id'] for record in records})==len(records)
    assert len({record['slot_index'] for record in records})==len(records)
    provider_count=0
    for record in records:
        if record['operational_outcome']!='NON_RETRYABLE_PROVIDER_ERROR':continue
        provider_count+=1
        assert record['scientific_output_state'] is None and not record['completion_received'] and not record['output_eligible']
        attempt_id=record['source_attempt_id'];attempt_path=ex/'attempts'/f'{attempt_id}.json'
        assert attempt_path.exists()
        attempt=b.read(attempt_path)
        assert attempt['attempt_id']==attempt_id and attempt.get('http_status')==record['http_status']
        error_type,explanation=_provider_error_facts(ex,attempt_id,record['http_status'])
        assert record['error_type']==error_type and record['sanitized_explanation']==explanation
    return {'dispatch_completed':completed,'terminal_record_count':len(records),'provider_terminal_count':provider_count}

def audit_terminal_output_reconciliation(ex:Path,records:list[dict])->dict:
    expected={record['run_id']:record for record in records}
    assert len(expected)==len(records)
    summary_runs=b.read(ex/'CLUSTER_SUMMARY.json')['runs']
    assert Counter(row['run_id'] for row in summary_runs)==Counter({run_id:1 for run_id in expected})
    for row in summary_runs:
        terminal=expected[row['run_id']]
        assert all(row.get(key)==value for key,value in terminal.items())
        if terminal['scientific_output_state']!='VALID_ANSWER':assert row.get('support') is None
    agent_runs=b.read(ex/'cp018/agent_runs.json')
    started={run_id:record for run_id,record in expected.items() if record['execution_started']}
    assert Counter(row['run_id'] for row in agent_runs)==Counter({run_id:1 for run_id in started})
    parse_status={'VALID_ANSWER':'VALID','VALID_ABSTENTION':'VALID','REJECTED_OUTPUT':'REJECTED'}
    for row in agent_runs:
        terminal=started[row['run_id']]
        expected_status=parse_status.get(terminal['scientific_output_state'],'NO_COMPLETION_PROVIDER_ERROR')
        assert row['parse_status']==expected_status
        if terminal['operational_outcome']=='NON_RETRYABLE_PROVIDER_ERROR':assert row.get('raw_output_uri') is None
    answers=b.read(ex/'cp018/answers.json')
    eligible={run_id for run_id,record in started.items() if record['output_eligible']}
    assert Counter(row['run_id'] for row in answers)==Counter({run_id:1 for run_id in eligible})
    evidence=b.read(ex/'cp018/evidence_packages.json')
    assert len(evidence)==3 and len({row['package_id'] for row in evidence})==3
    return {'summary_run_count':len(summary_runs),'cp018_agent_run_count':len(agent_runs),'cp018_answer_count':len(answers),'cp018_evidence_package_count':len(evidence)}

def audit_attempt_cost_reconciliation(attempts:list[dict],events:list[dict],costs:dict)->dict:
    attempt_ids=Counter(attempt['attempt_id'] for attempt in attempts)
    settlements=[event for event in events if event['event']=='ATTEMPT_SETTLED']
    settlement_ids=Counter(event['attempt_id'] for event in settlements)
    assert attempt_ids==settlement_ids and all(count==1 for count in attempt_ids.values())
    assert sum(Decimal(attempt['charged_cost_usd']) for attempt in attempts)==Decimal(costs['charged_cost_usd'])
    return {'attempt_count':len(attempts),'settlement_count':len(settlements)}

def terminal_output_reconciliation_required(state:dict,terminal_audit:dict)->bool:
    return bool(state['formal_cluster_execution_complete'] and terminal_audit['dispatch_completed'])

def audit_cluster(n):
    import runner as r
    ex=b.root(n);out=b.OUT/'clusters'/f'q{n:03d}'
    terminal_audit=audit_agent_terminal_records(ex)
    q,packages=b.validate_execution_binding(n)
    archive=out/f'Natural_Only_RGB_Rerun_Cluster_{n:03d}_Return_To_Chat.zip'
    expected=archive.with_suffix('.zip.sha256').read_text().split()[0]
    assert b.digest(archive)==expected
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        inventory={name:h for h,name in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines())}
        names=set(z.namelist())
        assert names==set(inventory)|{'SHA256SUMS.txt'}
        assert names=={p.relative_to(ex).as_posix() for p in ex.rglob('*') if p.is_file()}
        for name in names:
            assert z.read(name)==(ex/name).read_bytes(),name
            if name in inventory:assert hashlib.sha256(z.read(name)).hexdigest()==inventory[name]
    for item in b.read(ex/'SOURCE_BINDING.json')['files']:assert b.digest(Path(item['path']))==item['sha256'],item['path']
    attempts=[b.read(p) for p in sorted((ex/'attempts').glob('*.json'))]
    ledger=b.LEDGER.read_bytes();prefix=(ex/'LEDGER_PRE_RUN.jsonl').read_bytes();receipt=b.read(ex/'LEDGER_APPEND_RECEIPT.json')
    assert ledger.startswith(prefix)
    events=receipt['events'];append=b''.join(b.core.canonical_bytes(e)+b'\n' for e in events)
    assert ledger.startswith(prefix+append)
    assert receipt['opening_sha256']==hashlib.sha256(prefix).hexdigest()
    assert receipt['closing_sha256']==hashlib.sha256(prefix+append).hexdigest()
    assert events[0]['event']=='RESERVATION_CREATED' and events[-1]['event']=='RESERVATION_RELEASED'
    assert all(e['question_cluster_id_optional']==q['question_cluster_id'] for e in events)
    assert events[-1]['outstanding_reserved_upper_bound_usd']=='0'
    auth=b.read(ex/'AUTHORIZATION_RECEIPT.json');admission=b.read(ex/'BUDGET_ADMISSION.json')
    assert admission['decision']=='ADMITTED'
    generators={i-1:b.read(ex/f'outputs/generator_run_{i}.json')['parsed_output'] for i in range(1,4) if (ex/f'outputs/generator_run_{i}.json').exists()}
    for a in attempts:
        aid=a['attempt_id'];req=b.read(ex/'requests'/f'{aid}.json');wire=req['wire_body']
        assert req['controls']['question_id']==q['question_id'] and req['controls']['cluster_id']==q['question_cluster_id']
        assert req['controls']['authorization_id']==auth['authorization_id'] and req['controls']['reservation_id']==admission['reservation_id']
        assert b.digest(ex/'requests'/f'{aid}.json')==a['request_sha256']
        assert 'seed' not in wire and wire['provider']==r.accepted.ROUTING
        job=b.read(ex/'transport_bridge/jobs'/f'{aid}.json')
        assert job['wire_sha256']==b.core.canonical_sha256(wire)
        if a['response_sha256']:
            response=b.read(ex/'responses'/f'{aid}.json')
            assert b.read(ex/'transport_bridge/results'/f'{aid}.json')['result']==response
            assert b.digest(ex/'responses'/f'{aid}.json')==a['response_sha256']
            assert r.validate_identity(response['raw_response'],wire)==a['identity']
            if a['parsed_output'] is not None:assert r.parse_output(response['raw_response'],a['role'])==a['parsed_output']
        if a['role']=='generator':
            p=packages[a['slot']];rebuilt=r.map_body(r.adapters.build_generator_body(p['run_id'],p['retrieval_seed'],q['question_text'],b.core.validate_evidence_package(p)['visible_evidence']))
        elif a['role']=='evidence_support':
            p=packages[a['slot']];rebuilt=r.evaluator_wire('evidence_support',question=q['question_text'],answer=generators[a['slot']]['final_answer'],evidence=b.core.validate_evidence_package(p)['visible_evidence'])
        else:
            i,j=[int(v)-1 for v in a['logical_call_id'].split('_')[1:]];x,y=generators[i]['final_answer'],generators[j]['final_answer']
            rebuilt=r.evaluator_wire('answer_equivalence',answer_a_raw=x,answer_b_raw=y,answer_a_normalized=b.core.normalize_answer(x),answer_b_normalized=b.core.normalize_answer(y))
        assert rebuilt==wire,'frozen final wire mismatch'
        e=b.read(ex/'cost_events'/f'{aid}.json')
        assert e in events and e['event_id']==a['ledger_event_id']
    costs=b.read(ex/'COST_RECONCILIATION.json')
    cost_audit=audit_attempt_cost_reconciliation(attempts,events,costs)
    assert sum(Decimal(a['charged_cost_usd']) for a in attempts)==Decimal(costs['charged_cost_usd'])
    assert Decimal(costs['opening_cumulative_usd'])+Decimal(costs['charged_cost_usd'])==Decimal(costs['closing_cumulative_usd'])
    assert Decimal(admission['reservation_usd'])-Decimal(costs['charged_cost_usd'])==Decimal(costs['released_usd'])
    assert len(attempts)==len([e for e in events if e['event']=='ATTEMPT_SETTLED'])
    assert len(attempts)<=18 and max(Counter(a['logical_call_id'] for a in attempts).values(),default=0)<=2
    state=b.read(ex/'EXECUTION_STATUS.json')
    assert state['cluster_ordinal']==n and state['rerun_scope']=='Q6_Q7_Q9_Q16_Q24_Q25_ONLY'
    assert state['selection_repeated'] and state['retrieval_repeated']
    assert state['new_selection_count']==0 and state['fresh_retrieval_package_count']==0
    assert state['reused_retrieval_package_count']==3
    assert b.read(ex/'ABSTENTION_CONTRACT_BINDING.json')['contract_version']=='rifc.evidence_bounded_qa.v2'
    terminal_output_audit=None
    if state['formal_cluster_execution_complete']:
        roles=Counter(a['role'] for a in attempts if a['parsed_output'] is not None)
        if terminal_output_reconciliation_required(state,terminal_audit):
            terminal_records=[b.read(path) for path in sorted((ex/'agent_terminal_states').glob('*.json'))]
            terminal_output_audit=audit_terminal_output_reconciliation(ex,terminal_records)
            output_eligible=sum(record['output_eligible'] for record in terminal_records)
            valid_answers=sum(record['scientific_output_state']=='VALID_ANSWER' for record in terminal_records)
            assert roles['generator']==output_eligible and roles['evidence_support']==valid_answers
            assert roles['answer_equivalence']<=valid_answers*(valid_answers-1)//2
        else:
            assert roles['generator']==3 and roles['evidence_support']==3 and roles['answer_equivalence']<=3
        assert b.read(ex/'CP018_SCHEMA_VALIDATION.json')['passed']
    result={'passed':True,'ordinal':n,'question_id':q['question_id'],'archive_sha256':expected,'archive_members':len(names),'attempts':len(attempts),'roles':dict(Counter(a['role'] for a in attempts)),'retry_count':sum(a['attempt_no']>1 for a in attempts),'ledger_prefix_preserved':True,'final_wires_match_frozen_builders':True,'reused_packages':3,'execution_complete':state['formal_cluster_execution_complete'],'charged_cost_usd':costs['charged_cost_usd'],'agent_terminal_audit':terminal_audit,'terminal_output_audit':terminal_output_audit,'attempt_cost_audit':cost_audit}
    b.AppendOnlyStore(out).write_json('CLUSTER_CROSSCHECK.json',result)
    return result
