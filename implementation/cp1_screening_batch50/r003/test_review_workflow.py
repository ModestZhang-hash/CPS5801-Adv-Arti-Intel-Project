"""Regression tests for meaningful decision receipt, preservation and PASS safety."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from migrate_review import assistant_records, legacy_value, old_human_rows, render
from review_workflow import OUT, FORM, check, digest, parse_form, read_json, unit_ids, write_json


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = read_json(OUT / 'review_data.json')
        self.assistant = assistant_records(self.data, read_json(OUT / 'source_followup_20261003/SOURCE_FOLLOWUP_ENRICHED.json'))
        self.text = render(self.data, self.assistant, {}, 'revisions/test', '')
        self.uid = unit_ids(self.data)[0]
        self.temp = tempfile.TemporaryDirectory()
        self.out = Path(self.temp.name)
        write_json(self.out / 'review_data.json', self.data)
        write_json(self.out / 'REVIEW_ASSISTANT_RECORDS.json', self.assistant)
        write_json(self.out / 'REVIEW_WORKFLOW.json', {'protected_files': []})
        self.save()

    def tearDown(self):
        self.temp.cleanup()

    def save(self):
        (self.out / FORM).write_text(self.text, encoding='utf-8')

    def session(self, reviewer='Reviewer A', actual='2026-10-03'):
        self.text = self.text.replace('| 审核人 |  |', f'| 审核人 | {reviewer} |')
        self.text = self.text.replace('| 实际审核日期 |  |', f'| 实际审核日期 | {actual} |')

    def decide(self, uid, decision, note=''):
        marker = f'<!-- cp1-review-unit: {uid} -->'
        start = self.text.index(marker)
        end = self.text.index('<!-- /cp1-review-unit -->', start)
        table = '\n| 字段 | 内容（人工填写） |\n| --- | --- |\n'
        table += f'| 审核结论 | {decision} |\n| 问题或修改 | {note} |\n'
        self.text = self.text[:start] + marker + table + self.text[end:]
        self.save()

    def test_coverage_and_only_two_unit_fields(self):
        session, values, _ = parse_form(self.text, unit_ids(self.data))
        self.assertEqual(59, len(values))
        self.assertEqual(2, sum(uid.endswith('#NO_COMPONENT') for uid in values))
        self.assertEqual({'审核人': '', '实际审核日期': ''}, session)
        for forbidden in ('开始 UTC', '结束 UTC', '有效分钟', '剩余工时', '原子性已确认'):
            self.assertNotIn(forbidden, self.text)
        result = check(self.out, sync=True)
        self.assertEqual(0, result['formal_PASS_components'])
        self.assertEqual(0, result['human_received_units'])
        self.assertFalse((self.out / 'REVIEW_LOG.jsonl').exists())

    def test_minimal_accept_receives_without_timing_but_materials_block_pass(self):
        self.session()
        self.decide(self.uid, '可采纳')
        result = check(self.out, sync=True)
        self.assertEqual(1, result['human_received_units'])
        self.assertEqual(1, result['human_finalized_parents'])
        self.assertEqual(0, result['formal_PASS_components'])
        self.assertTrue(result['units'][0]['assistant_record_gaps'])

    def test_missing_batch_identity_date_is_draft(self):
        self.decide(self.uid, '可采纳')
        result = check(self.out, sync=True)
        self.assertEqual(0, result['human_received_units'])
        self.assertEqual(0, result['formal_PASS_components'])

    def test_year_first_slash_date_normalizes_receipt_without_editing_form(self):
        self.session(reviewer='Joe', actual='2026/10/4')
        self.decide(self.uid, '可采纳')
        before = (self.out / FORM).read_bytes()
        result = check(self.out, sync=True)
        self.assertEqual('2026-10-04', result['units'][0]['actual_review_date'])
        self.assertEqual('Joe', result['units'][0]['reviewer'])
        self.assertEqual(before, (self.out / FORM).read_bytes())
        self.assertEqual(digest(before), result['markdown_sha256'])

    def test_ambiguous_and_impossible_review_dates_rejected(self):
        for actual in ('10/4/2026', '2026/2/29', '2026/13/4', '2026-02-29'):
            with self.subTest(actual=actual):
                bad = self.text.replace('| 实际审核日期 |  |', f'| 实际审核日期 | {actual} |')
                with self.assertRaises(ValueError):
                    parse_form(bad, unit_ids(self.data))

    def test_all_pending_is_complete_submission_but_not_finalized(self):
        self.session()
        self.text = self.text.replace('| 审核结论 |  |', '| 审核结论 | 待核实 |')
        self.save()
        result = check(self.out, sync=True)
        self.assertEqual(59, result['human_received_units'])
        self.assertEqual(50, result['human_reviewed_parents'])
        self.assertTrue(result['human_review_submission_complete'])
        self.assertEqual(0, result['human_finalized_parents'])
        self.assertEqual(0, result['formal_PASS_components'])
        status = read_json(self.out / 'TASK_STATUS.json')
        self.assertTrue(status['human_review_submission_complete'])
        self.assertFalse(status['human_screening_complete'])
        self.assertIn('首轮人工审核已全部接收', status['required_next'])

    def test_missing_rejection_reason_does_not_erase_submitted_review(self):
        self.session()
        self.text = self.text.replace('| 审核结论 |  |', '| 审核结论 | 待核实 |')
        self.decide(self.uid, '不采纳')
        result = check(self.out, sync=True)
        self.assertTrue(result['human_review_submission_complete'])
        self.assertEqual(50, result['human_reviewed_parents'])
        self.assertEqual(1, result['human_followup_units'])
        self.assertEqual(0, result['formal_EXCLUDED_units'])

    def test_rule_exclusion_not_automatic_human_review(self):
        result = check(self.out, sync=True)
        self.assertEqual(0, result['formal_EXCLUDED_units'])
        self.session()
        reserved = 'rgb:en_fact:0#NO_COMPONENT'
        self.decide(reserved, '不采纳')
        result = check(self.out, sync=True)
        self.assertEqual(1, result['formal_EXCLUDED_units'])

    def test_unknown_exclusion_needs_one_reason(self):
        self.session()
        self.decide(self.uid, '不采纳')
        self.assertEqual(0, check(self.out, sync=True)['formal_EXCLUDED_units'])
        self.decide(self.uid, '不采纳', '原题范围与来源不符')
        self.assertEqual(1, check(self.out, sync=True)['formal_EXCLUDED_units'])

    def test_pending_not_finalized_and_corrections_need_assistant_followup(self):
        self.session()
        self.decide(self.uid, '待核实', '来源暂时无法打开')
        result = check(self.out, sync=True)
        self.assertEqual(1, result['human_received_units'])
        self.assertEqual(0, result['human_finalized_parents'])
        self.decide(self.uid, '可采纳', '请更正年份')
        result = check(self.out, sync=True)
        self.assertIn('人工提出问题或修改，助手尚需核对处理', result['units'][0]['assistant_record_gaps'])

    def test_sync_idempotent_and_new_session_does_not_rebind_old_review(self):
        self.session()
        self.decide(self.uid, '可采纳')
        check(self.out, sync=True)
        before = (self.out / 'REVIEW_LOG.jsonl').read_bytes()
        check(self.out, sync=True)
        self.assertEqual(before, (self.out / 'REVIEW_LOG.jsonl').read_bytes())
        self.text = self.text.replace('| 审核人 | Reviewer A |', '| 审核人 | Reviewer B |')
        self.text = self.text.replace('| 实际审核日期 | 2026-10-03 |', '| 实际审核日期 | 2026-10-04 |')
        next_uid = unit_ids(self.data)[1]
        self.decide(next_uid, '待核实')
        result = check(self.out, sync=True)
        self.assertEqual('Reviewer A', result['units'][0]['reviewer'])
        self.assertEqual('2026-10-03', result['units'][0]['actual_review_date'])
        self.assertEqual('Reviewer B', result['units'][1]['reviewer'])

    def test_material_change_invalidates_old_receipt_without_auto_resigning(self):
        self.session()
        self.decide(self.uid, '可采纳')
        check(self.out, sync=True)
        self.text = self.text.replace('Joaquin Phoenix（92届／2020年最佳男主角）。', '修改后的参考答案。')
        self.save()
        result = check(self.out, sync=True)
        self.assertFalse(result['units'][0]['human_record_received'])
        self.assertEqual(0, result['formal_PASS_components'])

    def test_clearing_decision_revokes_receipt(self):
        self.session()
        self.decide(self.uid, '可采纳')
        check(self.out, sync=True)
        self.decide(self.uid, '')
        self.assertEqual(0, check(self.out, sync=True)['human_received_units'])

    def test_invalid_fields_units_and_date_fail(self):
        bad = self.text.replace('| 审核结论 |  |', '| 有效分钟 |  |', 1)
        with self.assertRaises(ValueError):
            parse_form(bad, unit_ids(self.data))
        bad = self.text.replace(self.uid + ' -->', 'bad-id -->', 1)
        with self.assertRaises(ValueError):
            parse_form(bad, unit_ids(self.data))
        self.session(actual='2026-10-03T12:00:00Z')
        with self.assertRaises(ValueError):
            parse_form(self.text, unit_ids(self.data))

    def test_old_filled_values_retained_and_only_explicit_decision_carried(self):
        old_text = '#### 人工审核：example\n| 字段 | 内容 |\n| --- | --- |\n| 人工决定 | PASS |\n| 补充说明 | 已查阅原始来源 |\n| 独立核验答案 | 保留原值 |\n'
        rows = old_human_rows(old_text)['example']
        self.assertEqual('保留原值', rows['独立核验答案'])
        self.assertEqual(('可采纳', '已查阅原始来源'), legacy_value(rows))
        self.assertEqual('', legacy_value({'人工决定': 'EXCLUDED_PRE_RUN'})[0])

    def test_all_metadata_and_true_evidence_needed_before_formal_pass(self):
        self.session()
        self.decide(self.uid, '可采纳')
        r = self.assistant['units'][0]
        r['truth_record'] = {k: 'test' for k in ('confirmed_wording', 'scope', 'answer_type', 'required_proposition', 'independent_answer', 'aliases_and_precision')}
        r['truth_record']['confirmed_wording'] = r['proposed_component']['proposed_wording']
        r['technical_checks'] = {k: 'VERIFIED' for k in ('atomicity', 'duplicates', 'family', 'exposure', 'answer_free_wording', 'conflicts')}
        r['technical_checks']['stratum'] = 'H'
        r['benchmark_comparison'] = {'independent_truth_first': True, 'result': 'MATCH', 'preserved_raw_reference': 'immutable-source', 'component_mapping': self.uid}
        entry = {k: 'test' for k in ('publisher', 'title', 'url', 'locator', 'evidence_description', 'applicable_scope', 'publication_and_effective_date', 'access_date_and_precision')}
        entry['actual_snapshot_limitation'] = 'Synthetic fixture: unavailable primary copy'
        r['verified_primary_evidence'] = [entry]
        write_json(self.out / 'REVIEW_ASSISTANT_RECORDS.json', self.assistant)
        self.assertEqual(0, check(self.out, sync=True)['formal_PASS_components'])
        proof = self.out / 'synthetic_limitation.txt'
        proof.write_text('Synthetic fixture evidence, never copied to real records', encoding='utf-8')
        entry['limitation_evidence'] = {'path': proof.name, 'sha256': digest(proof.read_bytes())}
        write_json(self.out / 'REVIEW_ASSISTANT_RECORDS.json', self.assistant)
        self.assertEqual(1, check(self.out, sync=True)['formal_PASS_components'])
        proof.write_text('altered', encoding='utf-8')
        self.assertEqual(0, check(self.out, sync=True)['formal_PASS_components'])


if __name__ == '__main__':
    unittest.main()
