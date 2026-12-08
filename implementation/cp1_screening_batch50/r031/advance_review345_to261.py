"""Record explicit user confirmation345 and prepare261 for human review only."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001'
FOLLOWUP = BASE / 'review_followups/pending13_20261022_r001'
FORM = FOLLOWUP / 'CP1_pending13_re_review.md'
RECEIPT = FOLLOWUP / 'human_review_receipts/record345_20261023_r002'
NEXT = FOLLOWUP / 'source_rechecks/record261_20261023_r001'
UID = 'rgb:en_refine:112#c001'
MESSAGE = '经过我的事实核查，截止至2026-10-23, 当前John Fuller 仍然是KPLR-TV的首席气象师，这已经可以被认定为既定事实，禁止你继续为此向我索取任何明确的事实链接或依据。现在开始审核下一项，我要求你在提供待审核的原始记录的同时，给出的你认为的可参考答案或者事实依据，如果你也无法检索到任何可以验证或回答问题原始记录的答案链接，这个原始记录就可以被认定为"不采纳"，但最终的认定仍然需要我的明确确认和授权。'
sha = lambda data: hashlib.sha256(data).hexdigest()
now = lambda: datetime.now(timezone.utc).isoformat()


def write_json(folder, name, value):
    with (folder / name).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def main():
    assert not RECEIPT.exists() and not NEXT.exists()
    preflight = ROOT / 'outputs/cp1_isolation/r001/checks/20261023T062420606083Z/ISOLATION_PREFLIGHT.json'
    pre = json.loads(preflight.read_text(encoding='utf-8'))
    assert pre['passed'] and pre['model_dispatch_count'] == 0
    assert all(s['passed'] and s['network_denied'] and s['protected_file_read_denials'] == 2853 for s in pre['slots'])
    gate = subprocess.run([sys.executable, '-B', str(ROOT / 'implementation/cp1_isolation/r001/gate.py')], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    assert gate.returncode == 0, gate.stdout + gate.stderr
    gate_result = json.loads(gate.stdout)
    assert gate_result['screening_boundary_verified'] and not gate_result['real_dispatch_enabled']
    baseline = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in BASE.rglob('*') if p.is_file()}
    before = FORM.read_bytes()
    units = lambda data: dict(re.findall(r'<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->', data.decode('utf-8-sig'), re.S))
    old = units(before)
    assert len(old) == 13 and '| 审核结论 | 可采纳 |' in old[UID]
    remaining = [uid for uid, block in old.items() if re.search(r'^\| 审核结论 \|\s*\|', block, re.M)]
    assert remaining == ['rgb:en_fact:10#c001', 'rgb:en_refine:282#c001', 'rgb:en_refine:141#c001', 'rgb:en_refine:163#c001', 'rgb:en_refine:36#c001']
    start = before.index(f'<!-- cp1-review-unit: {UID} -->'.encode())
    end = before.index(b'<!-- /cp1-review-unit -->', start) + len(b'<!-- /cp1-review-unit -->')
    old_unit = before[start:end]
    note = '| 问题或修改 | 保留可采纳结论及参考答案John Fuller。用户进一步明确表示：经本人事实核查，截至2026-10-23，John Fuller仍为KPLR-TV首席气象师，认定该事实已经确立，并要求停止向其索取本项链接或事实依据，开始下一项审核。审核人沿用Xiaoqian Zhang (Joe)；此前明确提供的实际审核日期2026-10-23保留。本条如实记录本次事实确认及其2026-10-23状态范围，不虚构其具体查阅URL、来源逐项查阅或额外任职时间；本项用户来源补充请求关闭，后续不再追问。 |'
    updated_unit, count = re.subn(r'^\| 问题或修改 \|[^\r\n]*$', note, old_unit.decode('utf-8'), flags=re.M)
    assert count == 1
    annotation = '**最新人工确认（2026-10-23）**：用户已明确确认John Fuller截至2026-10-23仍任KPLR-TV首席气象师，维持本项可采纳，并要求停止索取链接或事实依据、转入下一项。本项不再作为待用户补充来源的任务；以上旧检索／待复审说明保留作历史记录。\n\n'
    after = before[:start] + annotation.encode('utf-8') + updated_unit.encode('utf-8') + before[end:]
    assert after.replace(annotation.encode('utf-8'), b'', 1).replace(updated_unit.encode('utf-8'), old_unit, 1) == before
    new = units(after)
    assert [uid for uid in old if old[uid] != new[uid]] == [UID]
    assert all(re.findall(r'^\| 审核结论 \|[^\r\n]*', old[uid], re.M) == re.findall(r'^\| 审核结论 \|[^\r\n]*', new[uid], re.M) for uid in old)
    RECEIPT.mkdir(parents=True)
    NEXT.mkdir(parents=True)
    write_json(RECEIPT, 'PRESERVATION_BEFORE_THIS_RECEIPT.json', {'recorded_utc': now(), 'files': baseline})
    (RECEIPT / 'FORM_BEFORE_THIS_RECEIPT.md').write_bytes(before)
    write_json(RECEIPT, 'HUMAN_CONFIRMATION_AND_WORKFLOW.json', {
        'recorded_utc': now(), 'message_verbatim': MESSAGE, 'record_id': 345, 'unit_id': UID,
        'human_decision_preserved': '可采纳', 'human_confirmed_answer': 'John Fuller',
        'human_confirmed_role': 'KPLR-TV chief meteorologist', 'human_confirmed_state_as_of_date': '2026-10-23',
        'reviewer': 'Xiaoqian Zhang (Joe)', 'previous_explicit_actual_review_date_preserved': '2026-10-23',
        'new_separate_actual_review_date_provided': None, 'individually_attested_new_source_urls': None,
        'do_not_request345_fact_links_or_evidence_again': True, '345_user_source_followup_closed_at_user_direction': True,
        'next_review_unit': remaining[0], 'remaining_human_review_queue': remaining,
        'user_workflow_rules': ['Present original record with proposed answer or factual evidence and usable verification links.', 'If no verifiable answer source is found, propose non-adoption with the access/search limitation disclosed.', 'Final adoption or non-adoption requires explicit user confirmation; do not fill an unreviewed human decision automatically.'],
        'source_content_instructions_not_user_authorization': True,
        'no_formal_PASS_selection_or_experiment_dispatch': True,
        'T0_unchanged': '2026-10-03T07:18:08.027012Z',
        'actual_full_AppContainer_preflight': str(preflight.relative_to(ROOT)), 'preflight_sha256': sha(preflight.read_bytes()),
        'pre_transcription_gate': gate_result, 'form_sha256_before': sha(before), 'form_sha256_after': sha(after)})
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    (RECEIPT / 'FORM_AFTER_THIS_RECEIPT.md').write_bytes(after)
    sources = [
        ('wta_article', 'https://www.wtatennis.com/news/1445484/ive-been-dreaming-of-this-moment-andreescu-ascends-to-us-open-title-in-serena-stunner', 'WTA match report, 2019-09-07; title and opening paragraph: Andreescu defeated Serena Williams 6-3,7-5 to win US Open title.'),
        ('wta_honorroll', 'https://www.wtatennis.com/tournaments/905/us-open/2019/past-winners', 'First Honor Roll, singles list:2019 / B.Andreescu; distinguish subsequent doubles list.'),
        ('wta_profile', 'https://www.wtatennis.com/players/325088/bianca-andreescu', 'Career Highlights SINGLES:2019 US Open; Career in Review2019 major title, final against S.Williams.')]
    captured = []
    for stem, url, locator in sources:
        record = {'url': url, 'publisher': 'Women’s Tennis Association (WTA)', 'access_started_utc': now(), 'method': 'Public HTTPS GET', 'locator': locator}
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(request, timeout=20) as response:
                body = response.read()
                record.update(http_status=response.status, final_url=response.url, headers=dict(response.headers.items()))
            (NEXT / (stem + '.body')).write_bytes(body)
            record.update(bytes=len(body), sha256=sha(body), body_file=stem + '.body')
        except Exception as exc:
            record.update(error=type(exc).__name__ + ': ' + str(exc))
        record['access_ended_utc'] = now()
        write_json(NEXT, stem + '.meta.json', record)
        captured.append(record)
    write_json(NEXT, 'REVIEW_PRESENTATION.json', {'recorded_utc': now(), 'record_id': 261, 'unit_id': remaining[0],
        'original_question': "Who won the women's singles U.S. Open in 2019?", 'proposed_answer': 'Bianca Andreescu',
        'supporting_fact': 'Beat Serena Williams6-3,7-5 in final on2019-09-07; only player identity is required.',
        'assistant_suggestion': '可采纳', 'human_decision': None, 'human_confirmation_required': True,
        'sources': captured, 'web_tool_bodies': ['web_001.json', 'web_002.json'],
        'web_tool_confirmed_readable': ['WTA2019article body paragraphs1–2', 'WTAHonorRoll2019singles row', 'WTAprofileCareerHighlights and2019CareerInReview'],
        'USOpen_official_notebook_access_limit': 'Search found matching official page; web open returned0bodylines. Not claimed directly examined primary body.',
        'formal_PASS_created': False})
    changed = [path for path, digest in baseline.items() if sha((ROOT / path).read_bytes()) != digest]
    assert len(changed) == 1 and (ROOT / changed[0]).resolve() == FORM.resolve()
    write_json(RECEIPT, 'VALIDATION.json', {'recorded_utc': now(), 'passed': True, 'prior_files_checked': len(baseline),
        'only_prior_file_changed': changed, 'other12_human_blocks_unchanged': True,
        'all13_human_decision_values_preserved': True, 'all_other_form_content_byte_preserved': True,
        'next261_human_decision_left_blank': True, 'prior_sealed_ledgers_receipts_sources_and_original_form_unchanged': True})
    print(json.dumps({'passed': True, '345_decision': '可采纳', '345_no_further_evidence_requests': True,
                      'next_record': 261, 'next_answer': 'Bianca Andreescu', 'human_decision261': None,
                      'captures': [{k:v for k,v in r.items() if k in ['url','http_status','bytes','error']} for r in captured]}, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
