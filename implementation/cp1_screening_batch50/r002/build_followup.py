"""Read-only audit of original batch; create a separate human follow-up companion.

Never rewrite the original workbook/Markdown, mark PASS, or read reserved truth.
"""
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import hashlib
import html
import json
import re

ROOT = Path(__file__).resolve().parents[3]
BATCH = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT = BATCH / 'source_followup_20261003'

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def hashed(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def save(name, obj):
    path = OUT / name
    with path.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')

def main():
    authorization = read(OUT / 'SESSION_AUTHORIZATION_AND_PRESERVATION.json')
    original_changes = [r['path'] for r in authorization['original_files']
                        if not Path(r['path']).is_file() or hashed(Path(r['path'])) != r['sha256']]
    if original_changes:
        raise RuntimeError('Human or original file changed; preserve and review it: ' + repr(original_changes))
    data = read(BATCH / 'review_data.json')
    order = read(BATCH / 'processing_order.json')['all_500_in_order'][:50]
    batch = sorted(data['batch'], key=lambda r: r['processing_rank'])
    assert len(batch) == 50 and [r['source_id'] for r in batch] == order
    assert len(data['components']) == 57
    assert sum(r['component_count'] for r in batch) == 57
    assert len(set(c['component_id'] for c in data['components'])) == 57
    sources = read(OUT / 'SOURCE_FOLLOWUP.json')
    for s in sources['new_primary_sources']:
        observation = read(OUT / s['observation_file'])
        access = datetime.strptime(observation['accessed_utc'], '%Y-%m-%d %H:%M:%S UTC').replace(tzinfo=timezone.utc)
        s['assistant_access_timestamp_utc'] = access.isoformat().replace('+00:00', 'Z')
        s['assistant_access_timestamp_precision'] = 'UTC second; tool response received, cache crawl time is distinct'
        s['tool_observation_sha256'] = hashed(OUT / s['observation_file'])
        s['evidence_excerpt_sha256'] = hashlib.sha256(s['evidence_excerpt'].encode('utf-8')).hexdigest()
        assert s['human_reviewed'] is False and s['primary_page_snapshot_sha256'] is None
        assert len(s['evidence_excerpt'].split()) <= 25
    save('SOURCE_FOLLOWUP_ENRICHED.json', sources)

    text = (BATCH / 'CP1_batch50_screening.md').read_text(encoding='utf-8')
    human_sections = text.split('#### 人工审核：')[1:]
    human_values = []
    tracked = {'审阅者', '开始 UTC', '结束 UTC', '有效分钟', '独立核验答案',
               '本人直接查阅原始来源', '访问 UTC', '原始来源URL'}
    for section in human_sections:
        section = section.split('\n### ', 1)[0]
        for line in section.splitlines():
            fields = [v.strip() for v in line.split('|')]
            if len(fields) >= 4 and fields[1] in tracked and fields[2]:
                human_values.append({'record_id': section.splitlines()[0].strip(), 'field': fields[1], 'value': fields[2]})

    new_by_rank = {}
    for s in sources['new_primary_sources']:
        new_by_rank.setdefault(s['batch_rank'], []).append(s)
    failed_by_rank = {r['batch_rank']: r for r in sources['failed_source_rechecks']}
    rows = []
    for p in batch:
        sid, rank = p['source_id'], p['processing_rank']
        components = [c for c in data['components'] if c['parent_source_id'] == sid]
        assert len(components) == p['component_count']
        known = [s for s in data['sources'] if s['source_key'] in p['source_keys']]
        actions = []
        if p['reserved_id_overlap']:
            actions.append('按保留ID检查排除；不打开受保护真值或证据。')
        elif p['prior_id_overlap']:
            actions.append('确认既有公开ID对应关系及排除记录；无需新增真值查找。')
        elif p['proposed_reason'] == 'PRIOR_EXPOSURE':
            actions.append('使用公开题目与family边复核语义/事件重叠；保持建议状态，不能凭助手建议认定人工完成。')
        else:
            if p['proposed_reason']:
                actions.append('复核现有建议理由：' + p['proposed_reason'] + '；范围未解决时不自行补年份、国家或事件。')
            if p['alias_targets']:
                actions.append('确认与别名目标是否为相同事实及时间范围；按UTF-8最小组件ID确定规范候选，别名不得增加抽样机会。')
            if components:
                actions.append('逐组件直接查阅原始来源，独立确定命题、答案、时间/地域和精度；随后比较原始benchmark。')
            else:
                actions.append('复核零组件排除依据，不能查到答案后择易拆分。')
            if len(components) > 1:
                actions.append('确认完整拆分顺序、独立可评分性及同父family；保留所有组件，不按答案难易删选。')
        actions.append('记录实际审核人、UTC时间与有效分钟；共享来源用时只记一次或分摊。')
        rows.append({'processing_rank': rank, 'source_id': sid, 'original_query': p['original_query'],
                     'original_screening_status': p['screening_status'], 'component_ids': p['component_ids'],
                     'component_count': p['component_count'], 'proposed_reason': p['proposed_reason'],
                     'alias_targets': p['alias_targets'], 'prior_family_targets': p['prior_family_targets'],
                     'original_review_issue': p['issue_zh'], 'existing_sources': known,
                     'new_source_keys': [s['source_key'] for s in new_by_rank.get(rank, [])],
                     'source_recheck': failed_by_rank.get(rank), 'human_actions': actions,
                     'human_signoff': None, 'final_screening_decision_created': False})
    save('PARENT_FOLLOWUP_50.json', rows)

    esc = lambda v: html.escape(str(v), quote=True)
    body = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CP1 首批50条补核与人工复核导航</title>',
            '<style>body{font:16px/1.7 system-ui,sans-serif;max-width:1100px;margin:32px auto;padding:0 24px;color:#17212d}a{color:#145a98}section{border-top:1px solid #ccd5df;padding:24px 0}.note{background:#fff4d6;padding:18px}li{margin:6px 0}.tag{font-size:13px;color:#526375}table{border-collapse:collapse;width:100%}td,th{padding:10px;text-align:left;border-bottom:1px solid #dde4eb}summary{cursor:pointer;font-weight:600}.answer{background:#f4f7fa;padding:12px}@media print{details{display:block}body{font-size:12px}}</style>',
            '<h1>CP1 首批50条补核与人工复核导航</h1>',
            '<p>本次保持原50条顺序、57个组件和原审核文件。v2.5协议与原T0不变。新增材料仅保存在可信管理区。</p>',
            '<p class="note">当前人工复核尚未完成。助手检索、网页摘要及本报告均不能替代人工PASS。原审核表仍是填写入口；本页不自动写回，也不创建签字或审核用时。</p>',
            '<p><a href="../CP1_batch50_screening.md">打开原Markdown审核表</a> · <a href="../CP1_batch50_screening.xlsx">原Excel审核表</a> · <a href="SOURCE_FOLLOWUP_ENRICHED.json">新增来源及访问证据</a></p>',
            '<p>在原表按顺序填写审核人、实际查阅来源、时间范围、决定和真实分钟。快照须记录许可、路径和真实哈希，或如实写明限制。已完成项不得由构建脚本覆盖。</p>',
            '<p>本次新增三份可直接读取的原始文本：第17条仅补导演组件；第45条补CBS节目类型说明；第30条补BLS原始发布口径（仍须确认规范别名）。其余访问失败均保留，不能凭搜索缓存通过。</p>',
            '<p>历史组件落盘晚于部分网页发现的偏差继续保留，须人工确认拆分完整性；不能倒填时间消除偏差。family与全框架容量仍未冻结，本批不进行抽样或实验。</p>',
            '<table><tr><th>顺序</th><th>来源ID</th><th>现有状态</th><th>组件数</th></tr>']
    for row in rows:
        body.append(f'<tr><td><a href="#r{row["processing_rank"]}">{row["processing_rank"]:02}</a></td><td>{esc(row["source_id"])}</td><td>{esc(row["original_screening_status"])}</td><td>{row["component_count"]}</td></tr>')
    body.append('</table>')
    for row in rows:
        rank = row['processing_rank']
        body.extend([f'<section id="r{rank}"><h2>{rank:02}. {esc(row["source_id"])}</h2>',
                     f'<p>{esc(row["original_query"])}</p>',
                     f'<p class="tag">原状态：{esc(row["original_screening_status"])}；建议理由：{esc(row["proposed_reason"] or "无")}；组件：{row["component_count"]}</p>',
                     f'<p><a href="../CP1_batch50_screening.md#record-{rank:02}">对应原审核记录</a></p>',
                     f'<p>{esc(row["original_review_issue"])}</p>', '<ul>'])
        for action in row['human_actions']:
            body.append('<li>' + esc(action) + '</li>')
        body.append('</ul>')
        if row['source_recheck']:
            body.append('<p class="note">补核访问状态：' + esc(row['source_recheck']['result']) + '。' + esc(row['source_recheck']['remaining']) + '</p>')
        for source in new_by_rank.get(rank, []):
            body.extend(['<details><summary>新增助手来源核验（人工独立核验后再比较）</summary><div class="answer">',
                         '<p><a href="' + esc(source['url']) + '">' + esc(source['publisher'] + ' — ' + source['title']) + '</a></p>',
                         '<p>' + esc(source['assistant_proposition']) + '</p>',
                         '<p>定位：' + esc(source['locator']) + '</p>',
                         '<p>适用限制：' + esc(source['applicability']) + '</p>',
                         '<p>访问：' + esc(source['assistant_access_timestamp_utc']) + '。原网页完整快照未保存；证据摘录和工具观察哈希不能冒充原网页快照哈希。</p>', '</div></details>'])
        if row['existing_sources']:
            body.append('<details><summary>既有来源入口与适用限制（未在本次全部重新访问）</summary><ul>')
            for source in row['existing_sources']:
                body.append('<li><a href="' + esc(source['url']) + '">' + esc(source['source_key'] + ' — ' + source['publisher']) + '</a>：' + esc(source['assistant_access']) + '。' + esc(source['applicability']) + '</li>')
            body.append('</ul></details>')
        body.append('</section>')
    body.append('</html>')
    with (OUT / 'CP1_batch50_followup.html').open('x', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(body))
    audit = {'created_utc': datetime.now(timezone.utc).isoformat(), 'goal_complete': False,
             'current_goal_turn_classification': 'PROGRESS: fresh actual AppContainer preflight and gate; source follow-up; complete 50-parent human navigation; originals preserved.',
             'scope': 'Original existing first 50 raw parents, not a new 50 or full-500 completion.',
             'parent_count': len(rows), 'component_count': 57, 'zero_component_parents': sum(r['component_count'] == 0 for r in rows),
             'source_counts': dict(Counter(p['source_file'] for p in batch)),
             'original_files_preserved': len(authorization['original_files']), 'original_file_changes': original_changes,
             'markdown_human_review_section_count': len(human_sections), 'filled_markdown_human_fields': human_values,
             'existing_structured_human_log': data['human_log'], 'new_human_records_created': 0,
             'new_primary_source_records': len(sources['new_primary_sources']), 'failed_sources_rechecked': len(sources['failed_source_rechecks']),
             'PASS_created': 0, 'selection_performed': False, 'model_dispatch_count': 0,
             'protocol_and_T0_preserved': True, 'sealed_baseline_refreshed': False,
             'requirements': [
                 {'item': 'Existing 50-parent order and all component identities preserved', 'status': 'PROVEN', 'evidence': 'PARENT_FOLLOWUP_50.json'},
                 {'item': 'Fresh actual AppContainer checks before lookup and gate', 'status': 'PROVEN', 'evidence': authorization['preflight_report']},
                 {'item': 'Source assistance and failed access limitations retained', 'status': 'PROVEN_FOR_ASSISTANT_FOLLOWUP_NOT_HUMAN_PASS', 'evidence': 'SOURCE_FOLLOWUP_ENRICHED.json'},
                 {'item': 'Actual human direct primary examination, scope/family decisions, snapshots, identity and minutes', 'status': 'INCOMPLETE', 'evidence': 'Original editable Markdown/Excel; no human signoff created'},
                 {'item': 'Independent truth then benchmark comparison and final eligibility', 'status': 'HUMAN_PENDING', 'evidence': 'Original truth fields remain owner editable'},
                 {'item': 'Component-record timing deviation human review', 'status': 'INCOMPLETE_DISCLOSED', 'evidence': '../deviations.json'}],
             'remaining': 'Actual human primary-source review, decisions and time for this same 50-parent phase.',
             'blocked_goal_turn_count_since_current_authorized_resume': 0}
    save('COMPLETION_AUDIT.json', audit)
    save('FOLLOWUP_ARTIFACT_HASHES.json', {'files': [{'path': str(p.resolve()), 'sha256': hashed(p)} for p in sorted(OUT.iterdir()) if p.is_file()]})
    print(json.dumps({k: audit[k] for k in ('parent_count', 'component_count', 'original_files_preserved', 'new_primary_source_records', 'failed_sources_rechecked', 'PASS_created', 'goal_complete')}, ensure_ascii=False))

if __name__ == '__main__':
    main()
