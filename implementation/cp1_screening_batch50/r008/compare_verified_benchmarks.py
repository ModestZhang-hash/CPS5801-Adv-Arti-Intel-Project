"""Read only the four source-derived accepted recommendations, after their decision seal."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from receive_review import ROOT, BASE, OUT

def sha(data): return hashlib.sha256(data).hexdigest()

seal = OUT / 'INDEPENDENT_FOLLOWUP_DECISIONS.json'
decision_hash = sha(seal.read_bytes())
decisions = json.loads(seal.read_text(encoding='utf-8'))['units']
parents = {p['source_id']: p for p in json.loads((BASE / 'PARENT_PROJECTION.json').read_text(encoding='utf-8'))}
raw_root = ROOT / 'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
rows = []
for decision in decisions:
    if decision['conclusion'] != '可采纳': continue
    sid = decision['unit_id'].split('#')[0]; p = parents[sid]
    body = (raw_root / p['source_file']).read_bytes()
    assert sha(body) == p['raw_file_sha256']
    line = body.splitlines(keepends=True)[p['raw_position'] - 1]
    assert sha(line) == p['raw_line_sha256_including_delimiter']
    raw = json.loads(line)
    assert str(raw['id']) == str(p['raw_id']) and raw['query'] == p['original_query']
    ordinal = decision['component']
    mapping = 'single component raw answer'
    mapped = raw['answer']
    component_fields = {k: raw[k] for k in ('asnwer1', 'asnwer2', 'answer1', 'answer2') if k in raw}
    if len(p['component_ids']) > 1:
        key = 'answer' + str(ordinal)
        typo = 'asnwer' + str(ordinal)
        if key in raw: mapped = raw[key]; mapping = 'original ' + key + ' field, no swapping'
        elif typo in raw: mapped = raw[typo]; mapping = 'original ' + typo + ' field, no swapping'
        elif isinstance(mapped, list) and len(mapped) == len(p['component_ids']):
            mapped = mapped[ordinal - 1]; mapping = 'raw array in registered original component order'
        else: mapped = None; mapping = 'BENCHMARK_UNCLEAR: original component mapping unavailable'
    row = {'unit_id': decision['unit_id'], 'independent_answer': decision['answer'],
           'original_query': raw['query'], 'raw_parent_answer': raw['answer'],
           'original_component_fields': component_fields, 'mapped_component_answer': mapped,
           'mapping_method': mapping, 'raw_file_sha256': p['raw_file_sha256'],
           'raw_line_sha256': p['raw_line_sha256_including_delimiter'],
           'decision_seal_sha256': decision_hash, 'read_after_this_source_derived_decision_seal': True,
           'benchmark_used_to_resolve_scope_or_change_recommendation': False,
           'note': 'This controller was already unblinded by the human form; no claim that its entire chat had never seen benchmark material.'}
    rows.append(row)
assert len(rows) == 4 and sha(seal.read_bytes()) == decision_hash
record = {'read_utc': datetime.now(timezone.utc).isoformat(), 'independent_decision_sha256': decision_hash,
          'scope': 'Four verified recommendations only; no other record truth processed', 'units': rows}
with (OUT / 'BENCHMARK_READ_AFTER_DECISION_SEAL.json').open('x', encoding='utf-8') as stream:
    json.dump(record, stream, ensure_ascii=False, indent=2)
print(json.dumps(rows, ensure_ascii=False, indent=2))
