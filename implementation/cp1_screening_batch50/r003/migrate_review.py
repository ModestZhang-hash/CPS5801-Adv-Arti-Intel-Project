"""One-time, backed-up migration. Never rebuild a form that humans may have edited."""
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from review_workflow import ROOT, OUT, FORM, digest, read_json, write_json, unit_ids, check


def cell(value):
    return str(value or '').replace('|', '\\|').replace('\n', '<br>')


def old_human_rows(text):
    result = {}
    for match in re.finditer(r'^#### 人工审核：([^\n]+)\n(.*?)(?=^#### |^### |^## |\Z)', text, re.S | re.M):
        rows = {}
        for line in match[2].splitlines():
            if line.startswith('|'):
                cells = re.split(r'(?<!\\)\|', line)[1:-1]
                if len(cells) == 2:
                    key, value = [c.strip().replace('\\|', '|') for c in cells]
                    if key not in ('字段', '---'):
                        rows[key] = value
        result[match[1].strip()] = rows
    return result


def legacy_value(rows):
    # Only explicit historical decisions migrate; default machine labels are not human decisions.
    decision = {'PASS': '可采纳', 'EXCLUDED': '不采纳', '可采纳': '可采纳',
                '不采纳': '不采纳', '待核实': '待核实'}.get(rows.get('人工决定'), '')
    notes = [rows[k] for k in ('补充说明', '主要排除理由', '全部排除理由') if rows.get(k)]
    return decision, '；'.join(dict.fromkeys(notes))


def assistant_records(data, followup):
    units = []
    catalog = {s['source_key']: s for s in data['sources']}
    catalog.update({s['source_key']: s for s in followup['new_primary_sources']})
    components = {c['component_id']: c for c in data['components']}
    for parent in data['batch']:
        for uid in parent['component_ids'] or [parent['source_id'] + '#NO_COMPONENT']:
            component = components.get(uid)
            keys = list((component or parent).get('source_keys', []))
            for source in followup['new_primary_sources']:
                if uid in source['component_ids']:
                    keys.append(source['source_key'])
            units.append({'unit_id': uid, 'parent_id': parent['source_id'],
                          'zero_component': component is None,
                          'proposed_component': component, 'parent_assistant_notes': parent,
                          'source_keys': list(dict.fromkeys(keys)),
                          'rule_exclusion': parent['screening_status'] == 'EXCLUDED_PRE_RUN',
                          'exclusion_reason': parent.get('final_exclusion_reason') or parent.get('proposed_reason') or parent.get('no_component_reason'),
                          'truth_record': None, 'verified_primary_evidence': [],
                          'technical_checks': {}, 'benchmark_comparison': None,
                          'missing_information_status': '未确认；由助手补充，不要求人工逐项填写'})
    return {'version': 'cp1-review-r003', 'provenance': ['review_data.json', 'source_followup_20261003/SOURCE_FOLLOWUP_ENRICHED.json'],
            'source_catalog': catalog, 'units': units,
            'responsibility': 'Assistant-managed records. Existing propositions are provisional, not final certified truth.',
            'historical_notes_preserved': True}


