from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET
import posixpath
import re
import json
import hashlib
from datetime import datetime, timedelta, timezone
from collections import defaultdict


# Current Markdown workflow supersedes this historical writer.
if (Path(__file__).resolve().parents[3] / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/REVIEW_WORKFLOW.json').exists():
    raise SystemExit('Historical writer disabled; preserve human Markdown and use r003/review_workflow.py.')

ROOT = Path.cwd()
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
SOURCE = OUT / 'CP1_batch50_screening.xlsx'
TARGET = OUT / 'CP1_batch50_screening.md'
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
before = hashlib.sha256(SOURCE.read_bytes()).hexdigest()

def col(n):
    result = ''
    while n:
        n, r = divmod(n - 1, 26)
        result = chr(65 + r) + result
    return result

with zipfile.ZipFile(SOURCE) as z:
    shared = [''.join(el.itertext()) for el in ET.fromstring(z.read('xl/sharedStrings.xml'))]
    style_root = ET.fromstring(z.read('xl/styles.xml'))
    number_formats = {int(el.attrib['numFmtId']): el.attrib['formatCode'] for el in style_root.findall('m:numFmts/m:numFmt', NS)}
    styles = [int(el.attrib.get('numFmtId', '0')) for el in style_root.findall('m:cellXfs/m:xf', NS)]
    rels = {el.attrib['Id']: el.attrib['Target'] for el in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    sheets = {}
    for entry in ET.fromstring(z.read('xl/workbook.xml')).findall('m:sheets/m:sheet', NS):
        target = rels[entry.attrib[REL]]
        target = target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join('xl', target))
        cells = {}
        for cell in ET.fromstring(z.read(target)).findall('m:sheetData/m:row/m:c', NS):
            v = cell.find('m:v', NS)
            inline = cell.find('m:is', NS)
            value = None
            if v is not None:
                value = shared[int(v.text)] if cell.attrib.get('t') == 's' else v.text
                if cell.attrib.get('t') == 'b':
                    value = 'TRUE' if value == '1' else 'FALSE'
                fmt = number_formats.get(styles[int(cell.attrib.get('s', '0'))], '')
                if cell.attrib.get('t', 'n') == 'n' and 'yyyy' in fmt.lower() and value is not None:
                    dt = datetime(1899, 12, 30) + timedelta(days=float(value))
                    value = dt.strftime('%Y-%m-%d %H:%M:%S') + (' UTC' if 'UTC' in fmt else '')
            elif inline is not None:
                value = ''.join(inline.itertext())
            cells[cell.attrib['r']] = {'value': value, 'formula': cell.findtext('m:f', None, NS)}
        sheets[entry.attrib['name']] = cells

def cell(name, ref):
    return sheets[name].get(ref, {}).get('value')

def rows(name, width):
    headers = [cell(name, f'{col(c)}5') for c in range(1, width + 1)]
    result = []
    row_numbers = sorted({int(re.search(r'\d+$', ref).group()) for ref in sheets[name] if int(re.search(r'\d+$', ref).group()) >= 6})
    for r in row_numbers:
        values = [cell(name, f'{col(c)}{r}') for c in range(1, width + 1)]
        if any(v is not None for v in values):
            result.append((r, values))
    return headers, result

batch_headers, batch = rows('首批50条', 13)
component_headers, components = rows('组件记录', 12)
human_headers, human = rows('人工审阅', 41)
source_headers, sources = rows('原始来源', 12)
frame_headers, frame = rows('全部500条', 12)
assert [len(batch), len(components), len(human), len(sources), len(frame)] == [50, 57, 59, 34, 500]
assert [int(values[0]) for _, values in batch] == list(range(1, 51))

def inline(value):
    if value is None:
        return ''
    return str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('\\', '\\\\').replace('|', '\\|').replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br>')

lines = []
def add(text=''):
    lines.append(text)

def table(headers, data):
    add('| ' + ' | '.join(inline(v) for v in headers) + ' |')
    add('| ' + ' | '.join('---' for _ in headers) + ' |')
    for row in data:
        add('| ' + ' | '.join(inline(v) for v in row) + ' |')
    add()

def fields(headers, values, indexes=None):
    selected = range(1, len(headers) + 1) if indexes is None else indexes
    table(['字段', '内容（可直接修改）'], [(headers[c-1], values[c-1]) for c in selected])

by_parent = defaultdict(list)
human_by_parent = defaultdict(list)
for r, values in components:
    by_parent[values[1]].append((r, values))
for r, values in human:
    human_by_parent[values[1]].append((r, values))
sources_by_key = {values[0]: (i, values) for i, (_, values) in enumerate(sources, 1)}
groups = [
    ('审核决定与用时', [4, 5, 6, 7, 8, 30, 40, 31]),
    ('执行文本、范围与独立真值', [9, 10, 33, 34, 11, 12]),
    ('本人查阅的原始来源与证据', [13, 14, 15, 16, 17, 18, 19, 38]),
    ('快照许可与冲突处理', [37, 20, 21, 22, 39]),
    ('benchmark比较及资格检查', [23, 35, 24, 36, 25, 26, 27, 28, 29, 41]),
]
assert sorted([1, 2, 3, 32] + [c for _, indexes in groups for c in indexes]) == list(range(1, 42))

add('# CP1 首批50条人工审阅记录')
add()
add('转换日期：2026-10-03。数据来源：当前保存的 `CP1_batch50_screening.xlsx`。')
add()
add('按固定顺序审阅下列50条原始记录。每条先列原表记录和拟定组件，再列可编辑的人工审核字段。空白单元格保持空白，已有内容原样保留。组件的拟定文本和拟定U/H仍需人工确认。')
add()
add('汇总及“人工完成”“记录完整性”等结果保留Excel保存时的值。Markdown不会自动计算、执行下拉校验或同步原Excel；填写后需要重新汇总和检查。')
add()
add('人工审核时先独立查阅原始来源，再比较benchmark。有效分钟填写实际投入，共用查阅时间只记一次或分摊。无法复制快照时保留实际限制说明。')
add()
add('## 阶段汇总')
add()
table([cell('阶段汇总', f'{c}4') for c in ['A', 'B', 'C']], [[cell('阶段汇总', f'{c}{r}') for c in ['A', 'B', 'C']] for r in range(5, 18)])
table([cell('阶段汇总', f'{c}20') for c in ['A', 'B', 'C']], [[cell('阶段汇总', f'{c}{r}') for c in ['A', 'B', 'C']] for r in range(21, 26)])
table(['项目', '当前记录', '说明'], [[cell('阶段汇总', f'{c}{r}') for c in ['A', 'B', 'C']] for r in range(28, 31)])
add('## 固定顺序索引')
add()
add(cell('首批50条', 'A3') or '')
add()
add('| 顺序 | 来源ID | 原始问题 | 组件数 | 规则记录状态 |')
add('| --- | --- | --- | --- | --- |')
for _, values in batch:
    rank = int(values[0])
    add(f'| [{rank:02d}](#record-{rank:02d}) | {inline(values[1])} | {inline(values[3])} | {inline(values[4])} | {inline(values[5])} |')
add()
add('## 逐条记录与人工审核')
add()
add('原表组件说明：' + (cell('组件记录', 'A3') or ''))
add()
add('原表人工填写说明：' + (cell('人工审阅', 'A3') or ''))
add()
rendered_human = []
rendered_components = []
for parent_row, values in batch:
    rank, parent_id = int(values[0]), values[1]
    add(f'<a id="record-{rank:02d}"></a>')
    add()
    add(f'### {rank:02d}. {parent_id}')
    add()
    add('#### 原始记录')
    add()
    fields(batch_headers, values)
    keys = [k.strip() for k in (values[9] or '').split(',') if k.strip()]
    if keys:
        links = []
        for key in keys:
            if key in sources_by_key:
                i, source = sources_by_key[key]
                links.append(f'[{inline(key)}](#source-{i:02d})')
        if links:
            add('来源访问记录：' + '、'.join(links) + '。')
            add()
    parent_components = by_parent.get(parent_id, [])
    assert len(parent_components) == int(values[4])
    if not parent_components:
        add('此原始记录未产生组件；下方保留对应的零组件审核记录。')
        add()
    for component_row, component in parent_components:
        add(f'#### 拟定组件：{component[0]}')
        add()
        fields(component_headers, component)
        rendered_components.append(component[0])
    assert human_by_parent[parent_id]
    for human_row, review in human_by_parent[parent_id]:
        add(f'#### 人工审核：{review[0]}')
        add()
        fields(human_headers, review, [1, 2, 3])
        for label, indexes in groups:
            add(f'##### {label}')
            add()
            fields(human_headers, review, indexes)
        add('##### Excel导出时的完整性结果')
        add()
        fields(human_headers, review, [32])
        rendered_human.append(review[0])
    add('---')
    add()

add('## 附录一：原始来源发现与访问记录')
add()
add(cell('原始来源', 'A3') or '')
add()
add('“辅助核验命题”保留原表助手笔记；对应人工审核中的独立答案仍按原表内容记录。')
add()
for i, (_, source) in enumerate(sources, 1):
    add(f'<a id="source-{i:02d}"></a>')
    add()
    add(f'### 来源 {i:02d}：{source[0]}')
    add()
    fields(source_headers, source)

add('## 附录二：全部500条来源登记')
add()
add(cell('全部500条', 'A3') or '')
add()
add('<details>')
add('<summary>展开完整500条来源登记表</summary>')
add()
table(frame_headers, [values for _, values in frame])
add('</details>')
add()
add('## 转换来源')
add()
add(f'- 原Excel文件：`{SOURCE.name}`')
add(f'- 原Excel SHA-256：`{before}`')
add('- 六个工作表的单元格数据均已映射至本文；公式使用已保存结果，空白人工字段保持空白。')
add()

markdown = '\n'.join(lines)
assert len(re.findall(r'^### \d{2}\. rgb:', markdown, re.M)) == 50
assert len(rendered_components) == len(set(rendered_components)) == 57
assert len(rendered_human) == len(set(rendered_human)) == 59
assert set(rendered_components) == {values[0] for _, values in components}
assert set(rendered_human) == {values[0] for _, values in human}
for _, values in batch:
    assert inline(values[3]) in markdown
for name, headers, sheet_rows in [
    ('首批50条', batch_headers, batch), ('组件记录', component_headers, components),
    ('人工审阅', human_headers, human), ('原始来源', source_headers, sources), ('全部500条', frame_headers, frame),
]:
    for _, values in sheet_rows:
        for value in values:
            if value is not None:
                assert inline(value) in markdown, (name, value)
for line in lines:
    if line.startswith('| '):
        separators = re.findall(r'(?<!\\)\|', line)
        assert len(separators) in [3, 4, 6, 13], line
if TARGET.exists():
    raise FileExistsError('Markdown already exists; preserve human edits and select a new conversion revision.')
TARGET.write_text(markdown, encoding='utf-8')
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == before
check = {'source': str(SOURCE), 'output': str(TARGET), 'source_sha256': before, 'source_unchanged': True, 'output_sha256': hashlib.sha256(TARGET.read_bytes()).hexdigest(), 'parent_review_sections': 50, 'components_preserved': 57, 'human_review_records_preserved': 59, 'human_fields_per_record': 41, 'source_records_preserved': 34, 'full_frame_rows_preserved': 500, 'sheet_names_preserved': list(sheets), 'all_nonempty_table_values_preserved': True, 'markdown_table_structure_checked': True, 'formulas': 'Saved cell results only; no live recalculation in Markdown.'}
(OUT / 'markdown_conversion_verification.json').write_text(json.dumps(check, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(check, ensure_ascii=True, indent=2))
