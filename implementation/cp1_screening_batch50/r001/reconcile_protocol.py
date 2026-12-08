from pathlib import Path
import hashlib, json, difflib
from datetime import datetime, timezone


# Current Markdown workflow supersedes this historical writer.
if (Path(__file__).resolve().parents[3] / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/REVIEW_WORKFLOW.json').exists():
    raise SystemExit('Historical writer disabled; preserve human Markdown and use r003/review_workflow.py.')

ROOT = Path.cwd()
OUT = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
source = ROOT / 'docs/CP1_formal_question_selection_and_annotation_protocol_v2.5_2026-09-28.md'
current = source.read_bytes()
historical_hash = json.loads((ROOT / 'tmp/cp1_protocol_v25/verification_result.json').read_text(encoding='utf-8'))['protocol_sha256']
text = current.decode('utf-8')
old = text.replace('The primary research question is: \n\n', 'The primary research question is: ').replace('** \n\nThe secondary question', '** The secondary question')
old_bytes = old.encode('utf-8')
assert hashlib.sha256(old_bytes).hexdigest() == historical_hash
delta = ''.join(difflib.unified_diff(old.splitlines(True), text.splitlines(True), fromfile='verified_2026-09-28', tofile='current_2026-10-03'))
(OUT / 'protocol_reconstructed_verified_v2.5.txt').write_bytes(old_bytes)
(OUT / 'protocol_formatting_delta.diff').write_text(delta, encoding='utf-8')
result = {'verified_utc': datetime.now(timezone.utc).isoformat(), 'current_source_path': str(source), 'current_sha256': hashlib.sha256(current).hexdigest(), 'historical_sha256': historical_hash, 'historical_bytes_reconstructed_exactly': True, 'difference': 'Four LF characters separate the primary research question into its own display paragraph. Joining those lines recovers the exact historical SHA-256.', 'substantive_rule_changes': False, 'reconstruction_evidence': 'protocol_history_evidence.json', 'instructor_approval_evidence': 'email/reply_to_Joe_update5.md', 'approval_boundary': 'Instructor reply approves version v2.5; exact bytes of the sent email attachment are not independently available. Content equivalence of current and historically verified versions is proven; no human signature is invented.', 'remaining_owner_input': 'Confirm actual human screener identity and complete substantive review/time records.'}
(OUT / 'protocol_version_reconciliation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
deviations = json.loads((OUT / 'deviations.json').read_text(encoding='utf-8'))
for record in deviations:
    if record['id'] == 'VERSION_BINDING':
        record['status'] = 'CONTENT_EQUIVALENCE_VERIFIED_ATTACHMENT_BYTES_UNAVAILABLE'
        record['detail'] = result['difference']
        record['restriction'] = result['approval_boundary']
        record['reconciliation_record'] = 'protocol_version_reconciliation.json'
(OUT / 'deviations.json').write_text(json.dumps(deviations, ensure_ascii=False, indent=2), encoding='utf-8')
for name in ['activation.json', 'resource_checkpoint.json', 'review_data.json']:
    p = OUT / name
    data = json.loads(p.read_text(encoding='utf-8'))
    if name == 'review_data.json':
        data['deviations'] = deviations
        data['stats']['protocol_binding'] = 'V2_5_CONTENT_EQUIVALENCE_VERIFIED'
        data['activation']['protocol_content_equivalence'] = 'protocol_version_reconciliation.json'
    elif name == 'resource_checkpoint.json':
        data['protocol_binding'] = 'V2_5_CONTENT_EQUIVALENCE_VERIFIED'
    else:
        data['protocol_content_equivalence'] = 'protocol_version_reconciliation.json'
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
report = OUT / 'CP1_batch50_report.html'
html = report.read_text(encoding='utf-8')
html = html.replace('协议版本哈希待负责人确认。', '协议历史哈希已重建验证：与当前版本仅有主问题段落换行差异，无规则变更。邮件附件的实际字节未独立取得。')
html = html.replace('先核对当前v2.5与获批附件的版本绑定；随后按固定顺序审阅。', '历史与当前v2.5正文内容等价已核验；请按固定顺序开展真实人工审阅。')
html = html.replace('</html>', '<h2>版本复核补充</h2><p>通过恢复主研究问题的原段落布局，重建文件SHA-256与2026-09-28历史核对结果完全一致。差异仅为4个换行字符，未发现规则变化。复核记录、完整重建文本及逐行差异保存在本报告目录。导师邮件按v2.5版本批准，实际邮件附件字节尚无独立证据。</p><h2>人工填写说明</h2><p>Excel新增答案类型、必需命题、benchmark组件映射及比较理由、快照许可、本人直接查阅来源、冲突说明、全部排除理由和执行文本不泄露答案确认。填表完整性只是记录检查，不能自动证明真值正确。有效分钟按组件记录实际投入，共用查阅时间只记一次或分摊，避免重复累计；先独立核验真值，再读取原始benchmark比较。</p></html>')
report.write_text(html, encoding='utf-8')
print(json.dumps(result, ensure_ascii=True, indent=2))