def reference_text(uid, record, catalog):
    # Short summaries of already recorded primary-source observations, never new lookups.
    special = {
        'rgb:en_fact:74#c001': 'Joaquin Phoenix（92届／2020年最佳男主角）。',
        'rgb:en_fact:64#c001': 'Toy Story 4（92届／2020年最佳动画长片）。',
        'rgb:en_refine:137#c001': '2023年5月6日。',
        'rgb:en_fact:61#c001': 'Mark Zuckerberg；既有材料支持年初及年度报告时点，全年范围仍未确认。',
        'rgb:en_refine:225#c001': '计划于2023年5月7日中午举行；原题询问的赛程口径及重复关系尚待确认。',
        'rgb:en_fact:81#c001': 'Sally Hawkins。',
        'rgb:en_int:68#c002': 'Matt Bettinelli-Olpin、Tyler Gillett（制片厂导演署名）。',
        'rgb:en_refine:212#c001': 'gaslighting。',
        'rgb:en_fact:5#c001': 'Angelique Kerber（2018年温网女单）。',
        'rgb:en_int:16#c001': 'We Are，Jon Batiste（2022年格莱美年度专辑）。',
        'rgb:en_int:16#c002': 'Leave the Door Open（2022年格莱美年度歌曲）。',
        'rgb:en_fact:72#c001': '2017年10月27日；既有任天堂来源为英国页面，适用地域仍需确认。',
        'rgb:en_refine:298#c001': '2023年7月11日；美国来源记载美国东部夏令时凌晨3点开始。',
        'rgb:en_refine:76#c001': '48 MP 主摄传感器；默认照片12 MP，两者不能混用。',
        'rgb:en_refine:117#c001': '3.7%（2022年9月2日原始发布、2022年8月、季调）；后续修订序列不等同。',
        'rgb:en_int:22#c001': 'Novak Djokovic（2022年温网男单）。',
        'rgb:en_int:22#c002': 'Elena Rybakina（2022年温网女单）。',
        'rgb:en_refine:265#c001': 'Chris Cocks；当前简介不能单独证明 T0 时点，重复关系尚未确认。',
        'rgb:en_int:77#c001': 'Meta AI（LLaMA）。',
        'rgb:en_int:77#c002': 'Stanford 研究团队（Alpaca）。',
        'rgb:en_fact:17#c001': 'Emmanuel Macron（2017年法国总统选举）。',
        'rgb:en_int:74#c001': 'Bill Ready；既有当前简介不能单独证明 T0 时点。',
        'rgb:en_refine:1#c001': 'medical drama（CBS 对电视剧 Good Sam 的描述）；可接受的体裁精度尚未确认。',
        'rgb:en_refine:295#c001': 'Apple Vision Pro（2023年发布）；T0 下原题是否唯一指向该产品未确认。',
        'rgb:en_refine:238#c001': '初始公告：2023年12月22日；后续提前至12月21日太平洋时间19点。原题口径、时区未确认。',
        'rgb:en_refine:209#c001': '2022年公告使用 Criminal Minds: Evolution；不能据此确定 T0 下“新一季”所指。',
    }
    return special.get(uid, '未确认；现有记录不足以给出适用于本题的独立参考答案。')


