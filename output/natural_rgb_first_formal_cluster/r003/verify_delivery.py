"""Independent read-only delivery audit; never dispatches a provider request."""
import hashlib
import json
import sys
import zipfile
from decimal import Decimal
from pathlib import Path
OUT=Path(__file__).resolve().parent
PROJECT=OUT.parents[2]
EX=PROJECT/'execution/natural_rgb_first_formal_cluster/r003'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(data):return hashlib.sha256(data).hexdigest()
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
package=read(OUT/'RETURN_PACKAGE_VERIFICATION.json');archive=Path(package['zip_path'])
assert sha(archive.read_bytes())==package['sha256']==archive.with_suffix('.zip.sha256').read_text().split()[0]
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    sums=dict(line.split('  ',1)[::-1] for line in z.read('SHA256SUMS.txt').decode().splitlines())
    assert set(z.namelist())==set(sums)|{'SHA256SUMS.txt'}
    for name,expected in sums.items():assert sha(z.read(name))==expected
    assert len(z.namelist())==package['members']
attempts=[read(p) for p in (EX/'attempts').glob('*.json')]
assert len(attempts)==6
assert sum(a['role']=='generator' for a in attempts)==3
assert sum(a['role']=='evidence_support' for a in attempts)==3
assert all(a['attempt_no']==1 and not a['retry_reason'] and not a['terminal_error'] for a in attempts)
for a in attempts:
    request=read(EX/a['request_path']);wire=request['wire_body']
    fields={k:v for k,v in request.items() if k not in ['request_plan_id','wire_body_sha256']}
    assert sha(canonical(fields))==request['request_plan_id']
    assert sha(canonical(wire))==request['wire_body_sha256']
    assert sha((EX/a['request_path']).read_bytes())==a['request_sha256']
    assert 'seed' not in wire and 'max_completion_tokens' not in wire
    assert wire['provider']=={'only':['openai'],'order':['openai'],'allow_fallbacks':False,'require_parameters':True,'data_collection':'deny'}
    aid=a['attempt_id']
    job=read(EX/'transport_bridge/jobs'/f'{aid}.json')
    result=read(EX/'transport_bridge/results'/f'{aid}.json')['result']
    assert job['wire_sha256']==request['wire_body_sha256']
    assert result==read(EX/'responses'/f'{aid}.json')
    raw=result['raw_response'];meta=raw['openrouter_metadata']
    assert raw['provider']=='OpenAI' and meta['attempt']==1
    selected=[e for e in meta['endpoints']['available'] if e['selected']]
    assert len(selected)==1 and selected[0]['provider']=='OpenAI'
    assert selected[0]['model'] in ['openai/gpt-4.1-mini-2025-04-14','openai/gpt-4.1-2025-04-14']
    assert Decimal(a['charged_cost_usd'])==Decimal(a['frozen_formula_cost_usd'])==Decimal(a['provider_reported_cost_usd'])
    if a['role']=='evidence_support':
        slot=a['slot']+1
        answer=read(EX/f'outputs/generator_run_{slot}.json')['parsed_output']['final_answer']
        own=read(EX/f'evidence_packages/run_{slot}.json')['passages']
        expected='Question: '+read(EX/'QUESTION_RECORD_PUBLIC.json')['question_text']+'\nAgent answer: '+answer+'\n\nAssigned evidence:\n'+'\n'.join(f'E{i+1}: '+p['text'] for i,p in enumerate(own))
        assert wire['messages'][1]['content']==expected
        assert '<GENERATOR_ANSWER_RUNTIME_VALUE>' not in wire['messages'][1]['content']
costs=read(EX/'COST_RECONCILIATION.json');receipt=read(EX/'LEDGER_APPEND_RECEIPT.json')
ledger=(PROJECT/'execution/natural_rgb_first_formal_cluster/r001/budget_events.jsonl').read_bytes()
assert sha(ledger[:receipt['opening_bytes']])==receipt['opening_sha256']
assert sha(ledger)==receipt['closing_sha256']
settled=[e for e in receipt['events'] if e['event']=='ATTEMPT_SETTLED']
assert {e['event_id'] for e in settled}=={a['ledger_event_id'] for a in attempts}
assert sum(Decimal(a['charged_cost_usd']) for a in attempts)==Decimal(costs['charged_cost_usd'])
assert Decimal(costs['opening_cumulative_usd'])+Decimal(costs['charged_cost_usd'])==Decimal(costs['closing_cumulative_usd'])
assert receipt['events'][-1]['event']=='RESERVATION_RELEASED'
for binding_name in ['SOURCE_BINDING.json','CONSUMED_SOURCE_SUPPLEMENT.json']:
    for f in read(EX/binding_name)['files']:assert sha(Path(f['path']).read_bytes())==f['sha256']
assert read(EX/'TRANSPORT_STOP.json')['stop']
report={'passed':True,'provider_attempts':6,'generator_calls':3,'support_calls':3,'equivalence_calls':0,'retries':0,'all_final_requests_match_worker_jobs':True,'all_support_inputs_match_own_answer_and_evidence':True,'all_provider_and_frozen_costs_match':True,'ledger_prefix_unchanged':True,'all_consumed_sources_unchanged':True,'zip_member_set_and_hashes_verified':True,'network_transport_stopped':True,'zip_sha256':package['sha256']}
with (OUT/'FINAL_INDEPENDENT_VERIFICATION.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
print(json.dumps(report))
