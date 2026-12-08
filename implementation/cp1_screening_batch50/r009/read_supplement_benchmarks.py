"""Read only newly source-supported components, preserving literal raw field binding."""
import hashlib
from datetime import datetime, timezone
from initialize_closeout import ROOT, BATCH, OUT, read, save, sha

seal = OUT / 'SOURCE_DERIVED_SUPPLEMENT_SEAL.json'
seal_hash = sha(seal)
rows = read(seal)['units']
parents = {p['source_id']: p for p in read(BATCH / 'PARENT_PROJECTION.json')}
raw_root = ROOT / 'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
cache = {}; results = []
for row in rows:
    parent = parents[row['unit_id'].split('#')[0]]
    name = parent['source_file']
    if name not in cache:
        body = (raw_root / name).read_bytes()
        assert hashlib.sha256(body).hexdigest() == parent['raw_file_sha256']
        cache[name] = body.splitlines(keepends=True)
    line = cache[name][parent['raw_position'] - 1]
    assert hashlib.sha256(line).hexdigest() == parent['raw_line_sha256_including_delimiter']
    import json
    raw = json.loads(line)
    assert str(raw['id']) == str(parent['raw_id']) and raw['query'] == parent['original_query']
    mapped = raw['answer']; mapping = 'original single-component answer'
    k = row['component']
    fields = {f: raw[f] for f in ('asnwer1', 'asnwer2', 'answer1', 'answer2') if f in raw}
    if len(parent['component_ids']) > 1:
        if f'answer{k}' in raw: mapped = raw[f'answer{k}']; mapping = f'original answer{k} field, no swapping'
        elif f'asnwer{k}' in raw: mapped = raw[f'asnwer{k}']; mapping = f'original asnwer{k} field, no swapping'
        elif isinstance(mapped, list) and len(mapped) == len(parent['component_ids']):
            mapped = mapped[k - 1]; mapping = 'raw array in previously registered component order'
        else: mapped = None; mapping = 'original component binding unclear'
    results.append({'unit_id': row['unit_id'], 'batch_rank': row['batch_rank'],
        'independent_answer': row['answer'], 'raw_parent_answer': raw['answer'],
        'original_component_fields': fields, 'mapped_component_answer': mapped,
        'mapping_method': mapping, 'raw_file_sha256': parent['raw_file_sha256'],
        'raw_line_sha256': parent['raw_line_sha256_including_delimiter'],
        'source_seal_sha256': seal_hash, 'read_after_source_seal': True,
        'benchmark_used_to_resolve_scope_or_eligibility': False})
assert sha(seal) == seal_hash
save('SUPPLEMENT_BENCHMARK_READ.json', {'read_utc': datetime.now(timezone.utc).isoformat(),
    'source_seal_sha256': seal_hash, 'only_source_supported_components_read': True, 'units': results})
print(json.dumps(results, ensure_ascii=False, indent=2))
