import hashlib
import json
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone


# Current Markdown workflow supersedes this historical writer.
if (Path(__file__).resolve().parents[3] / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/REVIEW_WORKFLOW.json').exists():
    import runpy
    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'r003/review_workflow.py'), run_name='__main__')
    raise SystemExit(0)

ROOT = Path.cwd()
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
IMPL = ROOT / 'implementation/cp1_screening_batch50/r001'
def read(name):
    return json.loads((OUT / name).read_text(encoding='utf-8'))
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

checks = []
for c in read('verification.json')['checks']:
    if c['check'] in ('preserve_input', 'preserve_raw'):
        path = ROOT / c['path']
        assert digest(path) == c['expected_sha256'], str(path)
        checks.append({'path': str(path), 'unchanged': True})

ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
with zipfile.ZipFile(OUT / 'CP1_batch50_screening.xlsx') as z:
    shared_root = ET.fromstring(z.read('xl/sharedStrings.xml'))
    shared = [''.join(el.itertext()) for el in shared_root]
    assert not any('Synthetic verification' in v or 'Synthetic capture' in v for v in shared)
    def cells(index):
        return {c.attrib['r']: c for c in ET.fromstring(z.read(f'xl/worksheets/sheet{index}.xml')).findall('.//m:sheetData/m:row/m:c', ns)}
    def value(cell):
        v = cell.find('m:v', ns)
        if v is None:
            return None
        return shared[int(v.text)] if cell.attrib.get('t') == 's' else v.text
    summary = cells(1)
    assert value(summary['B8']) == '0'
    assert value(summary['B10']) == '0'
    assert value(summary['B13']) == '未记录'
    human = cells(4)
    for row in range(6, 65):
        assert value(human[f'D{row}']) in ('PENDING_SCREEN', 'EXCLUDED_PRE_RUN')
        for column in ['E', 'F', 'G', 'H', 'K', 'U', 'W', 'AG', 'AH', 'AI', 'AJ', 'AK', 'AL', 'AM', 'AN', 'AO']:
            cell = human.get(f'{column}{row}')
            assert cell is None or value(cell) is None, (column, row)
    for index, expected in [(2, 50), (3, 57), (4, 59), (5, 34), (6, 500)]:
        rows = ET.fromstring(z.read(f'xl/worksheets/sheet{index}.xml')).findall('.//m:sheetData/m:row', ns)
        assert len([r for r in rows if int(r.attrib['r']) >= 6]) == expected
    worksheet_xml = [z.read(name) for name in z.namelist() if name.startswith('xl/worksheets/sheet') and name.endswith('.xml')]
    assert not any(b'Synthetic' in xml for xml in worksheet_xml)
    formula_count = sum(len(ET.fromstring(xml).findall('.//m:f', ns)) for xml in worksheet_xml)
    assert formula_count == 165
    expected_headers = {'AG5': '答案类型', 'AH5': '必需命题', 'AI5': 'benchmark组件映射', 'AJ5': 'benchmark比较说明', 'AK5': '快照许可状态', 'AL5': '本人直接查阅原始来源', 'AM5': '冲突处理说明', 'AN5': '全部排除理由', 'AO5': '执行文本不泄露答案'}
    assert all(value(human[cell]) == label for cell, label in expected_headers.items())
    for row in range(6, 65):
        formula = human[f'AF{row}'].find('m:f', ns).text
        assert all(f'{column}{row}' in formula for column in ['AG', 'AH', 'AI', 'AJ', 'AK', 'AL', 'AM', 'AN', 'AO'])
        assert 'EXCLUDED_PRE_RUN' in formula and '#NO_COMPONENT' in formula

reconciliation = read('protocol_version_reconciliation.json')
assert digest(OUT / 'protocol_reconstructed_verified_v2.5.txt') == reconciliation['historical_sha256']
assert digest(Path(reconciliation['current_source_path'])) == reconciliation['current_sha256']

verification = {'verified_utc': datetime.now(timezone.utc).isoformat(), 'delivery_revision': 'r002_protocol_reconciliation_and_complete_review_fields', 'input_preservation_checks': len(checks), 'all_inputs_unchanged': True, 'saved_workbook_row_counts': {'batch': 50, 'components': 57, 'human_records': 59, 'sources': 34, 'full_frame': 500}, 'human_fields_still_empty': True, 'human_completed_parents': 0, 'PASS_components': 0, 'synthetic_data_absent': True, 'saved_formula_count': formula_count, 'workbook_workflow_checks': read('workbook_checks.json'), 'protocol_original_hash_reconstructed': True, 'visual_review': 'Six base worksheet layouts checked; revised summary and human sheet plus nine added review columns visually checked.'}
save('delivery_verification.json', verification)
save('TASK_STATUS.json', {'assistant_stage': 'COMPLETE_50_PARENT_FIRST_PASS', 'goal_stage': 'AWAITING_HUMAN_SCREENING_AND_ACTUAL_REVIEW_TIME', 'protocol_content': 'V2_5_CONTENT_EQUIVALENCE_VERIFIED', 'email_attachment_bytes': 'NOT_INDEPENDENTLY_AVAILABLE', 'next_processing_rank': 51, 'remaining_batch_parents': 450, 'human_complete': False, 'selection_performed': False, 'experiment_performed': False, 'required_next_steps': ['Confirm real human screener identity; record actual active human review minutes.', 'Review the first batch in frozen order; verify every component, source, duplicate/family and exposure decision.', 'Review disclosed component-record timing deviation before admission.'], 'resume_note': 'Preserve existing review records. Do not rerun builders over a workbook after the human has entered reviews. Enumerate and persist future components before truth lookup.'})
files = sorted(p for p in OUT.iterdir() if p.is_file() and p.name != 'delivery_manifest.json')
save('delivery_manifest.json', {'created_utc': datetime.now(timezone.utc).isoformat(), 'artifact_stage': 'ASSISTANT_FIRST_PASS_ONLY', 'files': [{'path': p.name, 'bytes': p.stat().st_size, 'sha256': digest(p)} for p in files], 'implementation_files': [{'path': str(p.relative_to(ROOT)), 'sha256': digest(p)} for p in sorted(IMPL.iterdir()) if p.is_file()], 'limitation': 'Hashes bind this delivery. Subsequent human edits require a new revision and manifest.'})
print(json.dumps(verification, ensure_ascii=True, indent=2))
