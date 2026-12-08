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
    return {**identity, 'requested_model': requested, 'required_canonical_slug': slug, 'metadata': metadata}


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


def post(wire, role, request_id, phase_policy):
    from run_gate import validate_phase
    validate_phase(phase_policy, phase_policy['phase'])
    if phase_policy['phase'] == 'PROVIDER_PROBE_ONLY' and not request_id.startswith('probe-'):
        raise ValueError('probe phase cannot dispatch a real observation')
    cost_bound(wire, role)
    return _http('POST', '/api/v1/chat/completions', os.environ.get('OPENROUTER_API_KEY'), canonical(wire), request_id)


def generation_details(response, phase_policy):
    from run_gate import validate_phase
    validate_phase(phase_policy, phase_policy['phase'])
    generation_id = response.get('id')
    if not isinstance(generation_id, str) or not generation_id: raise ValueError('generation ID missing')
    return _http('GET', '/api/v1/generation?' + urlencode({'id': generation_id}), os.environ.get('OPENROUTER_API_KEY'))
