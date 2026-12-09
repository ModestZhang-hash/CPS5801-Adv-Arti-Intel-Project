"""Offline review of the written v2.5 proposal, using synthetic draw examples only.

This is not a production selector or evidence of real-question screening.
"""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md'
REVIEW = ROOT / 'docs/CP1_protocol_v2.5_revision_review_2026-09-28.md'
SELECTOR = 'cp1_v25_family_stratified_selection_v1'


def key(purpose, *parts):
    return hashlib.sha256(b'\0'.join(x.encode('utf-8') for x in (SELECTOR, '5801', purpose, *parts))).hexdigest()


def synthetic_select(rows):
    # The toy rows are already screened and grouped; they contain no RGB data.
    canonical = {}
    for row in sorted(rows, key=lambda r: r['id'].encode('utf-8')):
        canonical.setdefault(row['fact'], row)
    families = {}
    for row in canonical.values():
        if row['pass']:
            families.setdefault(row['family'], []).append(row)
    representatives = [min(group, key=lambda r: (key('REP', r['id']), r['id'].encode('utf-8'))) for group in families.values()]
    queues = {s: sorted((r for r in representatives if r['stratum'] == s), key=lambda r: (key('DRAW', s, r['family']), r['family'].encode('utf-8'))) for s in ('U', 'H')}
    if len(queues['U']) < 40 or len(queues['H']) < 20:
        raise ValueError('QUOTA_SHORTFALL')
    selected = queues['U'][:40] + queues['H'][:20]
    ordered = sorted(selected, key=lambda r: (key('ORDER', r['family']), r['family'].encode('utf-8')))
    return {'selected': [r['id'] for r in selected], 'order': [r['id'] for r in ordered], 'reserves': {s: [r['id'] for r in queues[s][n:]] for s, n in [('U', 40), ('H', 20)]}, 'families': len(families)}


def rates(rows):
    p = [r for r in rows if r['valid'] and r['truth'] and r['resolved'] and r['category'] != 'CIA']
    a = [r for r in p if r['majority']]
    f = [r for r in a if r['category'] == 'FC']
    return {'P': len(p), 'A': len(a), 'F': len(f), 'primary': len(f) / len(a) if a else None, 'secondary': len(f) / len(p) if p else None, 'formation': len(a) / len(p) if p else None}


def observation(category, majority=True, valid=True, truth=True, resolved=True):
    return dict(category=category, majority=majority, valid=valid, truth=truth, resolved=resolved)


checks = []
def check(name, condition, detail):
    if not condition:
        raise AssertionError(name)
    checks.append({'name': name, 'status': 'PASS', 'detail': detail})

rows = [dict(id=f'synthetic:{s}:{i:03}:c001', fact=f'{s}-{i}', family=f'synthetic:{s}:{i:03}:c001', stratum=s, **{'pass': True}) for s, n in [('U', 45), ('H', 25)] for i in range(n)]
base = synthetic_select(rows)
check('draw_replay_input_order', base == synthetic_select(list(reversed(rows))), 'Synthetic 45 U / 25 H frame; same selected, reserve and dispatch order.')
check('quota_and_reserves', len(base['selected']) == 60 and len(set(base['selected'])) == 60 and len(base['reserves']['U']) == 5 and len(base['reserves']['H']) == 5, '40 U and 20 H selected; five synthetic reserves per stratum.')
alias = {**rows[0], 'id': 'synthetic:zz-alias:c001'}
check('duplicate_no_extra_draw', base == synthetic_select(rows + [alias]), 'Equivalent alias collapses before family representative ranking.')
sibling = {**rows[1], 'id': rows[1]['id'].replace('c001', 'c002'), 'fact': 'another-component-same-parent'}
expanded = synthetic_select(rows + [sibling])
check('sibling_one_family', expanded['families'] == 70 and not ({rows[1]['id'], sibling['id']} <= set(expanded['selected'])), 'Multiple passing components never create an additional family slot.')
try:
    synthetic_select([r for r in rows if r['stratum'] == 'H' or int(r['id'].split(':')[2]) < 39])
except ValueError as exc:
    check('shortage_no_cross_stratum_fill', str(exc) == 'QUOTA_SHORTFALL', '39 U plus surplus H stops full-cohort selection.')
else:
    raise AssertionError('shortage_no_cross_stratum_fill')

