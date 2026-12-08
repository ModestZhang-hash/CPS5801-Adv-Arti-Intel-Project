import copy
from types import SimpleNamespace
MODELS={'gpt-4.1-mini-2025-04-14': 'openai/gpt-4.1-mini', 'gpt-4.1-2025-04-14': 'openai/gpt-4.1'}
accepted=SimpleNamespace(ROUTING={'only': ['openai'], 'order': ['openai'], 'allow_fallbacks': False, 'require_parameters': True, 'data_collection': 'deny'})
def map_body(body):
    wire = copy.deepcopy(body)
    if wire.get('model') not in MODELS or 'seed' in wire:
        raise ValueError('unapproved model or model seed')
    for key, value in [('n', 1), ('store', False), ('frequency_penalty', 0), ('presence_penalty', 0)]:
        if key in wire and wire[key] != value:
            raise ValueError('unaccepted parameter: ' + key)
        wire.pop(key, None)
    if set(wire) - {'model', 'messages', 'max_completion_tokens', 'temperature', 'top_p', 'stream', 'response_format'}:
        raise ValueError('unexpected request field')
    wire['model'] = MODELS[wire['model']]
    wire['max_tokens'] = wire.pop('max_completion_tokens')
    wire['stream'] = False
    wire['provider'] = copy.deepcopy(accepted.ROUTING)
    return wire
