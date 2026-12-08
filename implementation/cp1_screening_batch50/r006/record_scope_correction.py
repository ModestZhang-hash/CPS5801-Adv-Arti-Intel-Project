"""Correct the controller's unauthorized next-batch claim without changing reviews."""
import datetime as dt
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
PREVIOUS = BASE / 'human_acceptance_20261008_r002'
OUT = BASE / 'scope_correction_20261008_r003'

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def main():
    OUT.mkdir(exist_ok=False)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    inputs = [BASE / 'CP1_batch50_screening.md', BASE / 'closeout_20261008_r001/CLOSEOUT_RESULT.md']
    before = {p.relative_to(ROOT).as_posix(): sha(p) for p in inputs}
    state = load(PREVIOUS / 'RECONCILED_STATE.json')
    for key in ('next150_authorization', 'next_processing_ranks'):
        state.pop(key, None)
    state.update({
        'version': 'cp1-first50-scope-corrected-r007',
        'created_utc': now,
        'supersedes': (PREVIOUS / 'RECONCILED_STATE.json').relative_to(ROOT).as_posix(),
        'superseded_state_sha256': sha(PREVIOUS / 'RECONCILED_STATE.json'),
        'next150_authorized': False,
        'next150_source_or_component_processing_started': False,
        'scope_correction': 'The controller misread a conditional suggestion as authorization. User explicitly states next150 was not authorized and forbids it until first50 completion is confirmed.',
        'next150_preparatory_activity_disclosure': 'Only the existing order and question projection were read; no next150 component registry, review files, primary-source lookup, truth screening or benchmark comparison was created.',
        'current_first50_human_review_complete': True,
        'additional_human_review_units': [],
        'batch_disposition_documentation_complete': True,
        'formal_eligibility_complete': False,
        'first50_formal_eligibility_frozen': False,
        'full_frame_frozen': False,
        'first50_processing_checkpoint': 'HUMAN_REVIEW_COMPLETE_DISPOSITIONS_DOCUMENTED_ONE_NONADMITTED_PENDING_UNIT_NO_FINAL_FRAME_FREEZE',
        'note': 'Current first50 review and disposition evidence can be archived as a version. This is not final eligibility/frame freeze. Record25 remains pending and noneligible under protocol section5; unresolved cases are excluded at complete-frame freeze. No additional human review is currently requested.',
        'protocol_freeze_requirement': 'Section5: Incomplete screening stays PENDING_SCREEN while the frame is being assessed. At frame freeze, every component has PASS or EXCLUDED_PRE_RUN. Section6.1 freezes the full component/grouping/exposure/truth frame after screening.',
    })
    save('CURRENT_STATE.json', state)
    status = load(BASE / 'TASK_STATUS.json')
    save('TASK_STATUS_BEFORE_CORRECTION.json', status)
    status.update({
        'current_status': 'FIRST50_HUMAN_REVIEW_COMPLETE_FINAL_ELIGIBILITY_NOT_FROZEN_NEXT150_NOT_AUTHORIZED',
        'required_next': '仅处理首批50条的状态收口；下一批150条未授权，不开展其来源核查或组件处理。',
        'next150_processing_authorized': False,
        'human_current_batch_review_complete': True,
        'latest_closeout_state': 'scope_correction_20261008_r003/CURRENT_STATE.json',
        'latest_closeout_report': 'scope_correction_20261008_r003/CLOSEOUT_STATUS.md',
        'current_pending_noneligible_units': 1,
        'first50_formal_eligibility_frozen': False,
        'updated_utc': now,
    })
    (BASE / 'TASK_STATUS.json').write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report = '''# 首批50条：完成范围与冻结状态

第6、35条新增人工确认已接收；其余已采纳项复用原有合格人工审核声明。当前没有其他需要人工补充确认的单元。助手误将“建议推进”登记为下一批授权，此错误已经更正；下一批150条未授权，未开展其组件登记、来源查证、真值核验或benchmark比较，仅曾读取既有顺序及问题投影。

| 核对事项 | 当前结论 |
| --- | --- |
| 人工审核及必要补充确认 | 已完成；当前新增人工任务为0 |
| 原始记录／组件／零组件记录 | 50／58／1 |
| 审核单元 | 59 |
| 组件PASS | 22（U=1，H=21）；不代表最终抽样代表或全框架已冻结 |
| 正式排除单元 | 36 |
| 未解决、不入池单元 | 1：第25条，`rgb:en_refine:244#c001`，`PENDING_SCREEN` |
| 第25条处置 | 未取得适用的权威真值；核查失败证据及不采纳理由已保留，不将不确定事实强行记为PASS，不转交人工继续查证 |
| 当前人工审核与收尾版本 | 可以封存为可追溯快照；原人工文件保持可编辑 |
| 首批正式资格是否彻底冻结 | 否：仍有上述待核实单元，且完整框架与最终family分组尚未冻结 |
| 下一批150条 | 未授权；不开展处理 |
| 最终选题／实验运行 | 未授权、未启动 |

协议第5节要求：“Incomplete screening stays `PENDING_SCREEN` while the frame is being assessed. At frame freeze, every component has `PASS` or `EXCLUDED_PRE_RUN`”。未解决项须在完整框架冻结时登记带理由的排除；第6.1节要求冻结完整组件、分组／暴露和真值台账。因此“无需额外人工审核”不能直接等同于“正式资格彻底冻结”。不能为了报告完成而提前把完整框架标为已冻结。

当前可确认的是：首批人工工作已完成，助手对首批各单元的处理理由已记录，当前版本可封存；不能无保留地宣布首批正式资格已彻底冻结。后续若继续完整框架工作，最终family复核及冻结属于助手的后续登记工作，不要求重复审核已确认且题意／范围／真值未变的记录。

本次仅更正范围和完成口径。原审核表、第6和35条手填确认、来源快照、真值、benchmark、协议及T0均未修改。此前r002的“下一批已经授权”声明被本修订明确取代；此前文件保留作为历史记录，不作为当前授权依据。
'''
    (OUT / 'CLOSEOUT_STATUS.md').write_text(report, encoding='utf-8')
    prior_units = load(PREVIOUS / 'UNIT_LEDGER.json')
    pending = [u['unit_id'] for u in prior_units if u['formal_status'] == 'PENDING_SCREEN']
    checks = {
        'human_files_unchanged': all(sha(ROOT / p) == h for p, h in before.items()),
        'one_noneligible_pending_record_disclosed': pending == ['rgb:en_refine:244#c001'],
        'no_next150_output_directory': not any(p.is_dir() and 'batch150' in p.name for p in BASE.parent.iterdir()),
        'next150_not_authorized': not state['next150_authorized'] and not status['next150_processing_authorized'],
        'formal_freeze_not_claimed': not state['first50_formal_eligibility_frozen'] and not state['full_frame_frozen'],
        'no_added_human_tasks': state['additional_human_review_units'] == [],
    }
    assert all(checks.values()), checks
    save('VERIFICATION.json', {'created_utc': now, 'passed': True, 'checks': checks, 'preserved_human_input_sha256': before})
    files = [PREVIOUS / n for n in ('UNIT_LEDGER.json', 'TRUTH_RECORDS.json', 'HUMAN_APPROVAL_RECEIPTS.json', 'MATERIAL_CHANGE_AUDIT.json')]
    files += [OUT / n for n in ('CURRENT_STATE.json', 'CLOSEOUT_STATUS.md', 'VERIFICATION.json')]
    save('CURRENT_VERSION_MANIFEST.json', {
        'created_utc': now, 'purpose': 'Archiveable version snapshot, not formal full-frame eligibility freeze',
        'human_owned_files_remain_editable': True,
        'files': {p.relative_to(ROOT).as_posix(): sha(p) for p in files},
        'human_inputs_at_receipt': before,
    })
    print(json.dumps({'checks_passed': True, 'PASS': 22, 'EXCLUDED_PRE_RUN': 36, 'PENDING_SCREEN': 1, 'extra_human_tasks': 0, 'next150_authorized': False}))

if __name__ == '__main__':
    main()
