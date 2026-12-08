"""Production HTTP adapter under explicit, hash-bound phase authority.

The model body is the unchanged accepted serializer output. Metadata headers
match the previously accepted OpenRouter controller; no proxy, redirect or
implicit SDK retry is used. Credentials are never persisted.
"""
import ast
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import http.client
import json
import os
from pathlib import Path
import sys
from typing import Any
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'r001'))
sys.path.insert(0, str(HERE.parent / 'r002'))
from payloads import canonical, digest
from transport import strict_json, MAX_RESPONSE_BYTES

PROVIDER_SOURCE = ROOT / 'implementation/cp0_02_03_a1/openrouter_provider_compatibility/r004/a1_20260903T105934Z_8d2c5a10/after/openrouter_a1.py'
METADATA_SOURCE = PROVIDER_SOURCE.parent / 'run_a1.py'
MODELS = {'generator': ('openai/gpt-4.1-mini', 'openai/gpt-4.1-mini-2025-04-14'),
          'evidence_support': ('openai/gpt-4.1', 'openai/gpt-4.1-2025-04-14'),
          'answer_equivalence': ('openai/gpt-4.1', 'openai/gpt-4.1-2025-04-14')}


class AdmissionError(RuntimeError):
    """No HTTP dispatch occurred; never retry or reserve unknown billing."""


def extracted(path, names, scope):
    tree = ast.parse(path.read_bytes())
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if len(nodes) != len(names): raise ValueError('accepted helper extraction changed')
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), scope)
    return scope


def validate_identity(response, role, generation=None):
    if role not in MODELS: raise ValueError('unknown role')
    requested, slug = MODELS[role]
    merge = extracted(METADATA_SOURCE, {'merged_metadata'}, {'Any': Any})['merged_metadata']
    scope = extracted(PROVIDER_SOURCE, {'_provider_names', 'validate_provider_identity'}, {'Any': Any, 'ResponseValidationError': ValueError})
    metadata = merge(response, generation)
    identity = scope['validate_provider_identity'](requested_model=requested, required_canonical_slug=slug,
               response_model=response.get('model'), openrouter_metadata=metadata)
    selected=[e for e in metadata.get('endpoints',{}).get('available',[]) if e.get('selected') is True]
    observed=[e.get('model') for e in selected if e.get('model')]
    observed += [e.get('model') for e in metadata.get('provider_attempts',[]) if e.get('model')]
    if any(model != slug for model in observed):raise ValueError('selected endpoint dated model contradiction')
    if response.get('model') != slug and slug not in observed:raise ValueError('affirmative actual dated model evidence missing')
    return {**identity, 'requested_model': requested, 'required_canonical_slug': slug, 'metadata': metadata,
            'affirmative_actual_dated_model_evidence':True}


def rates(role):
    if role not in MODELS: raise ValueError('unknown role')
    return (Decimal('.40'), Decimal('.10'), Decimal('1.60')) if role == 'generator' else (Decimal('2.00'), Decimal('.50'), Decimal('8.00'))


def cost_bound(wire, role):
    if wire.get('model') != MODELS[role][0]: raise ValueError('wire model differs from role')
    tokens = wire.get('max_tokens')
    if type(tokens) is not int or tokens != (200 if role == 'generator' else 128): raise ValueError('output bound differs from frozen role')
    r, _, o = rates(role)
    return ((len(canonical(wire)) + 2048) * r + tokens * o) / Decimal(1000000)


def usage_cost(usage, role):
    a, c, b = usage.get('prompt_tokens'), (usage.get('prompt_tokens_details') or {}).get('cached_tokens', 0), usage.get('completion_tokens')
    if any(type(n) is not int for n in (a, c, b)) or not 0 <= c <= a or b < 0: raise ValueError('invalid token usage')
    r, rc, ro = rates(role)
    return ((a-c)*r + c*rc + b*ro) / Decimal(1000000)


