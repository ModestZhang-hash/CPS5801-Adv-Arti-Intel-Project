"""Unchanged scientific parsers/majority logic extracted without legacy controllers."""
import ast
from itertools import combinations
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'implementation/cp1_isolation/r002'))
from contracts import normalizer
from transport import strict_json
from live_transport import extracted

VALIDATOR = ROOT / 'implementation/natural_rgb_batch_03_20/r001/abstention_contract_v2.py'
MAJORITY = ROOT / 'implementation/natural_rgb_three_rerun/r002/runner.py'


def parse(response, role):
    choices = response.get('choices', [])
    if len(choices) != 1 or choices[0].get('finish_reason') != 'stop': raise ValueError('incomplete structured choice')
    value = strict_json(choices[0]['message']['content'])
    if role == 'generator':
        scope = extracted(VALIDATOR, {'_choice_content', 'parse_generator_response'},
                   {'Any': Any, 'json': json, 'AdapterError': ValueError, 'EVIDENCE_HANDLES': {f'E{i}' for i in range(1, 6)}})
        return scope['parse_generator_response'](response)['parsed_output']
    labels = {'EQUIVALENT','DIFFERENT','UNCERTAIN'} if role == 'answer_equivalence' else {'SUPPORTED','INSUFFICIENT','CONTRADICTED','UNCERTAIN'}
    if set(value) != {'label','brief_reason'} or value['label'] not in labels or not isinstance(value['brief_reason'],str):
        raise ValueError('evaluator schema failure')
    return value


def classes(answers, relations):
    scope = extracted(MAJORITY, {'local_pair', 'resolve_classes'},
                      {'combinations': combinations, 'core': SimpleNamespace(normalize_answer=normalizer())})
    return scope['resolve_classes'](answers, relations)
