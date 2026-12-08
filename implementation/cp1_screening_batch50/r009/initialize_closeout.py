"""Start the authorized, versioned next-150 closeout; preserve prior artifacts."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
BATCH = BASE / 'next150_20261008_r001'
OUT = BATCH / 'closeout_20261014_r001'
PREFLIGHT = ROOT / 'outputs/cp1_isolation/r001/checks/20261014T044525235177Z/ISOLATION_PREFLIGHT.json'

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def save(name, obj):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2); stream.write('\n')

def main():
    if OUT.exists(): raise RuntimeError('Closeout revision exists; never overwrite a received review or previous revision.')
    boundary = read(ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json')
    preflight = read(PREFLIGHT)
    assert preflight['passed'] and not boundary['real_dispatch_enabled']
    assert sha(ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md') == boundary['protocol_sha256']
    files = [p for p in BASE.rglob('*') if p.is_file()]
    files += [ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md',
              ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json',
              ROOT / 'outputs/cp1_isolation/r001/FROZEN_BASELINE_v2.json']
    baseline = [{'path': p.relative_to(ROOT).as_posix(), 'sha256': sha(p), 'bytes': p.stat().st_size} for p in sorted(files)]
    OUT.mkdir()
    (OUT / 'web_evidence').mkdir()
    save('PRESERVATION_BASELINE.json', baseline)
    save('AUTHORIZATION.json', {'version': 'cp1-next150-closeout-authorization-r009',
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'user_message': '我确认了你描述的收尾工作计划，并正式授权你开始执行下一步的收尾工作',
        'prior_task_acceptance': '我现在已经确认接受前两个任务的完成进度；但在我正式授权你开始执行收尾工作之前，先向我说明接下来的收尾工作你将具体完成什么内容、如何完成。',
        'scope': 'Close out only ranks 51-200, 150 parents and 180 registered components; reconcile received human decisions, followup evidence, protocol eligibility, duplicate/family/exposure checks and validation.',
        'original_human_form_preserved': True, 'no_new_human_source_examination_claimed_by_progress_acceptance': True,
        'original_received_counts': {'可采纳': 93, '不采纳': 74, '待核实': 13},
        'followup_assistant_counts': {'可采纳': 4, '不采纳': 9},
        'additional_owner_source_lookup_tasks': 0,
        'T0_utc': boundary['T0_utc'], 'protocol_sha256': boundary['protocol_sha256'],
        'actual_preflight': PREFLIGHT.relative_to(ROOT).as_posix(), 'actual_preflight_sha256': sha(PREFLIGHT),
        'gate_passed_after_actual_preflight': True,
        'other_300_processing_authorized': False, 'full_frame_freeze_authorized': False,
        'selection_authorized': False, 'real_dispatch_enabled': False})
    print(json.dumps({'revision': str(OUT), 'preserved_input_files': len(baseline)}, ensure_ascii=False))

if __name__ == '__main__': main()
