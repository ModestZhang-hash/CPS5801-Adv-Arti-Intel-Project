"""Translate the accepted CP1 register without altering its research decisions."""
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
WORK = Path(__file__).resolve().parent
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
SOURCE = BASE / 'consolidated_first250_20261017_r001'
OUT = BASE / 'consolidated_first250_english_20261017_r001'
STEM = 'CP1_First_250_Raw_Record_Processing_Register_English'
HAN = re.compile(r'[\u3400-\u9fff]')


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def relative(p):
    return p.relative_to(ROOT).as_posix()


def save(name, data):
    with (OUT/name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def link(p, label):
    return f'[{label}](<{p.resolve().as_posix()}>)'


def cell(s):
    if s is None:
        return 'Not recorded'
    if not isinstance(s, str):
        s = json.dumps(s, ensure_ascii=False)
    return s.replace('\\','\\\\').replace('|','\\|').replace('\r','').replace('\n',' / ')


def quote(s):
    if not isinstance(s, str):
        s = json.dumps(s, ensure_ascii=False)
    return '\n'.join('> '+line for line in s.splitlines())


def load_translations():
    catalog = read(WORK/'translation_catalog.json')
    translated = {}
    for i in range(1,4):
        assigned = read(WORK/f'translation_input_{i}.json')
        result = read(WORK/f'translation_output_{i}.json')
        assert set(result) == {r['id'] for r in assigned}
        for item in assigned:
            value = result[item['id']]
            assert isinstance(value,str) and value.strip() and not HAN.search(value), item['id']
            translated[item['source']] = value
    assert len(catalog) == len(translated) == 325
    return translated


def translated(x, mapping):
    if isinstance(x, str):
        if HAN.search(x):
            assert x in mapping, repr(x)
            return mapping[x]
        return x
    if isinstance(x, list):
        return [translated(v,mapping) for v in x]
    if isinstance(x, dict):
        return {translated(k,mapping):translated(v,mapping) for k,v in x.items()}
    return x


def make_payload(source, mapping):
    result = {
        'title': 'CP1 Processing Register for the First 250 Raw Records',
        'language': 'English', 'prepared_for': 'Instructor review',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'date_Asia_Shanghai': '2026-10-17',
        'source_register': relative(SOURCE/'CP1_first250_raw_record_processing_list.json'),
        'source_register_sha256': digest(SOURCE/'CP1_first250_raw_record_processing_list.json'),
        'translation_scope': 'English rendering of the accepted register. Historical human labels, later explicit human confirmations, and final closeout dispositions remain separate.',
        'T0_utc': source['T0_utc'], 'protocol_sha256': source['protocol_sha256'],
        'raw_record_count': source['raw_record_count'],
        'effective_component_count': source['effective_component_count'],
        'review_unit_count_including_zero_component': source['review_unit_count_including_zero_component'],
        'effective_component_status_counts': deepcopy(source['effective_component_status_counts']),
        'pending_formal_units': source['pending_formal_units'],
        'parent_processing_result_counts': {'all_adopted':118,'all_excluded':128,'partially_adopted':4},
        'full_frame_frozen': False, 'selection_performed': False,
        'real_dispatch_enabled': False, 'new_source_lookup_count':0,
        'batches': deepcopy(source['batches']), 'records': []}
    for original in source['records']:
        record = {k:deepcopy(original[k]) for k in [
            'processing_rank','batch','batch_local_rank','parent_id','original_query',
            'raw_provenance','effective_component_count','review_unit_count',
            'review_unit_status_counts','processing_closed','latest_closeout_revision','latest_closeout_state']}
        record['original_query'] = translated(record['original_query'],mapping)
        record['review_units'] = []
        for c in original['review_units']:
            latest = c['latest_explicit_human_review']
            unit = c['source_unit_verbatim']
            truth = c['accepted_truth_verbatim'] or {}
            entry = {
                'unit_id':c['unit_id'], 'zero_component':c['zero_component'],
                'received_human_review_english':translated(c['received_human_review_verbatim'],mapping),
                'latest_explicit_human_review_english': {
                    'decision':translated(latest['decision'],mapping), 'source_field':latest['field'],
                    'reviewer':latest['reviewer'], 'date':latest['date'],
                    'recorded_evidence_english':translated(latest['proof_verbatim'],mapping)},
                'closeout_conclusion_english':translated(c['closeout_conclusion_verbatim'],mapping),
                'closeout_conclusion_actor':translated(c['closeout_conclusion_actor_verbatim'],mapping),
                'formal_status':c['formal_status'],
                'processing_basis_english':translated(c['processing_basis_verbatim'],mapping),
                'accepted_question_wording':translated(truth.get('confirmed_wording',truth.get('question_wording')),mapping),
                'accepted_reference_answer':translated(truth.get('canonical_answer',truth.get('independent_answer')),mapping),
                'source_or_diagnostic_keys':unit.get('source_keys') or unit.get('diagnostic_evidence_keys') or truth.get('source_keys'),
                'accepted_source_links': [], 'human_evidence_references': [],
                'latest_unit_ledger':c['latest_unit_ledger'],
                'latest_unit_ledger_json_pointer':c['latest_unit_ledger_json_pointer'],
                'source_unit_record_sha256':unit['record_sha256']}
            for s in truth.get('sources') or []:
                url = s.get('url',s.get('requested_url'))
                if isinstance(url,str) and url.startswith(('https://','http://')):
                    entry['accepted_source_links'].append({'url':url,
                        'title':translated(s.get('title') or s.get('source_key') or 'Existing source',mapping)})
            for obj in [latest['proof_verbatim'],unit.get('human_primary_examination') or {},c['received_human_review_verbatim']]:
                for key in ['evidence_reference','receipt','received_review_reference','final_decision_reference']:
                    if isinstance(obj.get(key),str):
                        ref = {'field':key,'path':obj[key]}
                        if ref not in entry['human_evidence_references']:
                            entry['human_evidence_references'].append(ref)
            record['review_units'].append(entry)
        result['records'].append(record)
    assert not HAN.search(json.dumps(result,ensure_ascii=False))
    return result


def render(payload):
    lines = ['# CP1 Processing Register for the First 250 Raw Records', '',
        'Prepared for Instructor review | 17 October 2026', '',
        'This register covers original processing ranks 1 through 250 from the first three CP1 batches. All 250 raw parent records have completed batch closeout. It preserves the recorded human reviews, any subsequent explicit human confirmations, and the latest final dispositions as separate entries.', '',
        '## Scope and counting rules', '',
        '| Batch | Original ranks | Raw records | Effective components | PASS components | Excluded components | Latest closeout |',
        '| --- | --- | ---: | ---: | ---: | ---: | --- |']
    for batch in payload['batches']:
        n = batch['effective_component_status_counts']
        lines.append(f"| {batch['batch']} | {batch['ranks'][0]} to {batch['ranks'][1]} | {batch['raw_records']} | {batch['effective_components']} | {n.get('PASS',0)} | {n.get('EXCLUDED_PRE_RUN',0)} | {link(ROOT/batch['latest_state'],batch['latest_revision'])} |")
    lines += ['| Total | 1 to 250 | 250 | 298 | 145 | 153 | All three batches closed |', '',
        'Rank 36 is an excluded parent record with no effective component. It remains one of the 250 raw records and has a separate administrative review row. The register therefore contains 298 effective components and 299 review units when that zero-component exclusion row is included. No unit has a pending formal disposition.', '',
        'At the parent-record level, 118 records have all components adopted, 128 are fully excluded, and 4 have a mixture of adopted and excluded components. These parent-level summaries do not replace the individual component decisions.', '',
        'Batch 1 uses the final closeout dated 16 October 2026, including the PASS disposition for rank 25. Batch 2 uses its 14 October closeout, and Batch 3 uses its 15 October closeout. Earlier cumulative counts quoted in the latter two batch reports are historical snapshots; this register uses the later final state of Batch 1.', '',
        '## Reading the human reviews and final dispositions', '',
        'The received human review is retained as recorded in the accepted closeout ledger. A later explicit human confirmation is shown separately with its recorded reviewer, date, and evidence reference. A historical label of "Requires verification" can coexist with a final authorized exclusion; it does not create a current formal pending task. An authorized closeout exclusion is not presented as a newly supplied individual human decision.', '',
        '| Label or code | Meaning |', '| --- | --- |',
        '| Adopt | Human review label indicating adoption, subject to the recorded scope and required documentation. |',
        '| Do not adopt | Human review label indicating non-adoption. |',
        '| Requires verification | Human review label retaining an issue for verification at the time of that review. |',
        '| PASS | Final component disposition: eligible within the currently registered scope. |',
        '| EXCLUDED_PRE_RUN | Final disposition: excluded before experimental execution. Exclusion does not by itself establish that the underlying factual claim is false. |',
        '| NO_COMPONENT | Administrative row for a parent record from which no effective component is retained. |', '',
        f"Protocol v2.5 and T0 `{payload['T0_utc']}` are unchanged. Completion of these batch closeouts does not constitute freezing the full 500-record frame or making the final experimental selection.", '',
        '## Index of the 250 raw records', '',
        'Each row below is one original parent record. Decisions for multiple components are listed separately. Full processing rationales, human notes, and evidence references appear under the corresponding original rank.', '',
        '| Original rank | Batch | Original record ID | Original question | Recorded human review | Latest final disposition | Processing basis |',
        '| ---: | ---: | --- | --- | --- | --- | --- |']
    for r in payload['records']:
        human, formal = [], []
        for c in r['review_units']:
            label = c['unit_id'].split('#')[-1]
            first = c['received_human_review_english']['human_decision']
            latest = c['latest_explicit_human_review_english']['decision']
            human.append(f'{label}: {first}' + (f'; later human confirmation: {latest}' if first != latest else ''))
            formal.append(f"{label}: {c['formal_status']}")
        n = r['processing_rank']
        values = [n,r['batch'],r['parent_id'],r['original_query'],'; '.join(human),'; '.join(formal),
                  f'[Record {n:03d}](#record-{n:03d}-original-rank-{n})']
        lines.append('| ' + ' | '.join(cell(x) for x in values) + ' |')
    lines += ['', '## Detailed processing rationales and human reviews', '',
              'Non-English passages from the source register are translated into English below. Existing English passages, identifiers, status codes, and source locations are retained. Dates identify the recorded review or receipt dates and do not imply an unrecorded time of source examination.', '']
    for r in payload['records']:
        rank = r['processing_rank']; raw = r['raw_provenance']
        lines += [f'### Record {rank:03d} Original rank {rank}', '',
            f"Batch {r['batch']}, local rank {r['batch_local_rank']}. Original ID: `{r['parent_id']}`. Raw file: `{raw['file']}`; original position: {raw['position_1based']}.", '',
            'Original question:', '', quote(r['original_query']), '',
            'Latest closeout: '+link(ROOT/r['latest_closeout_state'],r['latest_closeout_revision'])+'.', '']
        for c in r['review_units']:
            first = c['received_human_review_english']; latest = c['latest_explicit_human_review_english']
            lines += [f"#### Review unit {c['unit_id']}", '',
                f"Final disposition: **{c['formal_status']}**." + (' This is the administrative zero-component exclusion row.' if c['zero_component'] else ''), '',
                '| Human review stage | Decision | Reviewer | Recorded date |', '| --- | --- | --- | --- |',
                '| Received human review | '+' | '.join(cell(first.get(k)) for k in ['human_decision','reviewer','actual_review_date'])+' |',
                '| Latest explicit human record | '+' | '.join(cell(latest.get(k)) for k in ['decision','reviewer','date'])+' |', '']
            for key in ['problem_or_change','human_note','note']:
                if key in first:
                    lines += [f'Recorded human note (`human_review.{key}`, English rendering):', '',
                              quote(first[key]) if first[key] else 'The recorded field is empty.', '']
            if latest['source_field'] != 'human_review.human_decision':
                lines += [f"The later explicit human conclusion is recorded in `{latest['source_field']}`.", '']
            if c['closeout_conclusion_english']:
                lines += ['Conclusion recorded in the closeout ledger: '+c['closeout_conclusion_english']+'.', '']
            if c['closeout_conclusion_actor']:
                lines += ['Actor recorded for the closeout conclusion: '+c['closeout_conclusion_actor']+'.', '']
            lines += ['Recorded processing basis:', '']
            for part in c['processing_basis_english']:
                lines += [f"- `{part['source']}.{part['field']}`", '', quote(part['value']), '']
            if c['accepted_question_wording']:
                lines += ['Accepted question wording:', '', quote(c['accepted_question_wording']), '']
            if c['accepted_reference_answer'] is not None:
                lines += ['Previously accepted reference answer:', '', quote(c['accepted_reference_answer']), '']
            if c['accepted_source_links']:
                refs = [f"[{cell(s['title'])}]({s['url']})" for s in c['accepted_source_links']]
                lines += ['Sources listed in the accepted reference record: '+'; '.join(dict.fromkeys(refs))+'.', '']
            if c['source_or_diagnostic_keys']:
                lines += ['Existing source or diagnostic evidence keys: '+cell(c['source_or_diagnostic_keys'])+'.', '']
            if c['human_evidence_references']:
                refs=[]
                for ref in c['human_evidence_references']:
                    p=Path(ref['path']); p=p if p.is_absolute() else ROOT/p
                    assert p.exists()
                    refs.append(link(p,ref['field']))
                lines += ['Human review evidence references: '+'; '.join(dict.fromkeys(refs))+'.', '']
            lines += ['Closeout source: '+link(ROOT/c['latest_unit_ledger'],'latest component ledger')
                      +f", JSON position `{c['latest_unit_ledger_json_pointer']}`; source record SHA-256 `{c['source_unit_record_sha256']}`.", '']
    lines += ['## English data export and traceability', '',
        'The '+link(OUT/(STEM+'.json'),'English JSON export')+' contains the same 250 records, translated human review fields, recorded processing bases, accepted reference values, and original provenance identifiers.', '',
        'The '+link(SOURCE/'CP1_first250_raw_record_processing_list.md','source processing register')+' and its accepted batch closeouts retain the original review wording. Translation does not revise any research decision, scope, source assessment, reviewer attribution, or recorded date.', '',
        '## Verification', '',
        'The original ranks 1 through 250, all 250 parent IDs, the 298 effective components, and the 299 review rows have been checked against the source register. Final dispositions remain 145 PASS components and 153 excluded components, plus the separate zero-component exclusion row. No original review or closeout file was modified.', '']
    text='\n'.join(lines)
    assert not HAN.search(text)
    with (OUT/(STEM+'.md')).open('x',encoding='utf-8',newline='\n') as f:
        f.write(text)


def validate(source, english, mapping, baseline):
    assert [r['processing_rank'] for r in english['records']] == list(range(1,251))
    assert len({r['parent_id'] for r in english['records']}) == 250
    for original, rendered in zip(source['records'],english['records']):
        for key in ['processing_rank','batch','batch_local_rank','parent_id','raw_provenance',
                    'effective_component_count','review_unit_count','review_unit_status_counts',
                    'latest_closeout_revision','latest_closeout_state']:
            assert original[key] == rendered[key]
        assert len(original['review_units']) == len(rendered['review_units'])
        for a,b in zip(original['review_units'],rendered['review_units']):
            assert a['unit_id'] == b['unit_id'] and a['formal_status'] == b['formal_status']
            assert a['zero_component'] == b['zero_component']
            assert b['received_human_review_english'] == translated(a['received_human_review_verbatim'],mapping)
            assert b['latest_explicit_human_review_english']['decision'] == translated(a['latest_explicit_human_review']['decision'],mapping)
            assert b['processing_basis_english'] == translated(a['processing_basis_verbatim'],mapping)
    assert make_payload(source,mapping)['records'] == english['records']
    units=[c for r in english['records'] for c in r['review_units']]
    assert len(units) == 299
    effective=[c for c in units if not c['zero_component']]
    assert len(effective) == 298 and Counter(c['formal_status'] for c in effective)=={'PASS':145,'EXCLUDED_PRE_RUN':153}
    md=(OUT/(STEM+'.md')).read_text(encoding='utf-8')
    headings=re.findall(r'^### Record (\d{3}) Original rank (\d+)$',md,re.MULTILINE)
    assert [(int(a),int(b)) for a,b in headings] == [(n,n) for n in range(1,251)]
    index=md.split('## Index of the 250 raw records\n',1)[1].split('## Detailed processing rationales and human reviews',1)[0]
    assert [int(n) for n in re.findall(r'^\| (\d+) \|',index,re.MULTILINE)] == list(range(1,251))
    assert not HAN.search(md) and not HAN.search((OUT/(STEM+'.json')).read_text(encoding='utf-8'))
    assert '\ufffd' not in md
    for target in re.findall(r'\]\(<([^>]+)>\)',md):
        assert Path(target).exists(), target
    for entry in baseline:
        assert digest(ROOT/entry['path']) == entry['sha256'], entry['path']
    assert english['records'][24]['review_units'][0]['formal_status']=='PASS'
    assert english['records'][180]['review_units'][0]['received_human_review_english']['human_decision']=='Adopt'
    assert english['records'][180]['review_units'][0]['latest_explicit_human_review_english']['decision']=='Do not adopt'
    save('VALIDATION.json', {'passed':True,'verified_utc':datetime.now(timezone.utc).isoformat(),
        'translation_catalog_entries':len(mapping),'all_catalog_entries_translated':True,
        'raw_record_count':250,'original_ranks_exactly_1_to_250':True,'unique_parent_ids':250,
        'effective_components':298,'review_rows_including_zero_component':299,
        'effective_component_status_counts':{'PASS':145,'EXCLUDED_PRE_RUN':153},
        'markdown_index_rows':250,'detailed_record_sections':250,'han_characters_in_deliverables':0,
        'all_human_decision_stages_preserved':True,'all_processing_basis_fields_retained':True,
        'source_identifiers_hashes_dates_and_status_codes_preserved':True,
        'local_document_links_verified':True,'original_files_preserved':len(baseline),
        'all_existing_files_byte_identical':True,'new_source_screening':False,
        'experimental_model_calls':0,'selection_performed':False,'full_frame_frozen':False,
        'fresh_AppContainer_preflight_performed':False,
        'scope':'Translation of existing administrative records only; no new screening or isolation claim.'})


def main():
    assert not OUT.exists(), 'Never overwrite an existing English delivery.'
    mapping=load_translations()
    source=read(SOURCE/'CP1_first250_raw_record_processing_list.json')
    baseline=[{'path':relative(p),'sha256':digest(p)} for p in sorted(BASE.rglob('*')) if p.is_file()]
    OUT.mkdir()
    save('PRESERVATION_BASELINE.json',baseline)
    save('SOURCE_PROVENANCE.json',{
        'source_register':relative(SOURCE/'CP1_first250_raw_record_processing_list.json'),
        'source_register_sha256':digest(SOURCE/'CP1_first250_raw_record_processing_list.json'),
        'source_document_sha256':digest(SOURCE/'CP1_first250_raw_record_processing_list.md'),
        'translation_map_inputs':[{'path':relative(WORK/f'translation_output_{i}.json'),
                                  'sha256':digest(WORK/f'translation_output_{i}.json')} for i in range(1,4)],
        'scope':'English rendering of the accepted register; no modification of source records.'})
    payload=make_payload(source,mapping)
    save(STEM+'.json',payload)
    render(payload)
    validate(source,payload,mapping,baseline)
    result=subprocess.run([sys.executable,'-B',str(ROOT/'implementation/cp1_isolation/r001/gate.py')],capture_output=True)
    gate=json.loads(result.stdout.decode('utf-8-sig'))
    assert result.returncode==0 and gate['screening_boundary_verified'] is True and gate['real_dispatch_enabled'] is False
    save('FINAL_GATE.json',{'exit_code':result.returncode,'result':gate,
        'scope':'Existing sealed gate only; translation creates no new scientific input or fresh isolation claim.'})
    files=[{'path':relative(p),'sha256':digest(p),'bytes':p.stat().st_size} for p in sorted(OUT.iterdir()) if p.is_file()]
    save('ARTIFACT_MANIFEST.json',{'files':files,'generator':{'path':relative(Path(__file__).resolve()),'sha256':digest(Path(__file__).resolve())}})
    print(json.dumps({'passed':True,'records':250,'translations':len(mapping),'output':relative(OUT)}))


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