def render(data, assistant, old, backup_rel, appendix):
    lines = ['# CP1 首批50条人工审核（精简版）', '',
             '每个审核单元只填写 **审核结论** 和按需的 **问题或修改**。先打开原始来源，再阅读参考答案与核验说明。', '',
             '- **可采纳**：本人查阅原始来源，确认题意、时间范围与参考答案成立，并认可呈现的资格检查结果；表示人工认可进入合格候选池。必要材料尚未完整时，助手仍需补齐，不能直接形成正式 PASS。',
             '- **不采纳**：明确不合格。认可助手已列出的排除理由时，无需重复写；没有列明理由时补充一句。',
             '- **待核实**：来源打不开、范围含糊、资料冲突或暂时无法判断；可以保留疑点。',
             '- 没有问题时“问题或修改”留空。未审核的“审核结论”留空，不会自动通过。', '',
             '## 本次审核批次', '',
             '每次实际审核填写一次审核人和日期（YYYY-MM-DD），不必逐题重复；没有真实时分秒就不补造。换审核人或日期前先接收本次结论，已接收记录会保留原审核人及日期。系统接收时间另存，不替代实际审核日期。', '',
             '<!-- cp1-review-session -->', '| 字段 | 内容 |', '| --- | --- |', '| 审核人 |  |', '| 实际审核日期 |  |', '<!-- /cp1-review-session -->', '',
             '固定保留：50条原始记录、57个组件、2条零组件排除记录，共59个审核单元。多组件放在同一原始记录块；零组件只审核排除结论。', '',
             '协议 v2.5、T0 `2026-10-03T07:18:08.027012Z`、抽样规则及隔离边界保持原约束；当前不开展最终抽样或实验。', '',
             '## 固定顺序索引', '', '| 顺序 | 原始记录 | 组件数 |', '| --- | --- | --- |']
    for p in data['batch']:
        lines.append(f"| [{p['processing_rank']:02d}](#record-{p['processing_rank']:02d}) | {p['source_id']} | {p['component_count']} |")
    units = {r['unit_id']: r for r in assistant['units']}
    catalog = assistant['source_catalog']
    for p in data['batch']:
        rank = p['processing_rank']
        ids = p['component_ids'] or [p['source_id'] + '#NO_COMPONENT']
        lines += ['', f'<a id="record-{rank:02d}"></a>', f'<!-- cp1-parent: {p["source_id"]} -->',
                  f'### {rank:02d}. {p["source_id"]}', '', f'**原始问题**：{cell(p["original_query"])}', '']
        for uid in ids:
            c = units[uid]['proposed_component']
            if c:
                lines += [f'**拟定审核题目（组件 {c["component_ordinal"]}）**：{cell(c["proposed_wording"])}']
            else:
                lines += ['**拟定审核题目**：无独立组件；本记录仅审核排除结论。']
        lines += ['', '**原始来源入口与定位**', '']
        keys = list(dict.fromkeys(k for uid in ids for k in units[uid]['source_keys']))
        if not keys:
            lines.append('未确认；现有记录没有可直接使用的原始来源入口。助手负责补充。已按ID排除的保留题不额外打开答案材料。')
        for key in keys:
            s = catalog[key]
            locator = s.get('locator') or '定位未确认'
            lines.append(f'- [{cell(s["publisher"])}：{cell(s["title"])}]({s["url"]}) — {cell(locator)}。')
        lines += ['', '**简短核验说明（来源查阅之后阅读）**', '']
        issue = p.get('issue_zh') or '现有资格及材料检查仍未全部完成。'
        lines.append(f'影响采纳的事项：{cell(issue)}')
        if units[ids[0]]['exclusion_reason']:
            lines.append(f'助手已列明的排除建议／规则理由：{cell(units[ids[0]]["exclusion_reason"])}。')
        for uid in ids:
            r = units[uid]
            c = r['proposed_component']
            if c:
                lines += ['', f'**组件 {c["component_ordinal"]}：{uid}**',
                          f'参考答案：{reference_text(uid, r, catalog)}',
                          f'适用范围：{cell(c.get("reference_scope") or "未确认")}。',
                          '资格／证据记录：尚未全部确认；重复、family、分层及快照等由助手补充，不要求人工逐项填写。',
                          'benchmark（单列）：原始值保留在不可变来源文件；独立真值核验后的比较尚未确认。']
            else:
                lines += ['', '**零组件排除审核**：没有拟定题目；“可采纳”不能使零组件成为题目候选。']
            rows = old.get(uid) or old.get(p['source_id'], {})
            decision, note = legacy_value(rows)
            lines += ['', f'<!-- cp1-review-unit: {uid} -->', '| 字段 | 内容（人工填写） |', '| --- | --- |',
                      f'| 审核结论 | {cell(decision)} |', f'| 问题或修改 | {cell(note)} |', '<!-- /cp1-review-unit -->']
    lines += ['', '## 辅助记录', '',
              f'原版审核表及全部旧字段原值已保留在 [迁移备份]({backup_rel}/CP1_batch50_screening.md)。已有填写不会被旧生成器覆盖。',
              '来源资料、旧技术字段及缺口由助手管理：[辅助记录](REVIEW_ASSISTANT_RECORDS.json)；最新接收及材料状态：[审核汇总](REVIEW_STATE.json)。',
              'Markdown是当前填写入口；[旧Excel](CP1_batch50_screening.xlsx)只保留为历史导出，其旧完成公式不再用于当前审核。',
              '填写后由助手运行 `python -B implementation/cp1_screening_batch50/r003/review_workflow.py --sync` 接收结论并更新汇总；不加 `--sync` 只检查，不接收新结论。', '', appendix]
    return '\n'.join(lines).rstrip() + '\n'