def _http(method, path, token, payload=None, request_id=None):
    if not isinstance(token, str) or not token.strip() or '\r' in token or '\n' in token: raise ValueError('provider credential unavailable')
    headers = {'Accept': 'application/json', 'Authorization': 'Bearer ' + token, 'X-OpenRouter-Metadata': 'enabled'}
    if payload is not None: headers['Content-Type'] = 'application/json'
    if request_id: headers['X-Client-Request-Id'] = request_id
    conn = http.client.HTTPSConnection('openrouter.ai', 443, timeout=60)
    try:
        conn.request(method, path, body=payload, headers=headers)
        response = conn.getresponse(); raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES: raise ValueError('provider response too large')
        if response.status != 200: raise ValueError(f'provider HTTP {response.status}; no implicit retry or redirect')
        return strict_json(raw)
    finally: conn.close()


def production_provenance(wire,role,policy,proof):
    import broker,contracts
    from gate import file_hash,load_json,validate_baseline
    from payloads import Engine
    if not isinstance(proof,dict):raise ValueError('mandatory broker provenance missing')
    q=proof['question'];contracts.question_view(q)
    manifest=load_json(Path(policy['run_manifest_path']))
    registry=manifest['execution_registry'];path=Path(registry['path'])
    if file_hash(path)!=registry['sha256'] or q not in load_json(path)['questions']:raise ValueError('unregistered execution question')
    seal_path=Path(proof['assigned_packages_seal_path'])
    if file_hash(seal_path)!=proof['assigned_packages_seal_sha256']:raise ValueError('assigned package seal drift')
    seal=load_json(seal_path)
    if seal['question_id']!=q['question_id'] or not seal['sealed_before_any_generator_request']:raise ValueError('wrong assigned package seal')
    inputs,ctx=proof['inputs'],proof['context']
    if ctx['role']!=role:raise ValueError('broker context role differs')
    if role in ('generator','evidence_support'):
        if inputs['registered']!=q or inputs['question']!=q or inputs['sealed_package']!=seal['packages'][ctx['slot']-1]:raise ValueError('package/question provenance mismatch')
    else:
        a,b=[contracts.load_output(inputs[key]) for key in ('output_a_binding','output_b_binding')]
        pair=((1,2),(1,3),(2,3))[ctx['slot']-1]
        if {a['slot'],b['slot']}!=set(pair):raise ValueError('equivalence pair/role slot mismatch')
        for output in (a,b):
            if any(output[k]!=q[k] for k in ('question_id','cluster_id','question_text_sha256')) or output['evidence_sha256']!=digest(seal['packages'][output['slot']-1]):raise ValueError('equivalence output provenance mismatch')
    validate_baseline(proof['binding'])
    fields=broker.role_fields(role,ctx['slot'],inputs)
    broker.verify_result(proof['receipt'],ctx,proof['receipt']['request_id'],role,fields,Engine(Path(proof['runtime'])/'code/artifacts'))
    Engine(Path(proof['runtime'])/'code/artifacts').check_wire(wire,role,fields,ctx['slot'])


def post(wire, role, request_id, phase_policy, proof=None):
    from run_gate import validate_phase
    try:
        validate_phase(phase_policy, phase_policy['phase'])
        if phase_policy['phase'] == 'PROVIDER_PROBE_ONLY' and not request_id.startswith('probe-'):
            raise ValueError('probe phase cannot dispatch a real observation')
        if phase_policy['phase']=='REAL_CP1_BATCH':production_provenance(wire,role,phase_policy,proof)
        cost_bound(wire, role)
    except Exception as exc:raise AdmissionError(str(exc)) from exc
    return _http('POST', '/api/v1/chat/completions', os.environ.get('OPENROUTER_API_KEY'), canonical(wire), request_id)


def generation_details(response, phase_policy):
    from run_gate import validate_phase
    validate_phase(phase_policy, phase_policy['phase'])
    generation_id = response.get('id')
    if not isinstance(generation_id, str) or not generation_id: raise ValueError('generation ID missing')
    return _http('GET', '/api/v1/generation?' + urlencode({'id': generation_id}), os.environ.get('OPENROUTER_API_KEY'))
