"""Seal source-derived additions before restricted raw benchmark comparison."""
from datetime import datetime, timezone
from initialize_closeout import BATCH, OUT, read, save, sha
from supplemental_definitions import SPECS, GAPS

units = read(BATCH / 'REVIEW_ASSISTANT_RECORDS.json')['units']
received = {r['unit_id']: r for r in read(BATCH / 'followup_20261014_r001/HUMAN_REVIEW_RECEIPT.json')['units_received']}
lookup = {(u['rank'] - 50, u['ordinal']): u for u in units}
additions = []
for rank, ordinal, answer, wording, stratum, scope, keys, locator in SPECS:
    old = lookup[rank, ordinal]
    assert received[old['unit_id']]['human_decision'] == '可采纳'
    additions.append({'unit_id': old['unit_id'], 'batch_rank': rank, 'component': ordinal,
        'conclusion': '可采纳', 'answer': answer, 'proposed_wording': wording,
        'stratum': stratum, 'scope': scope, 'source_keys': keys, 'locator': locator,
        'owner_clarification': received[old['unit_id']]['human_note'],
        'source_examination_attestation_reused_if_no_material_scope_change': True,
        'truth_not_derived_from_raw_benchmark': True})
gaps = [{'unit_id': lookup[key]['unit_id'], 'batch_rank': key[0], 'component': key[1], **value} for key, value in GAPS.items()]
save('SOURCE_DERIVED_SUPPLEMENT_SEAL.json', {'created_utc': datetime.now(timezone.utc).isoformat(),
    'version': 'cp1-next150-closeout-source-derived-supplement-r009',
    'trusted_unblinded_controller': True,
    'independence_claim_limit': 'Original human notes and this chat could already contain answers. This records source-derived propositions before this revision opens the raw benchmark; it does not claim a historically blind chat.',
    'units': additions, 'gaps': gaps})
print({'sealed_source_supported_additions': len(additions), 'material_gaps': len(gaps),
       'seal_sha256': sha(OUT / 'SOURCE_DERIVED_SUPPLEMENT_SEAL.json')})
