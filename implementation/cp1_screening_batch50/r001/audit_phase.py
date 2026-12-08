from pathlib import Path
import json
from collections import Counter
from datetime import datetime, timezone

# Current Markdown workflow supersedes this historical writer.
if (Path(__file__).resolve().parents[3] / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/REVIEW_WORKFLOW.json').exists():
    import runpy
    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'r003/review_workflow.py'), run_name='__main__')
    raise SystemExit(0)

ROOT = Path.cwd()
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
def read(name):
    return json.loads((OUT / name).read_text(encoding='utf-8'))
def save(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
stats = read('resource_checkpoint.json')
batch = [json.loads(line) for line in (OUT / 'batch50_parent_review.jsonl').read_text(encoding='utf-8').splitlines()]
assert len(batch) == 50 and stats['human_review_completed_parents'] == 0
requirements = [
 {'requirement': 'Link approval, second annotator and owner activation', 'status': 'ASSISTANT_COMPLETE_ATTACHMENT_BYTE_LIMIT_DISCLOSED', 'evidence': ['activation.json', 'protocol_version_reconciliation.json', 'protocol_history_evidence.json']},
 {'requirement': 'Verify three frozen sources and register all 500 source rows', 'status': 'COMPLETE', 'evidence': ['source_verification.json', 'parent_frame_500.jsonl']},
 {'requirement': 'Provide parent/component ledgers and a complete truth-review template', 'status': 'COMPLETE_WITH_HUMAN_FIELDS_BLANK', 'evidence': ['CP1_batch50_screening.xlsx', 'human_truth_record_template.json']},
 {'requirement': 'Fix the first 50-row processing order across three source files without outcome-driven choice', 'status': 'COMPLETE', 'evidence': ['processing_order.json', 'batch50_parent_review.jsonl']},
 {'requirement': 'Check known reserved and prior IDs before substantive truth assistance', 'status': 'DIRECT_ID_CHECK_COMPLETE_SEMANTIC_FAMILY_CHECK_PENDING', 'evidence': ['exclusion_register.json', 'family_edges_provisional.json', 'development_exposure_register.json']},
 {'requirement': 'Preserve all express components before truth lookup and review atomicity, duplicates, family and time scope', 'status': 'INCOMPLETE_HUMAN_REVIEW_REQUIRED_TIMING_DEVIATION_DISCLOSED', 'evidence': ['component_ledger_batch50.jsonl', 'exact_query_duplicate_groups.json', 'deviations.json']},
 {'requirement': 'Freeze T0 at the start of substantive batch screening', 'status': 'ASSISTANT_TIMESTAMP_COMPLETE', 'evidence': ['activation.json']},
 {'requirement': 'Human directly examines authoritative primary sources and confirms screening decisions', 'status': 'INCOMPLETE_NO_HUMAN_RECORDS', 'evidence': ['CP1_batch50_screening.xlsx', 'resource_checkpoint.json']},
 {'requirement': 'Record actual human time and distinguish registered, reviewed, completed and pending units', 'status': 'COUNTS_COMPLETE_ACTUAL_HUMAN_TIME_MISSING', 'evidence': ['resource_checkpoint.json', 'CP1_batch50_screening.xlsx']},
 {'requirement': 'Assess sustainable remaining workload from measured first-batch human effort', 'status': 'INCOMPLETE_DEPENDS_ON_ACTUAL_HUMAN_TIME', 'evidence': ['resource_checkpoint.json']},
 {'requirement': 'Preserve 500-row scope and historical artifacts; defer final selection and model experiments', 'status': 'COMPLETE_FOR_THIS_PHASE', 'evidence': ['delivery_verification.json', 'TASK_STATUS.json']},
]
save('completion_audit.json', {'audit_utc': datetime.now(timezone.utc).isoformat(), 'scope': 'Original authorized 50-source-row phase; not the later full-500 selection/experiment stage.', 'plan_source': {'thread_id': '01a0f25b-ce92-7bd1-9c2e-7623394842ef', 'title': '分析 instructor 回复', 'turn_id': '01a10097-e039-7071-9c3e-c47567ca7165'}, 'previous_goal_turn_classification': 'PROGRESS: created and verified first-batch assistance and workbook.', 'this_goal_turn_progress': ['Reconstructed exact historical protocol bytes; proved all hash drift is four paragraph line breaks.', 'Preserved first delivery and completed nine omitted human-review fields with verified workflow guards.'], 'requirements': requirements, 'goal_complete': False, 'genuine_remaining_blocker': 'Only the actual human screener can examine primary records, confirm decisions and supply actual human review time. Assistant discovery and elapsed runtime cannot substitute for those records.', 'consecutive_goal_turns_with_this_blocker': 2, 'blocked_threshold_met': False})
save('batch_difficulty_profile.json', {'unit': 'raw parent', 'assistant_proposed_primary_reason_counts': dict(Counter(p['proposed_reason'] or 'NO_PRIMARY_REASON_PROPOSED' for p in batch)), 'split_parents': [p['source_id'] for p in batch if p['component_count'] > 1], 'zero_component_parents': [p['source_id'] for p in batch if p['component_count'] == 0], 'interpretation': 'Review-planning flags only. No measured time by difficulty and no final eligibility/capacity inference.'})
t = read('human_truth_record_template.json')
t.update({'record_version': None, 'record_sha256': None, 'question_wording_sha256': None, 'benchmark_comparison_rationale': None, 'primary_source_directly_examined_by_human': None, 'answer_free_execution_wording_check': None, 'time_accounting_rule': 'Record actual active minutes once; shared parent/source-review time must be allocated without double counting.', 'primary_source_entry_schema': {'publisher': None, 'title': None, 'url_or_stable_identifier': None, 'publication_date': None, 'effective_event_date': None, 'access_timestamp_utc': None, 'page_section_table_locator': None, 'evidence_description': None, 'snapshot_permission': None, 'snapshot_path': None, 'snapshot_sha256': None, 'snapshot_limitation': None}})
save('human_truth_record_template.json', t)
print(json.dumps({'goal_complete': False, 'requirement_count': len(requirements), 'remaining': 'Human primary-source review and actual human time.', 'protocol_content_equivalence_verified': True}, ensure_ascii=True))
