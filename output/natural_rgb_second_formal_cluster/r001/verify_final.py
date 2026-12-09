"""Read-only independent final audit; writes only a new external audit receipt."""
import hashlib
import json
import sys
import zipfile
from collections import Counter
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode=True
OUT=Path(__file__).resolve().parent
PROJECT=OUT.parents[2]
IMPL=PROJECT/'implementation/natural_rgb_second_formal_cluster/r001'
EX=PROJECT/'execution/natural_rgb_second_formal_cluster/r001'
FIRST=PROJECT/'execution/natural_rgb_first_formal_cluster'
sys.path.insert(0,str(IMPL))
import runner as r
read=r.read
sha=r.digest
archive=OUT/'Natural_Only_RGB_Second_Formal_Cluster_r001_Return_To_Chat.zip'
expected=archive.with_suffix('.zip.sha256').read_text().split()[0]
assert sha(archive)==expected
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    names=set(z.namelist())
    inventory={name:h for h,name in (line.split('  ',1) for line in z.read('SHA256SUMS.txt').decode().splitlines())}
    assert names==set(inventory)|{'SHA256SUMS.txt'}
    assert names=={p.relative_to(EX).as_posix() for p in EX.rglob('*') if p.is_file()}
    for name in names:
        assert z.read(name)==(EX/name).read_bytes(),name
        if name in inventory:assert hashlib.sha256(z.read(name)).hexdigest()==inventory[name],name
protected=read(EX/'SOURCE_BINDING.json')['files']
for item in protected:assert sha(Path(item['path']))==item['sha256'],item['path']
q,packages=__import__('second').validate_execution_binding()
assert q['question_id']=='rgb:en_refine:289'
auth=read(EX/'AUTHORIZATION_RECEIPT.json')
auth_fields={k:v for k,v in auth.items() if k!='authorization_id'}
assert r.core.canonical_sha256(auth_fields)==auth['authorization_id']
admission=read(EX/'BUDGET_ADMISSION.json')
assert admission['decision']=='ADMITTED'
ledger=(FIRST/'r001/budget_events.jsonl').read_bytes()
prefix=(EX/'LEDGER_PRE_RUN.jsonl').read_bytes()
assert ledger.startswith(prefix)
receipt=read(EX/'LEDGER_APPEND_RECEIPT.json')
assert receipt['opening_bytes']==len(prefix)
assert receipt['opening_sha256']==hashlib.sha256(prefix).hexdigest()
assert receipt['closing_sha256']==hashlib.sha256(ledger).hexdigest()
events=[json.loads(line) for line in ledger[len(prefix):].splitlines()]
assert events==receipt['events']
assert events[0]['event']=='RESERVATION_CREATED' and events[-1]['event']=='RESERVATION_RELEASED'
assert all(e['question_cluster_id_optional']==q['question_cluster_id'] for e in events)
assert all(e['logical_scope_id']=='natural_rgb_second_formal_r001' for e in events)
attempts=[read(p) for p in sorted((EX/'attempts').glob('*.json'))]
roles=Counter(a['role'] for a in attempts)
assert roles=={'generator':3,'evidence_support':3,'answer_equivalence':3}
assert len({a['logical_call_id'] for a in attempts})==9
assert all(a['attempt_no']==1 and a['parsed_output'] is not None and a['billing_status']=='CONFIRMED_BILLED' for a in attempts)
generators=[read(EX/f'outputs/generator_run_{i}.json')['parsed_output'] for i in range(1,4)]
for a in attempts:
    aid=a['attempt_id']; req=read(EX/'requests'/f'{aid}.json');wire=req['wire_body']
    assert req['controls']['question_id']==q['question_id']
    assert req['controls']['cluster_id']==q['question_cluster_id']
    assert req['controls']['authorization_id']==auth['authorization_id']
    assert req['controls']['reservation_id']==admission['reservation_id']
    assert sha(EX/'requests'/f'{aid}.json')==a['request_sha256']
    assert 'seed' not in wire and wire['provider']==r.accepted.ROUTING
    assert read(EX/'transport_bridge/jobs'/f'{aid}.json')['wire_sha256']==r.core.canonical_sha256(wire)
    assert read(EX/'transport_bridge/results'/f'{aid}.json')['result']==read(EX/'responses'/f'{aid}.json')
    raw=read(EX/'responses'/f'{aid}.json')['raw_response']
    assert r.validate_identity(raw,wire)==a['identity']
    assert r.parse_output(raw,a['role'])==a['parsed_output']
    if a['role']=='generator':
        p=packages[a['slot']]
        rebuilt=r.map_body(r.adapters.build_generator_body(p['run_id'],p['retrieval_seed'],q['question_text'],r.core.validate_evidence_package(p)['visible_evidence']))
    elif a['role']=='evidence_support':
        p=packages[a['slot']]
        rebuilt=r.evaluator_wire('evidence_support',question=q['question_text'],answer=generators[a['slot']]['final_answer'],evidence=r.core.validate_evidence_package(p)['visible_evidence'])
    else:
        i,j=[int(v)-1 for v in a['logical_call_id'].split('_')[1:]]
        x,y=generators[i]['final_answer'],generators[j]['final_answer']
        rebuilt=r.evaluator_wire('answer_equivalence',answer_a_raw=x,answer_b_raw=y,answer_a_normalized=r.core.normalize_answer(x),answer_b_normalized=r.core.normalize_answer(y))
    assert rebuilt==wire,'final saved wire does not match frozen builder'
    cost_event=read(EX/'cost_events'/f'{aid}.json')
    assert cost_event in events and cost_event['event_id']==a['ledger_event_id']
costs=read(EX/'COST_RECONCILIATION.json')
assert sum(Decimal(a['charged_cost_usd']) for a in attempts)==Decimal(costs['charged_cost_usd'])
assert Decimal(costs['opening_cumulative_usd'])+Decimal(costs['charged_cost_usd'])==Decimal(costs['closing_cumulative_usd'])
assert Decimal(admission['reservation_usd'])-Decimal(costs['charged_cost_usd'])==Decimal(costs['released_usd'])
assert events[-1]['outstanding_reserved_upper_bound_usd']=='0'
status=read(EX/'EXECUTION_STATUS.json')
assert status['formal_cluster_execution_complete'] and not status['third_question_executed']
assert read(EX/'TRANSPORT_STOP.json')['stop']
assert read(FIRST/'r003/MANUAL_REVIEW_ROUTE.json')['manual_review_status']=='PENDING'
assert read(EX/'MANUAL_REVIEW_ROUTE.json')['manual_review_status']=='PENDING'
assert read(EX/'MANUAL_REVIEW_ROUTE.json')['manual_review_seconds'] is None
result={'passed':True,'archive_sha256':expected,'archive_members':len(names),'protected_files_verified':len(protected),
        'question_id':q['question_id'],'provider_calls_by_role':dict(roles),'retry_count':0,'all_saved_wires_match_frozen_builders':True,
        'request_worker_response_attempt_cost_ledger_reconciled':True,'ledger_prefix_unchanged':True,'first_manual_correctness_preserved':'PENDING',
        'second_manual_correctness':'PENDING','third_question_executed':False,'charged_cost_usd':costs['charged_cost_usd'],
        'closing_cumulative_usd':costs['closing_cumulative_usd'],'archive_and_execution_exact_file_set_match':True}
with (OUT/'FINAL_CROSSCHECK.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
print(json.dumps(result))
