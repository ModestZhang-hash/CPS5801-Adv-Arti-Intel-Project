"""One role invocation inside a credential-free, network-free AppContainer."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from container_worker import token_identity
from payloads import BoundaryError, Engine, digest, exact
from transport import strict_json
import json


def main():
    identity = token_identity()  # ordinary-process execution always fails
    source, target = map(Path, sys.argv[1:3])
    job = strict_json(source.read_bytes())
    exact(job, {'request_id', 'role', 'slot', 'fields', 'expected_fields_sha256'})
    if digest(job['fields']) != job['expected_fields_sha256']:
        raise BoundaryError('role fields hash mismatch')
    engine = Engine(Path(__file__).parent / 'artifacts')
    wire = engine.wire(job['role'], job['fields'], job['slot'])
    result = {'request_id': job['request_id'], 'role': job['role'], 'slot': job['slot'],
              'fields_sha256': digest(job['fields']), 'identity': identity, 'wire': wire, 'wire_sha256': digest(wire)}
    with target.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)


if __name__ == '__main__': main()
