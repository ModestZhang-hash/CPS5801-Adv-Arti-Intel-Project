"""Consolidate accepted CP1 closeout records; no screening, builders or raw reads."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT = BASE / 'consolidated_first250_20261017_r001'
MD = 'CP1_first250_raw_record_processing_list.md'
DATA = 'CP1_first250_raw_record_processing_list.json'
T0 = '2026-10-03T07:18:08.027012Z'
PROTOCOL = '1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1'
AUTH = '我现在正式确认并授权你，将上述三批已完成人工审核和收口的清单汇总为一份共250条的原始记录处理清单。请采用各批最新收口状态，保留原始总序、人工审核结论和处理依据。'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def rel(path):
    return path.relative_to(ROOT).as_posix()


def save(name, obj):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def link(path, label):
    return f'[{label}](<{path.resolve().as_posix()}>)'


def cell(value):
    if value is None:
        return '—'
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    return value.replace('\\', '\\\\').replace('|', '\\|').replace('\r', '').replace('\n', ' / ')


def quote(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False)
    return '\n'.join('> ' + line for line in value.splitlines())


def gate(filename):
    result = subprocess.run([sys.executable, '-B', str(ROOT / 'implementation/cp1_isolation/r001/gate.py')], capture_output=True)
    payload = json.loads(result.stdout.decode('utf-8-sig'))
    save(filename, {'exit_code': result.returncode, 'result': payload,
                    'stderr': result.stderr.decode('utf-8', errors='replace'),
                    'scope': 'Existing sealed boundary gate only; no fresh actual AppContainer preflight claimed.'})
    assert result.returncode == 0 and payload['screening_boundary_verified'] is True
    assert payload['real_dispatch_enabled'] is False and payload['T0_utc'] == T0


def human_latest(unit):
    """Only explicit human fields may supersede a received human label."""
    received = unit['human_review']
    confirmation = unit.get('latest_human_confirmation') or {}
    proof = unit.get('human_primary_examination') or {}
    if confirmation.get('human_decision'):
        return {'decision': confirmation['human_decision'], 'field': 'latest_human_confirmation.human_decision',
                'reviewer': confirmation.get('reviewer'),
                'date': confirmation.get('human_review_date'), 'proof_verbatim': deepcopy(confirmation)}
    if unit.get('final_human_decision'):
        return {'decision': unit['final_human_decision'], 'field': 'final_human_decision',
                'reviewer': proof.get('reviewer', received.get('reviewer')),
                'date': proof.get('actual_review_date', received.get('actual_review_date')),
                'proof_verbatim': deepcopy(proof)}
    if proof.get('final_human_decision'):
        return {'decision': proof['final_human_decision'], 'field': 'human_primary_examination.final_human_decision',
                'reviewer': proof.get('reviewer'), 'date': proof.get('actual_review_date'),
                'proof_verbatim': deepcopy(proof)}
    return {'decision': received['human_decision'], 'field': 'human_review.human_decision',
            'reviewer': received.get('reviewer'), 'date': received.get('actual_review_date'),
            'proof_verbatim': deepcopy(received)}


def basis_parts(unit, truth):
    parts = []
    for key in ['closeout_explanation', 'explanation', 'assistant_explanation', 'correction',
                'conclusion_basis', 'owner_nonadoption_basis', 'primary_reason', 'secondary_reasons',
                'all_reasons', 'all_exclusion_reasons', 'technical_checks']:
        if unit.get(key):
            parts.append({'source': 'unit', 'field': key, 'value': deepcopy(unit[key])})
    if truth:
        for key in ['required_proposition', 'scope', 'source_keys', 'adjudication']:
            if truth.get(key):
                parts.append({'source': 'accepted_truth', 'field': key, 'value': deepcopy(truth[key])})
    proof = unit.get('human_primary_examination') or {}
    for key in ['statement', 'owner_statement', 'basis', 'attestation_context']:
        if proof.get(key):
            parts.append({'source': 'human_primary_examination', 'field': key, 'value': deepcopy(proof[key])})
    assert parts, unit['unit_id']
    return parts


def brief_basis(component):
    parts = component['processing_basis_verbatim']
    for key in ['closeout_explanation', 'explanation', 'assistant_explanation', 'required_proposition', 'primary_reason']:
        matches = [p['value'] for p in parts if p['field'] == key]
        if matches:
            return str(matches[0])
    return str(parts[0]['value'])


def main():
    # Snapshot the entire preexisting trusted review tree before adding this delivery.
    assert not OUT.exists(), 'A versioned consolidation already exists; never overwrite it.'
    baseline = [{'path': rel(p), 'sha256': sha(p), 'bytes': p.stat().st_size}
                for p in sorted(BASE.rglob('*')) if p.is_file()]
    OUT.mkdir()
    save('PRESERVATION_BASELINE.json', baseline)
    save('AUTHORIZATION.json', {'user_authorization_verbatim': AUTH, 'date_Asia_Shanghai': '2026-10-17',
        'scope': 'Administrative consolidation of existing final records for ranks1-250 only.',
        'new_source_lookup': False, 'new_screening': False, 'new_human_decisions': False,
        'selection': False, 'experimental_dispatch': False})
    gate('START_GATE.json')
    boundary = read(ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    assert boundary['T0_utc'] == T0 and boundary['protocol_sha256'] == PROTOCOL
    assert boundary['real_dispatch_enabled'] is False
    specs = [(BASE, 1, 50), (BASE / 'next150_20261008_r001', 51, 200),
             (BASE / 'next50_20261014_r001', 201, 250)]
    records, batches = [], []
    for batch_number, (folder, lo, hi) in enumerate(specs, 1):
        pointer_path = folder / 'LATEST_CLOSEOUT.json'
        pointer = read(pointer_path)
        close = folder / pointer['revision']
        state_path = folder / pointer['state']
        assert sha(state_path) == pointer['state_sha256']
        state = read(state_path)
        validation_path = folder / pointer['validation']
        assert read(validation_path)['passed'] is True
        assert pointer['formal_batch_closeout_performed'] is True
        assert state['formal_batch_closeout_performed'] is True
        assert state['T0_utc'] == T0 and state['protocol_sha256'] == PROTOCOL
        unit_path, truth_path = close / 'UNIT_LEDGER.json', close / 'TRUTH_RECORDS.json'
        units, truths = read(unit_path), read(truth_path)
        truth_map = {t['unit_id']: t for t in truths}
        # First50 latest closeout intentionally references an older structural parent projection.
        # It supplies identity/query/raw provenance only, never final disposition fields.
        parent_path = close / 'PARENT_LEDGER.json'
        if batch_number == 1:
            parent_path = BASE / 'closeout_20261008_r001/PARENT_LEDGER.json'
            assert sha(ROOT / state['unit_ledger_source']) == state['unit_ledger_source_sha256']
            assert units == read(ROOT / state['unit_ledger_source'])
            assert truths == read(ROOT / state['truth_records_source'])
        parents = read(parent_path)
        form_path = folder / ('CP1_batch150_screening.md' if batch_number == 2 else 'CP1_batch50_screening.md')
        inputs = [pointer_path, state_path, validation_path, unit_path, truth_path, parent_path, form_path]
        for key in ['report']:
            if pointer.get(key):
                inputs.append(folder / pointer[key])
        for name in ['HUMAN_APPROVAL_RECEIPTS.json', 'FINAL_HUMAN_ADJUDICATION.json', 'AUTHORIZATION.json']:
            if (close / name).exists():
                inputs.append(close / name)
        batch_meta = {'batch': batch_number, 'ranks': [lo, hi], 'latest_revision': pointer['revision'],
                      'latest_state': rel(state_path), 'latest_unit_ledger': rel(unit_path),
                      'accepted_truth_ledger': rel(truth_path), 'parent_identity_projection': rel(parent_path),
                      'human_review_form': rel(form_path), 'inputs': [
                          {'path': rel(p), 'sha256': sha(p)} for p in inputs]}
        grouped = defaultdict(list)
        for index, unit in enumerate(units):
            rank = unit['batch_rank'] if batch_number == 1 else unit['global_rank']
            assert lo <= rank <= hi
            truth = truth_map.get(unit['unit_id'])
            assert (truth is not None) == (unit['formal_status'] == 'PASS')
            if truth is not None:
                assert truth['record_sha256'] == unit['truth_record_sha256']
            component = {
                'unit_id': unit['unit_id'], 'zero_component': unit.get('zero_component', False),
                'received_human_review_verbatim': deepcopy(unit['human_review']),
                'latest_explicit_human_review': human_latest(unit),
                'closeout_conclusion_verbatim': unit.get('final_review_conclusion', unit.get('final_human_decision')),
                'closeout_conclusion_actor_verbatim': unit.get('final_review_conclusion_actor'),
                'formal_status': unit['formal_status'],
                'processing_basis_verbatim': basis_parts(unit, truth),
                'latest_unit_ledger_json_pointer': f'/{index}',
                'latest_unit_ledger': rel(unit_path),
                'source_unit_verbatim': deepcopy(unit),
                'accepted_truth_verbatim': deepcopy(truth)}
            grouped[rank].append(component)
        for parent in parents:
            rank = parent['batch_rank'] if batch_number == 1 else parent['processing_rank']
            components = grouped.pop(rank)
            parent_id = parent.get('parent_id', parent.get('source_id'))
            assert all(c['source_unit_verbatim'].get('parent_id', c['source_unit_verbatim'].get('source_id')) == parent_id for c in components)
            assert all(c['source_unit_verbatim']['original_query'] == parent['original_query'] for c in components)
            counts = Counter(c['formal_status'] for c in components)
            record = {'processing_rank': rank, 'batch': batch_number, 'batch_local_rank': rank-lo+1,
                      'parent_id': parent_id, 'original_query': parent['original_query'],
                      'raw_provenance': {
                          'file': parent.get('raw_file', parent.get('source_file')),
                          'position_1based': parent.get('raw_position_1based', parent.get('raw_position')),
                          'file_sha256': parent['raw_file_sha256'],
                          'line_sha256_including_delimiter': parent['raw_line_sha256_including_delimiter']},
                      'effective_component_count': sum(not c['zero_component'] for c in components),
                      'review_unit_count': len(components), 'review_unit_status_counts': dict(counts),
                      'processing_closed': True, 'latest_closeout_revision': pointer['revision'],
                      'latest_closeout_state': rel(state_path),
                      'parent_identity_projection_path': rel(parent_path),
                      'parent_identity_projection_verbatim': {k: deepcopy(v) for k, v in parent.items()
                          if k in ['parent_id', 'source_id', 'original_query', 'batch_rank', 'processing_rank',
                                   'raw_file', 'source_file', 'raw_position_1based', 'raw_position',
                                   'raw_file_sha256', 'raw_line_sha256_including_delimiter']},
                      'review_units': components}
            records.append(record)
        assert not grouped and len(parents) == hi-lo+1
        effective = [c for r in records if r['batch'] == batch_number for c in r['review_units'] if not c['zero_component']]
        batch_meta['raw_records'] = len(parents)
        batch_meta['effective_components'] = len(effective)
        batch_meta['effective_component_status_counts'] = dict(Counter(c['formal_status'] for c in effective))
        expected = state.get('component_status_counts', state.get('formal_status_counts'))
        assert batch_meta['effective_component_status_counts'] == {k:v for k,v in expected.items() if v}
        batches.append(batch_meta)
    records.sort(key=lambda r: r['processing_rank'])
    assert [r['processing_rank'] for r in records] == list(range(1, 251))
    assert len({r['parent_id'] for r in records}) == 250
    all_units = [c for r in records for c in r['review_units']]
    assert len({c['unit_id'] for c in all_units}) == len(all_units) == 299
    effective = [c for c in all_units if not c['zero_component']]
    counts = dict(Counter(c['formal_status'] for c in effective))
    assert len(effective) == 298 and counts == {'PASS': 145, 'EXCLUDED_PRE_RUN': 153}
    assert [(r['processing_rank'], c['formal_status']) for r in records for c in r['review_units'] if c['zero_component']] == [(36, 'EXCLUDED_PRE_RUN')]
    parent_counts = Counter('全部采纳' if all(c['formal_status']=='PASS' for c in r['review_units'])
                            else '全部排除' if all(c['formal_status']=='EXCLUDED_PRE_RUN' for c in r['review_units'])
                            else '部分采纳' for r in records)
    payload = {'version': 'cp1-first250-existing-closeouts-consolidation-r001',
               'title': 'CP1 前三批250条原始记录处理清单',
               'created_utc': datetime.now(timezone.utc).isoformat(), 'date_Asia_Shanghai': '2026-10-17',
               'T0_utc': T0, 'protocol_sha256': PROTOCOL, 'raw_record_count': 250,
               'effective_component_count': 298, 'review_unit_count_including_zero_component': 299,
               'effective_component_status_counts': counts, 'zero_component_excluded_parent_count': 1,
               'parent_processing_result_counts': dict(parent_counts), 'pending_formal_units': 0,
               'scope': 'Existing accepted records only; received human labels retained separately from final closeout dispositions.',
               'full_frame_frozen': False, 'selection_performed': False, 'real_dispatch_enabled': False,
               'new_source_lookup_count': 0, 'new_model_calls': 0, 'batches': batches, 'records': records}
    save(DATA, payload)
    render_markdown(payload)
    gate('FINAL_GATE.json')
    validate(payload, baseline)
    publish_manifest()
    print(json.dumps({'passed': True, 'raw_records': 250, 'effective_components': 298,
                      'component_status_counts': counts, 'parent_results': dict(parent_counts),
                      'existing_files_preserved': len(baseline), 'output': rel(OUT)}, ensure_ascii=False))


def publish_manifest():
    manifest_files = [p for p in sorted(OUT.iterdir()) if p.is_file()]
    save('ARTIFACT_MANIFEST.json', {'files': [{'path': rel(p), 'sha256': sha(p), 'bytes': p.stat().st_size}
                                           for p in manifest_files],
         'generator': {'path': rel(Path(__file__).resolve()), 'sha256': sha(Path(__file__).resolve())}})


def render_markdown(payload):
    records, batches = payload['records'], payload['batches']
    lines = ['# CP1 前三批250条原始记录处理清单', '',
             '整理日期：2026年10月17日。范围为原始总序1至250，共250条原始父记录，均已完成本批处理收口。人工审核记录、后续明确人工确认与最新收口结果分别保留。', '',
             '## 计数口径与最新收口版本', '',
             '| 批次 | 原始总序 | 原始记录 | 有效组件 | PASS组件 | 排除组件 | 最新收口状态 |',
             '| --- | --- | ---: | ---: | ---: | ---: | --- |']
    for b in batches:
        n = b['effective_component_status_counts']
        lines.append(f"| 第{b['batch']}批 | {b['ranks'][0]}至{b['ranks'][1]} | {b['raw_records']} | {b['effective_components']} | {n.get('PASS',0)} | {n.get('EXCLUDED_PRE_RUN',0)} | {link(ROOT/b['latest_state'], b['latest_revision'])} |")
    lines += ['| 合计 | 1至250 | 250 | 298 | 145 | 153 | 三批均已收口 |', '',
              '总序36是保留的零组件排除父记录，仍计入250条原始记录；其审核行另计。因此有效组件为298个，包含该零组件行的审核单元共299个，均无正式待定。PASS及排除数量是组件数，不能当作原始记录数。', '',
              '按原始父记录汇总：' + '，'.join(f'{k}{v}条' for k,v in payload['parent_processing_result_counts'].items()) + '。这些标签只汇总组件处置，不替代逐组件人工结论。', '',
              '第一批采用10月16日最新收口，第25条为PASS；第二批采用10月14日收口，第三批采用10月15日收口。后两批报告中引用的早期累计待定状态属于历史快照，本清单已采用第一批最新状态。', '',
              '“已接收人工记录”保留最新收口台账内的 human_review 原值；有独立的后续人工确认时，另列其结论、人员、日期及凭据。部分原人工标签仍为“待核实”，但已由授权收口作出最终排除，不能把该历史标签计为当前正式待办，也不能将授权排除伪写为新的逐条人工结论。', '',
              f'协议v2.5和T0 `{T0}` 保持原值。三批处理收口不等于完整500条框架冻结或最终选题。', '',
              '## 原始记录索引', '',
              '每行对应一条原始记录；多组件记录的结论按审核单元分别列明。处理依据原文、人工备注及凭据见同总序明细。', '',
              '| 原始总序 | 批次 | 原始记录ID | 原始问题 | 人工审核记录 | 最新收口状态 | 处理依据 |',
              '| ---: | ---: | --- | --- | --- | --- | --- |']
    for record in records:
        rank = record['processing_rank']
        human, terminal = [], []
        for c in record['review_units']:
            short = c['unit_id'].split('#')[-1]
            initial = c['received_human_review_verbatim']['human_decision']
            latest = c['latest_explicit_human_review']['decision']
            human.append(f'{short}：{initial}' + (f'；后续人工确认：{latest}' if initial != latest else ''))
            terminal.append(f"{short}：{c['formal_status']}")
        anchor = f"第{rank:03d}条-原始总序{rank}"
        fields = [str(rank), str(record['batch']), record['parent_id'], record['original_query'],
                  '；'.join(human), '；'.join(terminal), f'[第{rank:03d}条明细](#{anchor})']
        lines.append('| ' + ' | '.join(cell(x) for x in fields) + ' |')
    lines += ['', '## 逐条处理依据与人工审核记录', '']
    for record in records:
        rank = record['processing_rank']
        raw = record['raw_provenance']
        lines += [f'### 第{rank:03d}条 原始总序{rank}', '',
                  f"第{record['batch']}批第{record['batch_local_rank']}条；原始ID：`{record['parent_id']}`；原始文件：`{raw['file']}`，原始位置：{raw['position_1based']}。", '',
                  '原始问题：', '', quote(record['original_query']), '',
                  '最新收口：' + link(ROOT/record['latest_closeout_state'], record['latest_closeout_revision']) + '。', '']
        for c in record['review_units']:
            received = c['received_human_review_verbatim']
            latest = c['latest_explicit_human_review']
            unit = c['source_unit_verbatim']
            truth = c['accepted_truth_verbatim']
            lines += [f"#### 审核单元 {c['unit_id']}", '',
                      f"最终收口状态：**{c['formal_status']}**" + ('；零组件父记录排除行。' if c['zero_component'] else '。'), '',
                      '| 人工记录层次 | 结论 | 审核人 | 日期 |', '| --- | --- | --- | --- |',
                      '| 已接收人工记录 | ' + ' | '.join(cell(received.get(k)) for k in ['human_decision','reviewer','actual_review_date']) + ' |',
                      '| 最新明确人工记录 | ' + ' | '.join(cell(latest.get(k)) for k in ['decision','reviewer','date']) + ' |', '']
            note_keys = [k for k in ['problem_or_change','human_note','note'] if k in received]
            for key in note_keys:
                note = received[key]
                lines += [f'人工备注原文（human_review.{key}）：', '', quote(note) if note else '原字段为空。', '']
            if latest['field'] != 'human_review.human_decision':
                lines += [f"后续明确人工结论取自 `{latest['field']}`。", '']
            if c['closeout_conclusion_verbatim']:
                lines += ['收口台账结论原值：' + cell(c['closeout_conclusion_verbatim']) + '。', '']
            if c['closeout_conclusion_actor_verbatim']:
                lines += ['收口结论登记主体原值：' + c['closeout_conclusion_actor_verbatim'] + '。', '']
            lines += ['处理依据原文：', '']
            for part in c['processing_basis_verbatim']:
                lines += [f"- `{part['source']}.{part['field']}`", '', quote(part['value']), '']
            if truth:
                wording = truth.get('confirmed_wording', truth.get('question_wording'))
                answer = truth.get('canonical_answer', truth.get('independent_answer'))
                if wording:
                    lines += ['已接受的问题表述：', '', quote(wording), '']
                if answer is not None:
                    lines += ['既有已接受参考答案：', '', quote(answer), '']
                sources = truth.get('sources') or []
                source_links = []
                for source in sources:
                    url = source.get('url', source.get('requested_url'))
                    if isinstance(url, str) and url.startswith(('https://','http://')):
                        source_links.append(f"[{cell(source.get('title') or source.get('source_key') or '既有来源')}]({url})")
                if source_links:
                    lines += ['已接受参考记录中的来源链接：' + '；'.join(dict.fromkeys(source_links)) + '。', '']
            keys = unit.get('source_keys') or unit.get('diagnostic_evidence_keys') or (truth or {}).get('source_keys')
            if keys:
                lines += ['既有来源或诊断证据键：' + cell(keys) + '。', '']
            refs = []
            for obj in [latest['proof_verbatim'], unit.get('human_primary_examination') or {}, received]:
                for key in ['evidence_reference','receipt','received_review_reference','final_decision_reference']:
                    if isinstance(obj.get(key), str):
                        path = Path(obj[key])
                        if not path.is_absolute():
                            path = ROOT/path
                        assert path.exists(), path
                        refs.append(link(path, key))
            if refs:
                lines += ['人工记录凭据：' + '；'.join(dict.fromkeys(refs)) + '。', '']
            lines += ['收口单元来源：' + link(ROOT/c['latest_unit_ledger'], '最新组件台账')
                      + f"，JSON位置 `{c['latest_unit_ledger_json_pointer']}`；原记录哈希 `{unit['record_sha256']}`。", '']
    lines += ['## 文件与复核', '',
              '结构化清单：' + link(OUT/DATA, DATA) + '。其中250条 records 与本清单一一对应，完整保留人工记录、来源单元原值、处理依据字段及已接受参考记录。', '',
              '本次汇总验收：' + link(OUT/'VALIDATION.json', 'VALIDATION.json') + '；输入文件保全：'
              + link(OUT/'PRESERVATION_BASELINE.json', 'PRESERVATION_BASELINE.json') + '。', '',
              '本次只对既有收口记录进行汇总，未新增科学判断、来源核查、选题或模型调用。所有既有人工审核材料和收口文件保持原字节。', '']
    with (OUT/MD).open('x', encoding='utf-8', newline='\n') as stream:
        stream.write('\n'.join(lines))


def validate(payload, baseline):
    readback = read(OUT/DATA)
    assert readback == payload
    records = readback['records']
    text = (OUT/MD).read_text(encoding='utf-8')
    headings = re.findall(r'^### 第(\d{3})条 原始总序(\d+)$', text, re.MULTILINE)
    assert [(int(a),int(b)) for a,b in headings] == [(i,i) for i in range(1,251)]
    index = text.split('## 原始记录索引\n',1)[1].split('## 逐条处理依据与人工审核记录',1)[0]
    assert [int(x) for x in re.findall(r'^\| (\d+) \|', index, re.MULTILINE)] == list(range(1,251))
    assert '\ufffd' not in text
    for record in records:
        for c in record['review_units']:
            source = read(ROOT/c['latest_unit_ledger'])[int(c['latest_unit_ledger_json_pointer'][1:])]
            assert c['source_unit_verbatim'] == source
            assert c['received_human_review_verbatim'] == source['human_review']
            assert c['latest_explicit_human_review'] == human_latest(source)
            assert c['formal_status'] == source['formal_status']
            assert c['processing_basis_verbatim'] == basis_parts(source,c['accepted_truth_verbatim'])
            assert c['formal_status'] in ['PASS','EXCLUDED_PRE_RUN']
    assert records[24]['review_units'][0]['formal_status'] == 'PASS'
    assert records[19]['effective_component_count'] == 1
    assert records[35]['effective_component_count'] == 0
    assert records[180]['review_units'][0]['received_human_review_verbatim']['human_decision'] == '可采纳'
    assert records[180]['review_units'][0]['latest_explicit_human_review']['decision'] == '不采纳'
    for entry in baseline:
        assert sha(ROOT/entry['path']) == entry['sha256'], entry['path']
    for b in payload['batches']:
        for entry in b['inputs']:
            assert sha(ROOT/entry['path']) == entry['sha256']
    local_links = re.findall(r'\]\(<([^>]+)>\)',text)
    for target in local_links:
        if Path(target) != OUT/'VALIDATION.json':
            assert Path(target).exists(), target
    save('VALIDATION.json', {'passed': True, 'verified_utc': datetime.now(timezone.utc).isoformat(),
        'raw_records': 250, 'ranks_exactly_1_to_250': True, 'unique_parent_ids': 250,
        'effective_components': 298, 'review_rows_including_one_zero_component': 299,
        'effective_status_counts': payload['effective_component_status_counts'],
        'zero_component_excluded_parent_rank': 36, 'pending_formal_units': 0,
        'markdown_index_rows': len(headings), 'detail_sections': len(headings),
        'received_human_fields_preserved_verbatim': True,
        'explicit_later_human_confirmations_preserved_separately': True,
        'all_unit_payloads_and_basis_fields_match_latest_source_ledgers': True,
        'all_latest_pointer_state_hashes_match': True, 'rank25_uses_20261016_PASS': True,
        'rank20_corrected_component_and_rank36_zero_component_retained': True,
        'rank181_original_adoption_and_later_nonadoption_both_retained': True,
        'all_local_document_links_exist': True, 'all_existing_files_byte_identical': True,
        'existing_file_count': len(baseline), 'full_frame_frozen': False,
        'new_source_lookup_count': 0, 'selection_performed': False, 'model_dispatch_count': 0,
        'fresh_AppContainer_preflight_performed': False,
        'isolation_check_scope': 'Existing gate passed. Metadata-only consolidation, no new screening or source lookup; no new actual denied-read or future-experiment claim.'})
    assert all(Path(target).exists() for target in local_links)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
