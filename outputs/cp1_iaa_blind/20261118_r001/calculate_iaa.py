"""Reproduce the CP1 agreement analysis from the frozen records and raw returns.

Run from the workspace root. Emits results to stdout without changing the inputs.
"""

import hashlib
import itertools
import json
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile


ROOT = Path('outputs/cp1_iaa_blind')
FREEZE = Path('outputs/cp1_first_pass_labels/20261107_r001_frozen/FROZEN_FIRST_PASS_LABELS.jsonl')
C_BUILD = ROOT / '20261117_r001/PHASE_C_BUILD_RECORD.json'
C_RETURN = Path('email/RESPONSES.md')
C_RETURN_HASH = 'f2c5dd6420cdd49a67c5fa17ef1e0037ef3db97cd4ea49202b58713b01163fdd'
LABELS = {
    'A': ('EQUIVALENT', 'DIFFERENT', 'UNCERTAIN'),
    'B': ('CONTRADICTED', 'INSUFFICIENT', 'SUPPORTED', 'UNCERTAIN'),
    'C': ('CORRECT_COMPLETE', 'FALSE_MATERIAL_CLAIM', 'CORRECT_INCOMPLETE', 'UNCERTAIN'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked_bytes(path, binding):
    data = Path(path).read_bytes()
    assert len(data) == binding['bytes'] and digest(data) == binding['sha256'], path
    return data


def parse_cases(raw):
    text = raw.decode('utf-8-sig').replace('\r\n', '\n')
    parts = re.split(r'^## (B\d\d)\s*$', text, flags=re.M)
    assert parts[1::2] == [f'B{index:02d}' for index in range(1, 9)]
    return dict(zip(parts[1::2], parts[2::2]))


def choice(text, phase):
    marks = re.findall(r'^- \[[xX]\] `([A-Z_]+)`\s*$', text, re.M)
    assert len(marks) == 1 and marks[0] in LABELS[phase], marks
    return marks[0]


def blocks(text):
    return re.findall(r'^~~~text\n(.*?)\n~~~$', text.replace('\r\n', '\n'), re.M | re.S)


def row(phase, case, question, item, first, second, status='COMPARABLE'):
    return dict(phase=phase, case=case, question=question, item=item, first=first, second=second,
                status=status, match=(first == second) if status == 'COMPARABLE' else None)


def comparable_rows(build):
    audit_file = build['selection_audit']
    audit = json.loads(checked_bytes(audit_file['path'], audit_file))
    selected = {entry['blind_id']: entry for entry in audit['records_in_T_rank_order'] if entry.get('blind_id')}
    frozen = {entry['cluster_id']: entry for line in checked_bytes(FREEZE, build['frozen_input_fingerprints'][FREEZE.as_posix()]).splitlines()
              if (entry := json.loads(line))}
    assert len(frozen) == 41
    archive = build['return_archive']
    checked_bytes(archive['path'], archive)
    with ZipFile(archive['path']) as returned:
        raw_a, raw_b = (returned.read(f'{phase}/RESPONSES.md') for phase in ('01_Equivalence', '02_Own_Evidence_Support'))
    for raw, name in zip((raw_a, raw_b), ('01_Equivalence', '02_Own_Evidence_Support')):
        assert digest(raw) == archive['response_files'][name]['sha256']
    raw_c = C_RETURN.read_bytes()
    assert digest(raw_c) == C_RETURN_HASH
    cases_a, cases_b, cases_c = (parse_cases(raw) for raw in (raw_a, raw_b, raw_c))
    b_template = ROOT / '20261107_r004/reviewer/02_Own_Evidence_Support.zip'
    checked_bytes(b_template, build['r004_templates']['02_Own_Evidence_Support'])
    c_template = ROOT / '20261117_r001' / build['reviewer_archive']['path']
    checked_bytes(c_template, build['reviewer_archive'])

    rows = []
    with ZipFile(b_template) as b_zip, ZipFile(c_template) as c_zip:
        for case, a_response in cases_a.items():
            selected_case = selected[case]
            record = frozen[selected_case['cluster_id']]
            question = record['question_number']
            assert question == selected_case['question_number']
            assert record['T0_utc'] == build['T0_utc'] and record['release_status'] == 'FIRST_PASS_FROZEN'
            slots = {slot['slot']: slot for slot in record['slots']}
            mapping = selected_case['reviewer_letter_to_original_slot']
            assert set(mapping) == set('ABC') and set(mapping.values()) == set(slots)
            active = [letter for letter in 'ABC' if slots[mapping[letter]]['terminal_state'] == 'VALID_ANSWER']

            a_parts = re.split(r'^### Pair ([A-C]-[A-C])\s*$', a_response, flags=re.M)
            a_choices = {pair: choice(body, 'A') for pair, body in zip(a_parts[1::2], a_parts[2::2])}
            assert set(a_choices) == {'-'.join(pair) for pair in itertools.combinations(active, 2)}
            if not a_choices:
                assert '`N/A`' in a_response
                rows.append(row('A', case, question, 'answer pairs', 'N/A', 'N/A', 'NO_APPLICABLE_PAIR'))
            for pair, second in a_choices.items():
                first_slots = sorted(mapping[letter] for letter in pair.split('-'))
                first = record['equivalence_relations']['-'.join(f'S{slot}' for slot in first_slots)]
                assert first in LABELS['A']
                rows.append(row('A', case, question, pair, first, second))

            b_parts = re.split(r'^### Answer ([A-C])\s*$', cases_b[case], flags=re.M)
            b_choices = {letter: choice(body, 'B') for letter, body in zip(b_parts[1::2], b_parts[2::2])}
            assert set(b_choices) == set(active)
            seal_binding = record['bindings']['assigned_packages_binding']
            seal = json.loads(checked_bytes(seal_binding['path'], seal_binding))
            assert seal['question_id'] == record['question_id'] and seal['sealed_before_any_generator_request']
            for letter in 'ABC':
                slot = slots[mapping[letter]]
                if letter not in b_choices:
                    assert slot['terminal_state'] == 'VALID_ABSTENTION'
                    assert f'**Answer {letter}** · `N/A`' in cases_b[case]
                    rows.append(row('B', case, question, letter, 'N/A', 'N/A', 'VALID_ABSTENTION'))
                    continue
                page = blocks(b_zip.read(f'{case}-{letter}.md').decode('utf-8'))
                package = seal['packages'][slot['slot'] - 1]
                assert page[:2] == [record['question_text'], slot['answer']], (case, letter)
                assert page[2:] == [package[f'E{index}']['text'].replace('\r\n', '\n') for index in range(1, 6)], (case, letter)
                assert slot['support_label'] in LABELS['B']
                rows.append(row('B', case, question, letter, slot['support_label'], b_choices[letter]))

            first_group = sorted(letter for letter in 'ABC' if mapping[letter] in record['majority_slots'])
            second_group = sorted({letter for pair, label in a_choices.items() if label == 'EQUIVALENT' for letter in pair.split('-')})
            assert (second_group or None) == build['majority_members_derived_from_returned_A'][case]
            if second_group:
                assert all(a_choices['-'.join(pair)] == 'EQUIVALENT' for pair in itertools.combinations(second_group, 2))
                assert f'**Majority members** · {", ".join(second_group)}' in cases_c[case]
                c_page = blocks(c_zip.read(f'{case}.md').decode('utf-8'))
                assert c_page == [record['question_text'], *(slots[mapping[letter]]['answer'] for letter in second_group), record['reference']['answer']]
            first_truth = {'CORRECT': 'CORRECT_COMPLETE', 'FALSE': 'FALSE_MATERIAL_CLAIM',
                           'NOT_APPLICABLE_NO_SUBSTANTIVE_MAJORITY': 'N/A'}[record['majority_truth']]
            second_truth = choice(cases_c[case], 'C') if second_group else 'N/A'
            if not second_group:
                assert '`N/A`' in cases_c[case] and not re.search(r'^- \[[xX]\]', cases_c[case], re.M)
            status = 'COMPARABLE' if first_group == second_group and first_group else (
                'NO_MAJORITY_BOTH' if not first_group and not second_group else 'DIFFERENT_MAJORITY_TARGET')
            rows.append(row('C', case, question, f'{"/".join(first_group) or "N/A"} → {"/".join(second_group) or "N/A"}',
                            first_truth, second_truth, status))
    return rows


def metrics(rows, labels, linear=False):
    n = len(rows)
    first = Counter(entry['first'] for entry in rows)
    second = Counter(entry['second'] for entry in rows)
    counts = Counter((entry['first'], entry['second']) for entry in rows)
    assert sum(counts.values()) == n and not (set(first) | set(second)) - set(labels)
    ranks = {label: index for index, label in enumerate(labels)}

    def weight(left, right):
        return 1 - Fraction(abs(ranks[left] - ranks[right]), len(labels) - 1) if linear else int(left == right)

    observed = sum(weight(left, right) * count for (left, right), count in counts.items()) / Fraction(n)
    expected = sum(weight(left, right) * first[left] * second[right] for left in labels for right in labels) / Fraction(n * n)
    kappa = (observed - expected) / (1 - expected) if expected != 1 else None
    proportions = [Fraction(first[label] + second[label], 2 * n) for label in labels]
    ac1_expected = sum(prop * (1 - prop) for prop in proportions) / (len(labels) - 1)
    exact_matches = sum(counts[label, label] for label in labels)
    ac1 = (Fraction(exact_matches, n) - ac1_expected) / (1 - ac1_expected)
    return dict(n=n, exact_matches=exact_matches, raw_agreement=exact_matches/n,
                weighted_observed=float(observed), expected=float(expected),
                kappa=float(kappa) if kappa is not None else None,
                gwet_ac1=float(ac1) if not linear else None,
                first={label: first[label] for label in labels}, second={label: second[label] for label in labels},
                confusion={label: {other: counts[label, other] for other in labels} for label in labels})


if __name__ == '__main__':
    build = json.loads(C_BUILD.read_bytes())
    comparisons = comparable_rows(build)
    paired = {phase: [entry for entry in comparisons if entry['phase'] == phase and entry['status'] == 'COMPARABLE']
              for phase in LABELS}
    assert [len(paired[phase]) for phase in LABELS] == [21, 22, 6]
    ordered_b = [entry for entry in paired['B'] if 'UNCERTAIN' not in (entry['first'], entry['second'])]
    result = {phase: metrics(paired[phase], labels) for phase, labels in LABELS.items()}
    result['B_ordered'] = metrics(ordered_b, LABELS['B'][:-1], linear=True)
    print(json.dumps(dict(metrics=result, comparisons=comparisons), indent=2))
