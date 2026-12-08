"""Deliver the two authorized tasks. This is not a batch closeout entrypoint."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from receive_review import ROOT, BASE, OUT, FORM, DECISIONS

def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(name, value):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2); stream.write('\n')
def link(path, label): return f'[{label}](<{path.resolve().as_posix()}>)'

receipt = read(OUT / 'HUMAN_REVIEW_RECEIPT.json')
independent_path = OUT / 'INDEPENDENT_FOLLOWUP_DECISIONS.json'
independent = read(independent_path)
pending = read(OUT / 'PENDING_13_INPUT.json')
benchmark_read = read(OUT / 'BENCHMARK_READ_AFTER_DECISION_SEAL.json')
assert sha(independent_path) == benchmark_read['independent_decision_sha256']
boundary = read(ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
protocol = ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md'
protected = [FORM, protocol, BASE / 'TASK_STATUS.json', BASE / 'REVIEW_ASSISTANT_RECORDS.json',
             ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json',
             ROOT / 'outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json']
before = {str(path.relative_to(ROOT)): sha(path) for path in protected}
assert sha(FORM) == receipt['source_form_sha256']
assert sha(protocol) == boundary['protocol_sha256'] == '1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1'
assert boundary['T0_utc'] == '2026-10-03T07:18:08.027012Z' and boundary['real_dispatch_enabled'] is False
assert [u['unit_id'] for u in independent['units']] == [u['unit_id'] for u in pending]
metadata = {path.stem.removesuffix('.access'): read(path) for path in (OUT / 'http').glob('*.access.json')}
old_manifest = read(BASE / 'http/STOLLINGS2022.access.json')
assert sha(BASE / 'http/STOLLINGS2022.pdf') == old_manifest['snapshot_sha256']
assert sha(OUT / 'HUMAN_FORM_RECEIVED_SNAPSHOT.md') == receipt['source_form_sha256']
for row in metadata.values():
    if row.get('extracted_text_path'):
        assert sha(ROOT / row['extracted_text_path']) == row['extracted_text_sha256']

benchmarks = {r['unit_id']: r for r in benchmark_read['units']}
review_map = {r['unit_id']: r for r in pending}
structural_codes = {'PRIOR_EXPOSURE', 'AMBIGUOUS_SCOPE', 'DUPLICATE_ALIAS'}
units = []
for original in independent['units']:
    row = dict(original)
    assert row['conclusion'] in DECISIONS
    row['received_human_review'] = review_map[row['unit_id']]
    row['assistant_investigation_complete'] = True
    row['additional_owner_source_lookup_task'] = False
    row['formal_PASS_created'] = False
    row['formal_full_frame_disposition_applied'] = False
    row['human_final_decision_overwritten'] = False
    row['sources'] = []
    for key in row['source_keys']:
        assert key in metadata
        entry = metadata[key]
        row['sources'].append({'key': key, 'url': entry['url'], 'access_utc': entry['access_utc'],
                               'access_metadata': str((OUT / 'http' / (key + '.access.json')).relative_to(ROOT)),
                               'access_metadata_sha256': sha(OUT / 'http' / (key + '.access.json')),
                               'response_status': entry.get('http_status'), 'error': entry.get('error'),
                               'extracted_text_path': entry.get('extracted_text_path'),
                               'extracted_text_sha256': entry.get('extracted_text_sha256'),
                               'evidence_strength': 'Access failure; use separately captured web body if specified' if entry.get('error') else 'Direct read of public page extraction; assess stated proposition and limitations',
                               'human_examination_claimed': False})
    for trace in row['web_traces']: assert (OUT / 'web_evidence' / trace).is_file()
    for local in row.get('local_evidence', []): assert (OUT / local).resolve().is_file()
    if row['conclusion'] == '可采纳':
        comparison = dict(benchmarks[row['unit_id']])
        comparison['comparison'] = 'BENCHMARK_MATCH'
        comparison['explanation'] = {
            'rgb:en_refine:210#c001': '原始Matt Rhule与独立来源人物相同；原始new措辞和时间锚定解释另存，不由答案相同反证题意。',
            'rgb:en_int:45#c002': '原answer2为Marwan Kenzari，与独立角色来源对应人物相同，未交换组件。',
            'rgb:en_int:1#c001': '原asnwer1为Kentucky Wildcats，与主办方Kentucky球队身份等价，2023组件未改写。',
            'rgb:en_fact:54#c001': '原始日期表达全部对应2020年11月15日，与同期制作方实际上线声明相同。'
        }[row['unit_id']]
        row['benchmark_comparison'] = comparison
        row['current_truth_material_status'] = 'ASSISTANT_SOURCE_DERIVED_PROPOSITION_RECORDED_NOT_HUMAN_PASS'
    else:
        row['benchmark_comparison'] = None
        row['current_truth_material_status'] = 'DOCUMENTED_STRUCTURAL_NONADMISSION' if row['reason_code'] in structural_codes else 'PENDING_SCREEN_NOT_ELIGIBLE_UNTIL_AUTHORIZED_FULL_FRAME_FREEZE'
    units.append(row)

counts = dict(Counter(u['conclusion'] for u in units))
assert counts == {'可采纳': 4, '不采纳': 9}
gap_ids = [u['unit_id'] for u in units if u['conclusion'] == '不采纳' and u['reason_code'] not in structural_codes]
assert len(gap_ids) == 6
results = {'version': 'cp1-next150-pending13-followup-results-r008', 'created_utc': datetime.now(timezone.utc).isoformat(),
           'task1_complete': True, 'task2_assistant_investigations_completed': 13, 'task2_total': 13,
           'task2_complete_meaning': 'All 13 assistant investigations and evidence-based recommendations delivered. This does not claim all 13 truths established: 4 source-derived accepted recommendations, 3 structural nonadmission recommendations, 6 source/time coverage failures recommended not admitted.',
           'assistant_conclusion_counts': counts, 'source_derived_accepted_recommendations': 4,
           'structural_nonadmission_recommendations': 3, 'evidence_gap_nonadmission_recommendations': 6,
           'scientific_truth_gaps_remaining': gap_ids, 'evidence_gaps_are_not_claimed_resolved': True,
           'additional_owner_source_lookup_tasks': 0, 'formal_PASS_created': 0,
           'human_receipt': 'HUMAN_REVIEW_RECEIPT.json', 'human_receipt_sha256': sha(OUT / 'HUMAN_REVIEW_RECEIPT.json'),
           'independent_decision_sha256': sha(independent_path),
           'actual_preflight': 'outputs/cp1_isolation/r001/checks/20261014T041535290753Z/ISOLATION_PREFLIGHT.json',
           'T0_utc': boundary['T0_utc'], 'protocol_sha256': boundary['protocol_sha256'],
           'batch_closeout_started': False, 'batch_closeout_authorized': False, 'selection_authorized': False,
           'real_dispatch_enabled': False, 'waiting_for': 'User formal confirmation of these two delivered tasks; only afterward request batch closeout authorization',
           'units': units}
save('FOLLOWUP_RESULTS.json', results)

shorts = {
 4: 'Matt Rhule；保留最近任命关系并锚定T0，官方任命、续约及T0前后身份材料支持。',
 5: '与已执行Q16冠军组件重叠；备注中的教练问题不属于本题。',
 7: 'Marwan Kenzari；发行方演员角色声明明确对应Ishmael。',
 9: '已核对金额属于美加合计，未取得美国单独最终首周末金额。',
 17: 'Kentucky；主办方明确2022年20比17胜Iowa，保留2023组件结论。',
 38: 'Fox与Netflix改编项目有不同导演；原题未指定版本。',
 91: '2020-11-15；同期制作方明确当天已上线，全10集可观看。',
 99: '2026参赛已改变旧2022时间线；完整最后比赛档案未闭合。',
 112: '未取得负责机关支持姓名与杀害事实的原始记录。',
 114: '60万美元是PO Total，不能据此认定实际支付的和解款。',
 124: 'Crocker离任后，监督者、副总监不能直接当作新总监。',
 135: '与第042条组件1重复；结论是不采纳，重复只写入理由。',
 145: '当前组合页和2025公告未给出覆盖固定T0的所有权有效记录。'
}
lines = ['# CP1 后续150条审核接收与13个待核实组件核验报告', '',
         f'审核人：{receipt["reviewer"]}。实际审核日期：{receipt["actual_review_date"]}；原填写值 {receipt["actual_review_date_raw"]} 已保留，未补造查阅时分秒。', '',
         '180个组件的人工结论、备注和身份日期已接收：可采纳93、不采纳74、待核实13，无留空或非法选项。原人工表保留。', '',
         '**13项助手查证及处理建议已完成：可采纳4、不采纳9。** 9项中，3项有明确资格排除理由，6项未取得协议要求的完整来源或时间适用证据。后6项属于本次建议不入池，不能称为真值已经建立或事实已被证伪；机读材料继续保留待完整框架冻结处理的状态。', '',
         '这些是助手核验结论，不替代真实人工来源查阅声明，也未生成正式PASS。用户无需承担这13项的来源查找任务。', '',
         '本次工作范围是审核资料接收和13项助手核验。本批收尾、候选资格全面核对、最终选题与真实实验均尚未启动。先等待用户正式确认上述两项工作完成，再单独征求收尾授权。', '',
         '## 13个组件的助手核验结论', '', '| 本批记录 | 组件 | 结论 | 结果或原因 |', '| --- | --- | --- | --- |']
for row in units:
    lines.append(f'| {row["batch_rank"]:03d} | {row["component"]} | {row["conclusion"]} | {shorts[row["batch_rank"]]} |')
lines += ['', '## 逐项证据与范围说明', '']
for row in units:
    lines += [f'### 第{row["batch_rank"]:03d}条组件{row["component"]}', '',
              f'组件ID：`{row["unit_id"]}`。助手核验结论：**{row["conclusion"]}**。', '',
              f'题目：{row["proposed_wording"]}', '', row['reason'], '']
    if row['answer'] is not None: lines += [f'独立来源参考答案：**{row["answer"]}**。', '']
    if row.get('temporal_inference'): lines += [row['temporal_inference'], '']
    lines += ['证据定位：' + row['locator'], '']
    if row['sources']:
        lines += ['来源：' + '；'.join(f'[{s["key"]}]({s["url"]})' for s in row['sources']), '']
    if row.get('source_urls'):
        lines += ['补充来源：' + '；'.join(f'[来源{n+1}]({url})' for n, url in enumerate(row['source_urls'])), '']
    if row.get('local_evidence'):
        lines += ['本地证据：' + '；'.join(link(OUT / value, (OUT / value).name) for value in row['local_evidence']), '']
    lines += ['材料限制：' + row['limitation'], '']
    if row['benchmark_comparison']:
        lines += ['原始答案比较：' + row['benchmark_comparison']['explanation'], '']
lines += ['## 接收记录与验证', '',
          link(OUT / 'HUMAN_REVIEW_RECEIPT.json', '180个组件的人工审核接收记录') + '；' + link(OUT / 'FOLLOWUP_RESULTS.json', '13项机器可读核验结果') + '；' + link(OUT / 'SOURCE_MANIFEST.json', '证据文件与哈希清单') + '；' + link(OUT / 'VALIDATION.json', '交付验证记录'), '',
          '本次完整AppContainer预检通过，三个slot各820次受限文件读取被拒绝；随后门禁通过。协议v2.5、既定T0和封存基线保持原值。新证据仅保存在可信研究管理区。', '']
report = '\n'.join(lines)
assert report.count('### 第') == 13
with (OUT / 'FOLLOWUP_REPORT.md').open('x', encoding='utf-8', newline='\n') as stream: stream.write(report)
after = {str(path.relative_to(ROOT)): sha(path) for path in protected}
assert before == after
save('VALIDATION.json', {'passed': True, 'verified_utc': datetime.now(timezone.utc).isoformat(),
                         'human_receipt_parents': 150, 'human_receipt_units': 180,
                         'only_13_pending_ids_processed': True, 'assistant_conclusion_counts': counts,
                         'no_human_decision_or_source_exam_fabricated': True, 'formal_PASS_created': 0,
                         'protected_files_unchanged_during_delivery': before,
                         'source_text_hashes_checked': sum(bool(m.get('extracted_text_path')) for m in metadata.values()),
                         'sealed_existing_pdf_hash_checked': True, 'existing_raw_file_and_selected_line_hashes_checked': True,
                         'full_source_time_gaps_not_hidden': gap_ids, 'batch_closeout_started': False,
                         'real_dispatch_enabled': False})
progress = {'task1_complete': True, 'task2_assistant_investigations_completed': 13, 'task2_total': 13,
            'assistant_conclusion_counts': counts, 'truths_established_by_assistant': 4,
            'evidence_gap_nonadmission_recommendations': 6, 'additional_owner_source_lookup_tasks': 0,
            'batch_closeout_started': False, 'awaiting_user_completion_confirmation': True,
            'closeout_authorization_request_sent': False}
(OUT / 'TASK_PROGRESS.json').write_text(json.dumps(progress, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
manifest = []
for path in sorted(OUT.rglob('*')):
    if path.is_file() and path.name != 'SOURCE_MANIFEST.json':
        manifest.append({'path': str(path.relative_to(ROOT)), 'sha256': sha(path), 'bytes': path.stat().st_size})
save('SOURCE_MANIFEST.json', {'version': 'cp1-followup-delivery-manifest-r008', 'files': manifest,
                               'metadata_extraction_is_not_original_page_snapshot': True})
print(json.dumps({'task1_complete': True, 'task2_assistant_work_completed': 13, 'conclusions': counts,
                  'scientific_evidence_gap_nonadmissions': 6, 'formal_PASS_created': 0,
                  'report': str((OUT / 'FOLLOWUP_REPORT.md').resolve()), 'validation_passed': True}, ensure_ascii=False))