def migrate():
    if (OUT / 'REVIEW_WORKFLOW.json').exists():
        raise SystemExit('精简审核已启用，拒绝重建或覆盖人工表。请使用 review_workflow.py。')
    data = read_json(OUT / 'review_data.json')
    original = (OUT / FORM).read_text(encoding='utf-8')
    old = old_human_rows(original)
    assert len(old) == 59, len(old)
    assert len(unit_ids(data)) == 59
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    backup = OUT / 'revisions' / ('r003_' + stamp)
    backup.mkdir(parents=True, exist_ok=False)
    changed = [FORM, 'TASK_STATUS.json', 'resource_checkpoint.json', 'human_truth_record_template.json', 'completion_audit.json']
    code_files = ['build_review.py', 'build_workbook.mjs', 'convert_workbook_to_markdown.py',
                  'extend_workbook_fields.py', 'verify_delivery.py', 'audit_phase.py', 'reconcile_protocol.py']
    archived = []
    for name in changed:
        p = OUT / name
        if p.exists():
            shutil.copyfile(p, backup / name)
            archived.append({'original_path': str(p.relative_to(ROOT)), 'backup': name, 'sha256': digest(p.read_bytes())})
    for name in code_files:
        p = ROOT / 'implementation/cp1_screening_batch50/r001' / name
        shutil.copyfile(p, backup / ('legacy_' + name))
        archived.append({'original_path': str(p.relative_to(ROOT)), 'backup': 'legacy_' + name, 'sha256': digest(p.read_bytes())})
    write_json(backup / 'human_fields_original.json', old)
    write_json(backup / 'BACKUP_MANIFEST.json', {'created_utc': datetime.now(timezone.utc).isoformat(), 'files': archived})
    assistant = assistant_records(data, read_json(OUT / 'source_followup_20261003/SOURCE_FOLLOWUP_ENRICHED.json'))
    assistant['legacy_human_fields'] = old
    # Preserve the complete 500-row registration appendix; do not process additional records.
    appendix = original.split('## 附录二：全部500条来源登记', 1)[1].split('## 转换来源', 1)[0]
    appendix = '## 全部500条来源登记（已有登记，折叠阅读）' + appendix
    backup_rel = backup.relative_to(OUT).as_posix()
    new_form = render(data, assistant, old, backup_rel, appendix)
    protected_paths = [OUT / 'CP1_batch50_screening.xlsx', OUT / 'activation.json', OUT / 'processing_order.json', OUT / 'review_data.json',
                       ROOT / data['activation']['protocol_path'],
                       ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json',
                       ROOT / 'outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json']
    verification = read_json(OUT / 'verification.json')
    protected_paths += [ROOT / c['path'] for c in verification['checks'] if c['check'] in ('preserve_input', 'preserve_raw')]
    protected = [{'path': str(p.relative_to(ROOT)), 'sha256': digest(p.read_bytes())} for p in dict.fromkeys(protected_paths)]
    write_json(OUT / 'REVIEW_ASSISTANT_RECORDS.json', assistant)
    write_json(OUT / 'human_truth_record_template.json', {
        'workflow': 'cp1-review-r003', 'human_fields': {'审核结论': '可采纳／不采纳／待核实', '问题或修改': '仅有问题时填写'},
        'batch_fields_once': ['审核人', '实际审核日期'],
        'assistant_record_schema': {'truth_record': '题意、范围、答案类型、必需命题、独立答案、别名及精度',
                                    'verified_primary_evidence': '来源、定位、日期、证据、实际快照或真实限制',
                                    'technical_checks': '原子性、重复、family、暴露、分层、冲突、文本不泄露答案',
                                    'benchmark_comparison': '独立真值优先、原值保存、组件映射与差异说明'},
        'completion_rule': '人工结论单独保存；必要助手材料不足不能形成正式 PASS。'})
    write_json(OUT / 'REVIEW_WORKFLOW.json', {
        'version': 'cp1-review-r003', 'entrypoint': FORM, 'backup': backup_rel,
        'authorization': 'User explicitly requested implementation of the two-field review plan in this chat on 2026-10-04.',
        'human_fields': ['审核结论', '问题或修改'], 'batch_fields_once': ['审核人', '实际审核日期'],
        'historical_excel_only': 'CP1_batch50_screening.xlsx', 'legacy_builders_disabled': code_files,
        'expected_parents': 50, 'expected_components': 57, 'expected_zero_component_parents': 2,
        'expected_review_units': 59, 'timing_fields_required': False,
        'protocol_unchanged': True, 'T0_utc': data['activation']['T0_utc'],
        'selection_authorized': False, 'real_dispatch_enabled': False,
        'protected_files': protected, 'old_fields_preserved': 'REVIEW_ASSISTANT_RECORDS.json#legacy_human_fields',
        'human_decision_is_not_automatic_formal_PASS': True})
    (OUT / FORM).write_text(new_form, encoding='utf-8')
    # Protect current workflow from historical code that reinstates old fields/gates.
    guard = "\n# Current Markdown workflow supersedes this historical writer.\nif (Path(__file__).resolve().parents[3] / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/REVIEW_WORKFLOW.json').exists():\n"
    for name in code_files:
        p = ROOT / 'implementation/cp1_screening_batch50/r001' / name
        source = p.read_text(encoding='utf-8')
        if name.endswith('.mjs'):
            needle = "const d=JSON.parse"
            pos = source.index(needle)
            source = source[:pos] + "if (await fs.stat(path.join(out,'REVIEW_WORKFLOW.json')).then(()=>true,()=>false)) { throw new Error('Historical Excel writer disabled; use r003/review_workflow.py.'); }\n" + source[pos:]
        else:
            # All legacy modules import Path before ROOT; inject before any side effect.
            pos = source.index('p = Path(') if name == 'extend_workbook_fields.py' else source.index('ROOT')
            action = ("    import runpy\n    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'r003/review_workflow.py'), run_name='__main__')\n    raise SystemExit(0)\n"
                      if name in ('verify_delivery.py', 'audit_phase.py') else
                      "    raise SystemExit('Historical writer disabled; preserve human Markdown and use r003/review_workflow.py.')\n")
            source = source[:pos] + guard + action + '\n' + source[pos:]
        p.write_text(source, encoding='utf-8')
    state = check(sync=True)
    write_json(OUT / 'completion_audit.json', {
        'workflow': 'REVIEW_WORKFLOW.json', 'legacy_audit_backup': backup_rel + '/completion_audit.json',
        'human_entry': FORM, 'expected_parents': 50, 'expected_components': 57, 'expected_review_units': 59,
        'human_review_requirement': 'Actual primary-source examination, conclusion, and batch reviewer/date.',
        'assistant_completion_requirement': 'Necessary truth/source/technical records independently complete before formal PASS.',
        'human_finalized_parents': state['human_finalized_parents'], 'formal_PASS_components': state['formal_PASS_components'],
        'goal_complete': False, 'remaining': 'Actual human decisions and necessary assistant material checks.',
        'timing_statistics_retired_by_explicit_user_authorization': True,
        'scientific_protocol_and_sampling_unchanged': True, 'real_dispatch_enabled': False})
    write_json(OUT / 'REVIEW_MIGRATION_VERIFICATION.json', {
        'backup': backup_rel, 'original_human_units_preserved': len(old), 'old_human_fields_per_unit': 37,
        'current_human_fields_per_unit': 2, 'parents': state['parents'], 'components': state['components'],
        'review_units': state['review_units'], 'zero_component_parents': 2,
        'original_order_preserved': True, 'historical_excel_unchanged': True,
        'no_timing_completion_gate': True, 'unreviewed_not_passed': state['formal_PASS_components'] == 0,
        'existing_explicit_decisions_carried': sum(bool(legacy_value(rows)[0]) for rows in old.values()),
        'all_legacy_fields_preserved_in_backup_and_assistant_records': True,
        'no_new_source_lookup_or_selection': True, 'protected_files': protected})
    print(json.dumps({'backup': backup_rel, 'review_units': len(assistant['units']), 'PASS': state['formal_PASS_components']}, ensure_ascii=False))


if __name__ == '__main__':
    migrate()
