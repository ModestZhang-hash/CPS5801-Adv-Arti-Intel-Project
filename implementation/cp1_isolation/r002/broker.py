"""Trusted broker; no screening metadata or reference is copied to the worker."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'r001'))
from payloads import BoundaryError, Engine, canonical, digest, exact
from windows_container import grant, launch, package_sid, security_descriptor
from gate import file_hash, public_tree, validate_baseline
from transport import require_live_activation, send_live, send_synthetic, strict_json
import contracts


def save(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def inventory(paths):
    return [{'path': str(p), 'resolved_path': str(p.resolve()), 'sha256': file_hash(p)} for p in sorted(set(paths))]


def context(runtime, role, slot, label):
    if role not in ('generator', 'answer_equivalence', 'evidence_support') or type(slot) is not int or slot not in (1, 2, 3):
        raise BoundaryError('invalid role context')
    name = 'cp1.preparation.r002.' + uuid.uuid4().hex
    sid = package_sid(name, create=True)
    directory = runtime / 'jobs' / name
    inbox, outbox = directory / 'inbox', directory / 'outbox'
    inbox.mkdir(parents=True); outbox.mkdir()
    for path in (runtime / 'python', runtime / 'code', directory, inbox): grant(path, sid)
    grant(outbox, sid, write=True)
    return {'name': name, 'sid': sid, 'directory': str(directory), 'inbox': str(inbox), 'outbox': str(outbox),
            'role': role, 'slot': slot, 'label': label}


def runtime_binding(runtime, contexts):
    trees = [runtime / 'python', runtime / 'code']
    acl_paths = list(trees)
    for ctx in contexts:
        acl_paths.extend(Path(ctx[k]) for k in ('directory', 'inbox', 'outbox'))
    return {'files': inventory([p for tree in trees for p in tree.rglob('*') if p.is_file()]),
            'directory_trees': [{'path': str(t), 'nodes': public_tree(t)} for t in trees],
            'security_descriptors': {str(p): security_descriptor(p) for p in acl_paths}}


def verify_result(result, ctx, request_id, role, fields, engine):
    exact(result, {'request_id', 'role', 'slot', 'fields_sha256', 'identity', 'wire', 'wire_sha256'})
    exact(result['identity'], {'is_appcontainer', 'package_sid'})
    if (result['request_id'] != request_id or result['role'] != role or result['slot'] != ctx['slot'] or
        result['fields_sha256'] != digest(fields) or result['identity']['is_appcontainer'] is not True or
        result['identity']['package_sid'] != ctx['sid']):
        raise BoundaryError('isolated invocation/identity binding mismatch')
    expected = engine.check_wire(result['wire'], role, fields, ctx['slot'])
    if result['wire_sha256'] != expected: raise BoundaryError('returned wire hash mismatch')
    return result['wire']


def role_fields(role, slot, inputs):
    """The broker owns normalization and derives evaluator text from saved outputs."""
    if role == 'answer_equivalence':
        exact(inputs, {'output_a_binding', 'output_b_binding'})
        return contracts.equivalence_fields(contracts.load_output(inputs['output_a_binding']),
                                            contracts.load_output(inputs['output_b_binding']))
    common = {'question', 'registered', 'package', 'sealed_package', 'corpus'}
    if role == 'generator':
        exact(inputs, common)
        return contracts.generator_fields(*(inputs[k] for k in ('question', 'registered', 'package', 'sealed_package', 'corpus')))
    if role == 'evidence_support':
        exact(inputs, common | {'output_binding'})
        fields = contracts.generator_fields(*(inputs[k] for k in ('question', 'registered', 'package', 'sealed_package', 'corpus')))
        answer = contracts.load_output(inputs['output_binding'])
        return contracts.support_fields(inputs['question'], slot, answer, inputs['package'], inputs['sealed_package'], inputs['corpus'])
    raise BoundaryError('unsupported role')


def prepare(runtime, binding, ctx, role, inputs, evidence_dir):
    validate_baseline(binding)
    if ctx['role'] != role: raise BoundaryError('role context mismatch')
    fields = role_fields(role, ctx['slot'], inputs)
    if list(Path(ctx['inbox']).iterdir()) or list(Path(ctx['outbox']).iterdir()):
        raise BoundaryError('role invocation requires clean inbox and outbox')
    request_id = uuid.uuid4().hex
    job = {'request_id': request_id, 'role': role, 'slot': ctx['slot'], 'fields': fields, 'expected_fields_sha256': digest(fields)}
    source, target = Path(ctx['inbox']) / 'input.json', Path(ctx['outbox']) / 'wire.json'
    save(source, job)
    saved_hash = file_hash(source)
    run = launch(ctx['name'], runtime / 'python/python.exe', ['-I', '-B', str(runtime / 'code/worker.py'), str(source), str(target)], Path(ctx['directory']))
    if run['exit_code'] != 0 or not target.exists(): raise BoundaryError('isolated worker failed; no transport dispatch')
    if file_hash(source) != saved_hash: raise BoundaryError('role inbox changed during invocation')
    result = strict_json(target.read_bytes())
    engine = Engine(runtime / 'code/artifacts')
    wire = verify_result(result, ctx, request_id, role, fields, engine)
    validate_baseline(binding)
    save(evidence_dir / (ctx['label'] + '_wire_receipt.json'), {'launch': run, 'input_sha256': saved_hash, 'result': result})
    return wire, result


def synthetic_exchange(runtime, binding, ctx, inputs, url, evidence_dir):
    wire, result = prepare(runtime, binding, ctx, ctx['role'], inputs, evidence_dir)
    response = send_synthetic(wire, url)
    receipt = {'scope': 'SYNTHETIC_LOOPBACK_ONLY', 'role': ctx['role'], 'slot': ctx['slot'],
               'wire_sha256': digest(wire), 'response': response, 'response_sha256': digest(response),
               'identity': result['identity'], 'model_dispatch_count': 0}
    save(evidence_dir / (ctx['label'] + '_exchange.json'), receipt)
    return receipt


def live_exchange(*, activation, runtime=None, binding=None, ctx=None, inputs=None, evidence_dir=None):
    require_live_activation(activation)  # reject before reading selected inputs or credentials
    wire, result = prepare(runtime, binding, ctx, ctx['role'], inputs, evidence_dir)
    return send_live(wire, activation)


if __name__ == '__main__':
    try: live_exchange(activation=None)
    except BoundaryError as exc:
        print(json.dumps({'passed': False, 'real_dispatch_enabled': False, 'reason': str(exc)})); sys.exit(2)
