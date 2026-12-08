"""Record the owner's 2026-10-15 instructions; never close or rebuild the batch."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next50_20261014_r001'
OUT = BASE / 'review_followups/receipt_20261015_r001'
FORM = BASE / 'CP1_batch50_screening.md'
PREFLIGHT = ROOT / 'outputs/cp1_isolation/r001/checks/20261015T090103281154Z/ISOLATION_PREFLIGHT.json'
FAILED_PREFLIGHT = ROOT / 'outputs/cp1_isolation/r001/checks/20261015T090041100277Z'
REVIEWER = 'Xiaoqian Zhang (Joe)'
REVIEW_DATE = '2026-10-15'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def relative(path):
    return path.relative_to(ROOT).as_posix()


def save(name, value):
    path = OUT / name
    if path.exists():
        assert json.loads(path.read_text(encoding='utf-8')) == value, 'Preserve earlier evidence: ' + name
        return
    with path.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def units(text):
    result = []
    for uid, fields in re.findall(r'<!-- cp1-review-unit: (.*?) -->(.*?)<!-- /cp1-review-unit -->', text, re.S):
        decision = re.search(r'^\| 审核结论 \| (.*?) \|', fields, re.M).group(1)
        note = re.search(r'^\| 问题或修改 \| (.*?) \|', fields, re.M).group(1)
        result.append({'unit_id': uid, 'human_decision': decision, 'note': note})
    return result


def replace_once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new, 1)


def set_note(text, uid, note):
    pattern = re.compile(r'(<!-- cp1-review-unit: ' + re.escape(uid) + r' -->)(.*?)(<!-- /cp1-review-unit -->)', re.S)
    matches = list(pattern.finditer(text))
    assert len(matches) == 1
    m = matches[0]
    fields = replace_once(m.group(2), '| 问题或修改 |  |', '| 问题或修改 | ' + note + ' |')
    return text[:m.start()] + m.group(1) + fields + m.group(3) + text[m.end():]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    assert not (OUT / 'HUMAN_REVIEW_RECEIPT.json').exists(), 'Completed receipt is immutable.'
    if (OUT / 'HUMAN_FORM_BEFORE.md').exists():
        assert FORM.read_bytes() == (OUT / 'HUMAN_FORM_BEFORE.md').read_bytes(), 'Resume only before any form mutation.'
    boundary = json.loads((ROOT / 'outputs/cp1_isolation/r001/ACTIVE_BOUNDARY.json').read_text())
    assert boundary['real_dispatch_enabled'] is False
    preflight = json.loads(PREFLIGHT.read_text())
    assert preflight['passed'] is True
    assert preflight['model_dispatch_count'] == 0
    gate = subprocess.run([sys.executable, '-B', str(ROOT / 'implementation/cp1_isolation/r001/gate.py')], capture_output=True)
    (OUT / 'gate_before.stdout.txt').write_bytes(gate.stdout)
    (OUT / 'gate_before.stderr.txt').write_bytes(gate.stderr)
    assert gate.returncode == 0, 'No new lookup after a failing gate.'
    gate_value = json.loads(gate.stdout.decode('utf-8'))
    assert gate_value['screening_boundary_verified'] is True
    save('PREFLIGHT_ATTEMPTS.json', {
        'initial_attempt': {'command': 'python -B implementation/cp1_isolation/r001/run_preflight.py',
                            'sandbox': 'default', 'exit_code': 1, 'passed': False,
                            'error': 'OSError', 'winerror': 87,
                            'reported_reason': 'The parameter is incorrect.',
                            'retained_evidence_directory': relative(FAILED_PREFLIGHT),
                            'retained_files': [p.name for p in FAILED_PREFLIGHT.iterdir()]},
        'retry': {'command': 'python -B implementation/cp1_isolation/r001/run_preflight.py',
                  'sandbox': 'require_escalated', 'exit_code': 0, 'passed': True,
                  'report': relative(PREFLIGHT), 'report_sha256': sha(PREFLIGHT.read_bytes())},
        'repair': 'Run the unchanged dedicated preflight with the configured Windows user outside the restricted command sandbox; no ACL or sealed baseline changes.',
        'new_source_lookup_between_failure_and_successful_preflight_and_gate': False,
        'scope': 'Step 1 screening boundary only; real dispatch remains locked.'})

    before = FORM.read_bytes()
    text = before.decode('utf-8-sig')
    original_units = units(text)
    assert len(original_units) == 60
    assert Counter(u['human_decision'] for u in original_units) == {'可采纳': 25, '不采纳': 33, '待核实': 2}
    if not (OUT / 'HUMAN_FORM_BEFORE.md').exists():
        (OUT / 'HUMAN_FORM_BEFORE.md').write_bytes(before)
    delivered_files = ['DELIVERED_COMPONENT_LEDGER.json', 'DELIVERED_PARENT_SCREENING_LEDGER.json',
                       'DELIVERY_HASH_MANIFEST.json', 'INDEPENDENT_DECISION_SEAL.json',
                       'SOURCE_CATALOG.json', 'BENCHMARK_COMPARISON.json']
    original_hashes = {name: sha((BASE / name).read_bytes()) for name in delivered_files}

    # Existing helper only acquires sources into this new private version directory.
    # No historical builder or previously filled review is executed.
    sys.path.insert(0, str(ROOT / 'implementation/cp1_screening_batch50/r012'))
    from source_support import fetch
    sources = []
    source_specs = [
        ('OW2_ACTUAL_LAUNCH', 'https://investor.activision.com/news-releases/news-release-details/its-go-time-overwatchr-2-live-now-and-free-play-console-and-pc',
         'Activision Blizzard', 'October 4, 2022 dated issuer release; opening paragraph confirms actual worldwide launch on Battle.net and named consoles.'),
        ('OW2_READY_CHECK', 'https://news.blizzard.com/en-us/article/23852690/overwatch-2-ready-check-prepare-for-launch',
         'Blizzard Entertainment', 'Opening official launch description and anticipated global October 4 PDT release; an advance plan, corroborative only.'),
        ('OW2_STEAM', 'https://overwatch.blizzard.com/en-us/news/23982127/overwatch-2-coming-to-steam-on-august-10/',
         'Blizzard Entertainment', 'Steam is an additional platform for an existing Battle.net community; later platform launch distinguished from original game launch.')]
    for key, url, publisher, locator in source_specs:
        source = fetch(key, url, publisher, locator, directory='review_followups/receipt_20261015_r001/sources')
        sources.append(source)
        print(json.dumps({'source': key, 'http_status': source.get('http_status'),
                          'text_retained': bool(source.get('extracted_text_path'))}), flush=True)
    launch = sources[0]
    if not launch.get('extracted_text_path'):
        # The same primary page was successfully opened with the web tool after
        # direct HTTP returned403. Preserve the failed HTTP record as-is.
        web_excerpt = OUT / 'sources/OW2_ACTUAL_LAUNCH.web_excerpt.txt'
        web_trace = OUT / 'sources/OW2_ACTUAL_LAUNCH.web_tool_read.json'
        assert web_excerpt.exists() and web_trace.exists()
        launch = {'key': 'OW2_ACTUAL_LAUNCH_WEB', 'url': source_specs[0][1],
                  'publisher': 'Activision Blizzard', 'acquisition': 'web__run open, full primary-page body examined',
                  'tool_trace': 'turn2view0 lines40-59; especially publication line42 and actual-availability lines50-51',
                  'assistant_recorded_utc': datetime.now(timezone.utc).isoformat(),
                  'successful_body_read': True, 'human_examination': False,
                  'examined_locator': source_specs[0][3],
                  'extracted_text_path': relative(web_excerpt), 'extracted_text_sha256': sha(web_excerpt.read_bytes()),
                  'tool_read_path': relative(web_trace), 'tool_read_sha256': sha(web_trace.read_bytes()),
                  'direct_http_attempt': launch,
                  'snapshot_limitation': 'Retained web-tool read plus limited excerpt/paraphrase; not original HTML or proof of human reading. HTTP403 attempt retained.'}
        sources[0] = launch
    assert launch.get('extracted_text_path'), 'Need the actual issuer launch body, not just a search snippet.'
    launch_text = (ROOT / launch['extracted_text_path']).read_text(encoding='utf-8')
    assert 'October 4, 2022' in launch_text or 'Oct. 4, 2022' in launch_text
    assert 'is live now and free to play worldwide' in launch_text
    early_path = BASE / 'sources/B_234_early.txt'
    assert 'it will begin with early access' in early_path.read_text(encoding='utf-8')

    trace = json.loads((OUT / 'PRIOR_ADVICE_TRACE.json').read_text(encoding='utf-8'))
    assert len(trace['turns']) == 3
    prior235 = next(t for t in trace['turns'] if t['turn_id'] == '01a13ea2-defc-7ac3-b54c-7c11d17fda08')
    prior247 = next(t for t in trace['turns'] if t['turn_id'] == '01a13eb9-aff8-71e0-8914-471cc6db7a0e')
    assert 'Kaulig' in prior235['assistant_finals'][0]['text']
    assert 'Austin City Limits' in prior247['assistant_finals'][0]['text']

    note234 = ('按首次面向公众的免费运营上线口径采纳，发布形态为early access；发行商当日公告确认已实际上线，参考答案为2022-10-04，精度为官方发布日。'
               '保留early access限定，不将其称为结束抢先体验后的正式发行日，也不替换为后续Steam上线日期。此说明由助手按本次授权补写。')
    note235 = ('原题未限定赛事系列及加盟关系，无法唯一确定所问车队：RCR只在NASCAR Cup Series加盟口径下成立；'
               '2023年另有Kaulig Racing的Xfinity Series部分赛事参赛公告。依据此前复核意见不采纳；该公告只证明参赛安排，不推定所公告赛事全部实际完成。')
    note247 = ('ACL缩写未消歧，原题缺少足以区分计算语言学协会年会与Austin City Limits音乐节的活动语境，无法确定活动实体；'
               '不依据所选来源或benchmark补定题意，两个组件均不采纳。')
    for uid, note in [('rgb:en_refine:82#c001', note234), ('rgb:en_refine:142#c001', note235),
                      ('rgb:en_int:39#c001', note247), ('rgb:en_int:39#c002', note247)]:
        text = set_note(text, uid, note)
    text = replace_once(text, '| 审核人 |  |', '| 审核人 | ' + REVIEWER + ' |')
    text = replace_once(text, '| 实际审核日期 |  |', '| 实际审核日期 | ' + REVIEW_DATE + ' |')
    text = replace_once(text,
        '助手已为30个组件建立独立来源答案；27个组件有已列明的不采纳建议（10个既往实验family重叠、2个等价别名、15个题意范围不明确）；3个组件来源证据尚未闭合。全部60个组件已有具体处理说明，人工结论尚未填写。',
        '初始交付时，助手为30个组件建立独立来源答案；27个组件有不采纳建议，3个组件来源证据尚未闭合。该交付版本及封存台账保留为历史记录。\n\n'
        '2026-10-15人工审核已填写：可采纳25个、不采纳33个、待核实2个，共60个组件。审核人及实际日期由本人提供；总序234的口径和参考答案由助手按授权补充，总序235及247的原因依据原聊天意见补写。'
        '补充来源不冒记为人工已阅读，也不自动形成正式PASS。补写追溯见[本次接收记录](review_followups/receipt_20261015_r001/HUMAN_REVIEW_RECEIPT.json)。')

    # Revise only unit 234's assistant material; other old assistant tables remain
    # historical, with the requested human-note fields recording the later advice.
    start = text.index('<!-- cp1-parent: rgb:en_refine:82 -->')
    end = text.index('<a id="record-035"></a>', start)
    block = text[start:end]
    wording = 'On what date was Overwatch 2 first released to the public as a free-to-play live game?'
    block = replace_once(block, '拟定审核题目：When was Overwatch 2 released?', '拟定审核题目：' + wording)
    source_anchor = '- [Blizzard Entertainment：Overwatch 2 Launches October 4 as a Free-to-Play Live Experience - News - Overwatch](https://overwatch.blizzard.com/en-us/news/23814216/) — Openinglaunchparagraph and followingearlyaccessparagraph'
    block = replace_once(block, source_anchor, source_anchor + '\n'
        '- [Activision Blizzard：It’s Go Time! Overwatch 2 is Live Now](https://investor.activision.com/news-releases/news-release-details/its-go-time-overwatchr-2-live-now-and-free-play-console-and-pc) — 2022-10-04发行商当日公告及首段，确认实际全球上线。\n'
        '- [Blizzard Entertainment：Overwatch 2 coming to Steam on August 10!](https://overwatch.blizzard.com/en-us/news/23982127/overwatch-2-coming-to-steam-on-august-10/) — 后续新增平台说明，用于区分Steam上线与首次游戏上线。')
    block = replace_once(block, '| 助手处理建议 | 建议不采纳：题意范围不明确 |',
        '| 助手处理建议 | 2026-10-15补充复核：按首次公开免费运营上线口径建立参考答案，保留人工可采纳；尚未形成正式PASS |')
    block = replace_once(block,
        '| 核验说明／不采纳依据 | 发行方正文明确2022年10月4日上线属于earlyaccess。原题未限定抢先体验、正式结束抢先体验或发行平台，不能把抢先体验日期直接认定成唯一未限定发行答案。 |',
        '| 核验说明／不采纳依据 | 初始建议因阶段歧义而不采纳；本次按用户明确授权补充首次公开上线口径。发行商当日公告证明2022-10-04已实际全球上线，原公告同时称release并说明以early access开始；据此把early access作为首次上线的发布形态保留。该解释澄清同一产品的原始发布关系，不宣称原题明确写了first，也不把单独的阶段结束或新增平台日期作为本题答案。 |')
    block = replace_once(block, '| 独立参考答案 | 未建立可冻结的唯一完整答案。 |',
        '| 独立参考答案 | 2022-10-04（首次公开免费运营上线；early access形态） |\n'
        '| 事实范围及精度 | Overwatch 2首次面向公众开放的免费运营版本上线，覆盖官方当时列明的Battle.net与主机平台；按发行商当日公告的日期精度，不换算为其他地区本地日历日。 |')
    block = replace_once(block,
        '| 已取得的条件性资料 | {"announced_first_early_access_launch": "2022-10-04"}；该项不是已冻结的参考答案。 |',
        '| 版本及审核边界 | 新参考记录见[补充来源及口径](review_followups/receipt_20261015_r001/234_REFERENCE_SUPPLEMENT.json)。原始不采纳建议、旧条件性资料和benchmark比较版本均保留；本次不重建封存台账、不执行最终选题。 |')
    text = text[:start] + block + text[end:]
    updated_units = units(text)
    assert [u['unit_id'] for u in original_units] == [u['unit_id'] for u in updated_units]
    assert [u['human_decision'] for u in original_units] == [u['human_decision'] for u in updated_units]
    targeted = {'rgb:en_refine:82#c001', 'rgb:en_refine:142#c001', 'rgb:en_int:39#c001', 'rgb:en_int:39#c002'}
    assert all(a == b for a, b in zip(original_units, updated_units) if a['unit_id'] not in targeted)

    now = datetime.now(timezone.utc).isoformat()
    supplement = {
        'version': 'cp1-234-reference-supplement-r013', 'created_utc': now,
        'unit_id': 'rgb:en_refine:82#c001', 'global_rank': 234,
        'original_query': 'When was Overwatch 2 released?', 'proposed_wording': wording,
        'wording_sha256': sha(wording.encode('utf-8')), 'stratum': 'H',
        'required_proposition': 'Date of the first public free-to-play live-game launch of Overwatch 2, initially in early access, on the issuer-announced original platforms.',
        'canonical_answer': '2022-10-04', 'aliases': ['October 4, 2022', '4 October 2022'],
        'precision': 'Issuer calendar date; no precise global availability time or local-time conversion claimed.',
        'scope_is_an_explicit_clarification': True,
        'scope_rationale': 'The named game and release relation are preserved; first public live-game launch distinguishes product release from later stage/platform launches. The publisher itself describes the initial early-access event as release/launch, and the dated issuer report confirms actual availability. Original wording did not explicitly say first; this interpretation and the earlier objection remain visible.',
        'prior_advice': {'trace': 'PRIOR_ADVICE_TRACE.json', 'turn_id': '01a13ea1-4d1b-7922-9c88-61309cb3b69a',
                         'old_recommendation': 'Do not adopt under unresolved release-stage scope.'},
        'initial_early_access_source': {'path': relative(early_path), 'sha256': sha(early_path.read_bytes()),
                                       'access_metadata': relative(BASE / 'sources/B_234_early.access.json')},
        'sources': sources, 'benchmark_used_to_choose_scope_or_answer': False,
        'benchmark_comparison_rerun': False,
        'independent_verifier': 'Codex trusted unblinded research controller',
        'human_decision_received': '可采纳', 'human_review_date': REVIEW_DATE,
        'human_examination_of_new_sources': None,
        'human_examination_note': 'Owner supplied their prior completed decision and authorized assistant supplementation; no new primary-source examination by the human is fabricated.',
        'formal_PASS_created': False, 'final_selection_performed': False, 'real_dispatch_enabled': False,
        'T0_utc': boundary['T0_utc'], 'protocol_sha256': boundary['protocol_sha256']}
    save('234_REFERENCE_SUPPLEMENT.json', supplement)
    after = text.encode('utf-8')
    # Reject concurrent edits rather than overwriting a newly changed human file.
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    (OUT / 'HUMAN_FORM_AFTER.md').write_bytes(after)
    diff = ''.join(difflib.unified_diff(before.decode('utf-8-sig').splitlines(keepends=True),
                                      text.splitlines(keepends=True),
                                      fromfile='human_form_before', tofile='human_form_after'))
    (OUT / 'REQUESTED_EDITS.diff').write_text(diff, encoding='utf-8', newline='\n')
    assert original_hashes == {name: sha((BASE / name).read_bytes()) for name in delivered_files}
    receipt = {
        'version': 'cp1-next50-human-review-receipt-r013', 'recorded_utc': now,
        'owner_instruction': 'Fill reviewer/date; keep234可采纳 and supplement its scope/answer; trace prior advice and fill235/247不采纳 reasons.',
        'reviewer': REVIEWER, 'actual_review_date_raw': '10/15/2026', 'actual_review_date': REVIEW_DATE,
        'date_precision': 'day', 'human_review_time_of_day': None,
        'source_form': relative(FORM), 'before_sha256': sha(before), 'after_sha256': sha(after),
        'parents': 50, 'components': 60, 'human_decision_counts': dict(Counter(u['human_decision'] for u in updated_units)),
        'decisions_changed_by_assistant': 0, 'untargeted_review_fields_unchanged': True,
        'assistant_drafted_notes_authorized_by_owner': sorted(targeted),
        'prior_advice_trace': 'PRIOR_ADVICE_TRACE.json',
        '235_prior_advisory': relative(BASE / 'review_followups/035_20261015_r001/ASSISTANT_ADVISORY_REVISION.json'),
        '247_exclusion_basis': 'ACL event identity ambiguity, traced to the exact prior final response; not date/venue factual falsity.',
        'human_source_examination_of_new_supplement': None,
        'preserved_initial_artifact_hashes': original_hashes,
        'units_received': [{**u, 'reviewer': REVIEWER, 'actual_review_date': REVIEW_DATE,
                            'note_authorship': 'assistant_under_current_owner_authorization' if u['unit_id'] in targeted else 'existing_human_form',
                            'formal_PASS_created': False} for u in updated_units],
        'formal_closeout_authorized': False, 'formal_closeout_performed': False,
        'final_selection_performed': False, 'model_dispatch_count': 0, 'real_dispatch_enabled': False,
        'T0_utc': boundary['T0_utc'], 'protocol_sha256': boundary['protocol_sha256'],
        'preflight_report': relative(PREFLIGHT)}
    save('HUMAN_REVIEW_RECEIPT.json', receipt)
    gate_after = subprocess.run([sys.executable, '-B', str(ROOT / 'implementation/cp1_isolation/r001/gate.py')], capture_output=True)
    (OUT / 'gate_after.stdout.txt').write_bytes(gate_after.stdout)
    (OUT / 'gate_after.stderr.txt').write_bytes(gate_after.stderr)
    assert gate_after.returncode == 0
    save('VALIDATION.json', {
        'passed': True, 'parents': len(re.findall(r'<!-- cp1-parent:', text)), 'components': len(updated_units),
        'all_60_decisions_preserved': True, 'only_4_requested_note_fields_changed': True,
        'identity_and_date_match_owner_instruction': True, 'initial_artifacts_unchanged': True,
        'new_launch_source_body_and_date_verified': True,
        'prior_advice_traced': [235, 247], 'gate_after_passed': True,
        'form_sha256': sha(FORM.read_bytes()), 'formal_PASS_created': False})
    print(json.dumps({'completed': True, 'reviewer': REVIEWER, 'actual_review_date': REVIEW_DATE,
                      'counts': receipt['human_decision_counts'], 'formal_PASS_created': False}, ensure_ascii=True))


if __name__ == '__main__':
    main()
