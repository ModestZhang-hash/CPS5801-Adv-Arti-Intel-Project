"""Independent per-cluster wire, package, ledger, archive and scope audit."""
import hashlib
import json
import zipfile
from collections import Counter
from decimal import Decimal
from pathlib import Path
import batch as b
def audit_cluster(n):
    import runner as r
    ex=b.root(n);out=b.OUT/'clusters'/f'q{n:03d}'
    q,packages=b.validate_execution_binding(n)
    archive=out/f'Natural_Only_RGB_Cluster_{n:03d}_Return_To_Chat.zip'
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
    generators=[b.read(ex/f'outputs/generator_run_{i}.json')['parsed_output'] for i in range(1,4)] if all((ex/f'outputs/generator_run_{i}.json').exists() for i in range(1,4)) else []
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
    assert sum(Decimal(a['charged_cost_usd']) for a in attempts)==Decimal(costs['charged_cost_usd'])
    assert Decimal(costs['opening_cumulative_usd'])+Decimal(costs['charged_cost_usd'])==Decimal(costs['closing_cumulative_usd'])
    assert Decimal(admission['reservation_usd'])-Decimal(costs['charged_cost_usd'])==Decimal(costs['released_usd'])
    assert len(attempts)==len([e for e in events if e['event']=='ATTEMPT_SETTLED'])
    assert len(attempts)<=18 and max(Counter(a['logical_call_id'] for a in attempts).values(),default=0)<=2
    state=b.read(ex/'EXECUTION_STATUS.json');assert state['cluster_ordinal']==n and not state['question_31_executed']
    if state['formal_cluster_execution_complete']:
        roles=Counter(a['role'] for a in attempts if a['parsed_output'] is not None)
        assert roles['generator']==3 and roles['evidence_support']==3 and roles['answer_equivalence']<=3
        assert b.read(ex/'CP018_SCHEMA_VALIDATION.json')['passed']
    result={'passed':True,'ordinal':n,'question_id':q['question_id'],'archive_sha256':expected,'archive_members':len(names),'attempts':len(attempts),'roles':dict(Counter(a['role'] for a in attempts)),'retry_count':sum(a['attempt_no']>1 for a in attempts),'ledger_prefix_preserved':True,'final_wires_match_frozen_builders':True,'fresh_packages':3,'execution_complete':state['formal_cluster_execution_complete'],'charged_cost_usd':costs['charged_cost_usd']}
    b.AppendOnlyStore(out).write_json('CLUSTER_CROSSCHECK.json',result)
    return result
