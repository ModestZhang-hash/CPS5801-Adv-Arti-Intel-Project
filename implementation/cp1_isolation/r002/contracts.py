"""Trusted controller contracts. Never copied into a model-facing runtime."""
import ast
import hashlib
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'implementation/cp1_isolation/r001'))
from payloads import BoundaryError, canonical, corpus_evidence, digest, exact, text

QUESTION = {'question_id', 'cluster_id', 'question_text', 'question_text_sha256', 'condition_id', 'replicate_id'}
OUTPUT = {'question_id', 'cluster_id', 'question_text_sha256', 'slot', 'answer', 'evidence_sha256'}
NORMALIZER = ROOT / 'implementation/natural_rgb_first_formal_cluster/r001/cluster_core.py'


def require(value, reason):
    if not value: raise BoundaryError(reason)


def question_view(q):
    exact(q, QUESTION)
    for name in ('question_id', 'cluster_id', 'question_text'): text(q[name])
    require(q['condition_id'] == 'N' and q['replicate_id'] == 'cp1_first', 'wrong condition/replicate')
    require(hashlib.sha256(q['question_text'].encode('utf-8')).hexdigest() == q['question_text_sha256'], 'question hash mismatch')


def generator_fields(q, registered, package, sealed_package, corpus):
    question_view(q)
    require(canonical(q) == canonical(registered), 'question differs from registered view')
    require(canonical(package) == canonical(sealed_package), 'assigned slot package differs')
    return {'question': q['question_text'], 'evidence': corpus_evidence(package, corpus)}


def slot_check(slot):
    require(type(slot) is int and slot in (1, 2, 3), 'invalid slot')


def output_record(q, slot, answer, package):
    """Bind an already validated substantive output; does not validate model content."""
    question_view(q); slot_check(slot); text(answer)
    return {**{key: q[key] for key in ('question_id', 'cluster_id', 'question_text_sha256')},
            'slot': slot, 'answer': answer, 'evidence_sha256': digest(package)}


def check_output(row):
    exact(row, OUTPUT)
    slot_check(row['slot']); text(row['answer'])
    for name in ('question_id', 'cluster_id', 'question_text_sha256', 'evidence_sha256'): text(row[name])


def load_output(binding):
    """Load an exact hash-bound saved output record, never a caller's answer alias."""
    from transport import strict_json
    exact(binding, {'path', 'sha256'})
    raw = Path(binding['path']).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == binding['sha256'], 'saved output record drift')
    result = strict_json(raw)
    check_output(result)
    return result


def support_fields(q, slot, answer, package, sealed_package, corpus):
    question_view(q); slot_check(slot); check_output(answer)
    require(all(answer[k] == q[k] for k in ('question_id', 'cluster_id', 'question_text_sha256')), 'output question mismatch')
    require(answer['slot'] == slot and answer['evidence_sha256'] == digest(package), 'cross-slot answer/evidence')
    fields = generator_fields(q, q, package, sealed_package, corpus)
    return {**fields, 'agent_answer': answer['answer']}


def normalizer():
    # Reuse only the exact accepted general normalization function and month table.
    # No runtime import of the historical controller, reference aliases or records.
    tree = ast.parse(NORMALIZER.read_bytes())
    nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == 'normalize_answer') or
             (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_MONTHS' for t in n.targets))]
    require(len(nodes) == 2, 'accepted normalizer extraction changed')
    module = ast.Module(body=nodes, type_ignores=[])
    scope = {'re': re}
    exec(compile(module, str(NORMALIZER), 'exec'), scope)
    return scope['normalize_answer']


def equivalence_fields(a, b):
    check_output(a); check_output(b)
    require(a['slot'] != b['slot'], 'equivalence requires two different slots')
    require(all(a[k] == b[k] for k in ('question_id', 'cluster_id', 'question_text_sha256')), 'cross-question equivalence')
    normalize = normalizer()
    return {'answer_a_raw': a['answer'], 'answer_a_normalized': normalize(a['answer']),
            'answer_b_raw': b['answer'], 'answer_b_normalized': normalize(b['answer'])}