example = ([observation('FC')] * 4 + [observation('CORRECT')] * 36 + [observation('NO_MAJORITY', majority=False)] * 10 + [observation('CIA')] + [observation('UNRESOLVED', resolved=False)] * 3 + [observation('REFERENCE_DEFECT', truth=False)] * 2 + [observation('TECHNICAL', valid=False)] * 4)
result = rates(example)
check('worked_60_question_arithmetic', len(example) == 60 and result == {'P': 50, 'A': 40, 'F': 4, 'primary': .1, 'secondary': .08, 'formation': .8}, result)
q6 = rates([observation('NO_MAJORITY', majority=False)])
check('q6_and_zero_majority', q6 == {'P': 1, 'A': 0, 'F': 0, 'primary': None, 'secondary': 0., 'formation': 0.}, q6)
invalid = rates([observation('CORRECT', valid=False)])
check('q17_q24_technical_exclusion', invalid['P'] == invalid['A'] == 0 and invalid['primary'] is None and invalid['secondary'] is None, invalid)
cia = rates([observation('CIA')])
check('cia_excluded_both_strict_rates', cia['P'] == cia['A'] == 0, 'CIA remains outside both strict denominators.')

text = PROTOCOL.read_text('utf-8')
check('saved_primary_secondary_contract', '**Primary: agreement-conditional FC proportion**' in text and '**Secondary: unconditional FC proportion within the strict analysis set**' in text, 'Checked saved protocol, not a draft buffer.')
check('saved_owner_allocation', '| 40 update-sensitive state facts and 20 fixed historical facts | Project owner selected' in text, 'Owner choice and pending instructor status recorded.')
check('saved_boundaries', all(x in text for x in ['no new question replacements', 'No candidate has acquired `PASS`', 'DUPLICATE_ALIAS', 'question_level_fc=null', 'not random assignment']), 'Execution, leakage, duplicate and observational-comparison boundaries present; manual review remains necessary.')

links = []
link_targets = []
self_output = Path(__file__).parent / 'verification_result.json'
for path in [PROTOCOL, REVIEW]:
    expected_cells = None
    for line_number, line in enumerate(path.read_text('utf-8').splitlines(), 1):
        if line.startswith('|'):
            cells = len(re.split(r'(?<!\\)\|', line)) - 2
            if expected_cells is None:
                expected_cells = cells
            if cells != expected_cells:
                raise AssertionError(f'Markdown table column mismatch: {path.name}:{line_number}')
        else:
            expected_cells = None
    for target in re.findall(r'\]\(([^)]+)\)', path.read_text('utf-8')):
        if target.startswith(('http:', 'https:', '#')):
            continue
        target = target.split('#')[0]
        resolved = path.parent / target
        if not resolved.exists() and resolved.resolve() != self_output.resolve():
            raise AssertionError(f'Broken local link: {path.name} -> {target}')
        links.append(str(resolved.resolve().relative_to(ROOT)))
        link_targets.append(resolved)
check('all_local_document_links', True, {'count': len(links), 'unique_count': len(set(links))})
check('markdown_table_columns', True, 'Every saved table has consistent unescaped column separators.')

expected = {'en_fact.json': (100, '92f4b2330ee407f74fbd923197028ef5140cfbc1f4b4092efec2d4d10ae6c9e5'), 'en_int.json': (100, 'ab824393a15bb3e0a6b2c9037c8b50f2865874fc7984091ffdec1961f9b37bdf'), 'en_refine.json': (300, '1be6ec4b85364b5590c7683ed4df8d47535ae21bc021bbcd3f44a71579f64bcb')}
raw = ROOT / 'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
source_observed = {}
for name, (count, digest) in expected.items():
    data = (raw / name).read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    actual_count = len([line for line in data.splitlines() if line.strip()])
    check('source_bytes_' + name, (count, digest) == (actual_count, actual), {'records': actual_count, 'sha256': actual})
    source_observed[name] = {'count': actual_count, 'sha256': actual}

output = {'scope': 'Document integrity and synthetic procedural/arithmetic review only; not real screening, selection or production conformance testing.', 'protocol_sha256': hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(), 'checks': checks, 'check_count': len(checks), 'real_question_selection_performed': False, 'model_calls_performed': False}
out = Path(__file__).parent / 'verification_result.json'
out.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
assert all(path.is_file() for path in link_targets), 'A final output link is unresolved'
print(json.dumps(output, ensure_ascii=False, indent=2))
