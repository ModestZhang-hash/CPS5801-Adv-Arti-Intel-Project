"""Fixed-route HTTP transport. No redirects, implicit proxies or automatic retries."""
import http.client
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r001'))
from payloads import BoundaryError, canonical

PRODUCTION_HOST = 'openrouter.ai'
COMPLETION_PATH = '/api/v1/chat/completions'
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result: raise BoundaryError('duplicate JSON key')
            result[key] = value
        return result
    def bad(value): raise BoundaryError('non-finite JSON')
    try:
        value = json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)
    except (UnicodeError, ValueError) as exc:
        raise BoundaryError('invalid JSON object') from exc
    if not isinstance(value, dict): raise BoundaryError('JSON object required')
    return value


def _exchange(wire, host, port, tls, token=None):
    # Both routes use this exact serializer and HTTP POST implementation.
    payload = canonical(wire)
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
    if token is not None:
        if not isinstance(token, str) or not token.strip() or '\r' in token or '\n' in token:
            raise BoundaryError('invalid provider credential')
        headers['Authorization'] = 'Bearer ' + token
    connection = (http.client.HTTPSConnection if tls else http.client.HTTPConnection)(host, port, timeout=30)
    try:
        connection.request('POST', COMPLETION_PATH, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES: raise BoundaryError('provider response exceeds limit')
        if response.status != 200:
            # Do not expose error bodies, headers, credentials or answer text.
            raise BoundaryError(f'transport HTTP status {response.status}; no redirect or retry')
        return strict_json(raw)
    finally:
        connection.close()


def send_synthetic(wire, url):
    parsed = urlsplit(url)
    if (parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or parsed.username is not None or
        parsed.password is not None or parsed.path != COMPLETION_PATH or parsed.query or parsed.fragment or parsed.port is None):
        raise BoundaryError('synthetic route must be the exact loopback completion path')
    return _exchange(wire, '127.0.0.1', parsed.port, False)


def require_live_activation(activation):
    # Preparation authority is never converted into run authority by a JSON flag.
    raise BoundaryError('real dispatch locked in preparation release; final manifests, fresh actual-entry gate and separate run authorization required')


def send_live(wire, activation):
    require_live_activation(activation)
    # A later reviewed activation release must satisfy the gate above before
    # this fixed production route can read a credential or open a connection.
    return _exchange(wire, PRODUCTION_HOST, 443, True, os.environ['OPENROUTER_API_KEY'])
