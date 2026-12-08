"""Use only v2.5 comparison codes; retain legacy classification and raw values."""
import json
from collections import Counter
from datetime import datetime, timezone
from initialize_closeout import OUT, read, save, sha
from build_closeout import rh

truths = read(OUT / 'TRUTH_RECORDS.json'); audit = []
for truth in truths:
    b = truth['benchmark_comparison']; before = b['comparison']; after = before
    reason = None
    if before == 'BENCHMARK_PARTIAL':
        after = 'BENCHMARK_UNCLEAR'
        reason = 'v2.5没有PARTIAL状态；年份/完整窗口/单位或精度缺项保留在说明，不判为已经完整匹配或明确错误。'
    elif before == 'BENCHMARK_DIFFERENCE':
        after = 'BENCHMARK_STALE_OR_WRONG'
        reason = '原字段与独立固定命题的人物/角色不同，按协议记录错误；未交换、修复或改写原始字段。'
    if truth['batch_rank'] == 142:
        after = 'BENCHMARK_UNCLEAR'
        reason = '父记录包含导演及日期，但两原字段与问句顺序交叉错位；保留字面绑定和原值，将拆分映射的不确定性统一记录为UNCLEAR，而非把互换字段后的值冒充原benchmark。'
    if truth['batch_rank'] == 89:
        after = 'BENCHMARK_UNCLEAR'
        reason = '原值October 13没有年份，原问题也没有显式年份；与其他未指明年份的产品日期比较采用同一精度缺项规则。'
    if before != after:
        b['legacy_comparison_code'] = before
        b['comparison'] = after
        b['classification_revision_reason'] = reason
        audit.append({'unit_id':truth['unit_id'],'batch_rank':truth['batch_rank'],
            'before':before,'after':after,'reason':reason,'raw_fields_and_answer_preserved':True,
            'truth_wording_stratum_eligibility_changed':False})
    assert b['comparison'] in {'BENCHMARK_MATCH','BENCHMARK_STALE_OR_WRONG','BENCHMARK_UNCLEAR'}
    truth['record_sha256']=rh({k:v for k,v in truth.items() if k!='record_sha256'})
save('BENCHMARK_CLASSIFICATION_AUDIT.json', {'created_utc':datetime.now(timezone.utc).isoformat(),
    'before_truth_records_sha256':sha(OUT/'TRUTH_RECORDS.json'),
    'allowed_protocol_codes':['BENCHMARK_MATCH','BENCHMARK_STALE_OR_WRONG','BENCHMARK_UNCLEAR'],
    'changes':audit,'raw_benchmark_and_historical_files_modified':False,
    'truth_or_eligibility_changed_by_comparison':False})
def replace(name,value): (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
tmap={t['unit_id']:t for t in truths};units=read(OUT/'UNIT_LEDGER.json')
for u in units:
    if u['unit_id'] in tmap:u['truth_record_sha256']=tmap[u['unit_id']]['record_sha256']
    u['record_sha256']=rh({k:v for k,v in u.items() if k!='record_sha256'})
umap={u['unit_id']:u for u in units};parents=read(OUT/'PARENT_LEDGER.json')
for p in parents:p['components']=[umap[uid] for uid in p['component_ids']]
cumulative=read(OUT/'CUMULATIVE_FIRST200_OVERLAY.json')
for r in cumulative:
    if r['batch']=='NEXT150':r['source_record_sha256']=umap[r['unit_id']]['record_sha256']
state=read(OUT/'RECONCILED_STATE.json')
state['benchmark_comparison_counts_for_qualified_units']=dict(Counter(t['benchmark_comparison']['comparison'] for t in truths if t['formal_status']=='PASS'))
replace('TRUTH_RECORDS.json',truths);replace('UNIT_LEDGER.json',units);replace('PARENT_LEDGER.json',parents)
replace('CUMULATIVE_FIRST200_OVERLAY.json',cumulative);replace('RECONCILED_STATE.json',state)
report=(OUT/'CLOSEOUT_REPORT.md').read_text(encoding='utf-8')
for t in truths:
    header=f'### 第{t["batch_rank"]:03d}条组件{t["component_ordinal"]}'
    start=report.index(header);end=report.find('\n### ',start+len(header))
    if end<0:end=report.index('\n## 验证与授权边界',start)
    block=report[start:end]
    line='原始答案比较：'+t['benchmark_comparison']['comparison']+'；'+t['benchmark_comparison'].get('explanation','')
    if t['benchmark_comparison'].get('classification_revision_reason'):line+=' '+t['benchmark_comparison']['classification_revision_reason']
    import re
    block=re.sub(r'^原始答案比较：.*$',lambda _:line,block,flags=re.M)
    report=report[:start]+block+report[end:]
anchor='family核对加入Twitter收购主体与交易估值的共同交易边'
report=report.replace(anchor,'原始答案比较统一为协议的MATCH、STALE_OR_WRONG、UNCLEAR三种机读代码；旧PARTIAL/DIFFERENCE分类及全部原字段另存，不调整题意、真值或资格。\n\n'+anchor)
(OUT/'CLOSEOUT_REPORT.md').write_text(report,encoding='utf-8')
print(json.dumps({'classification_changes':len(audit),'qualified_comparison_counts':state['benchmark_comparison_counts_for_qualified_units']},ensure_ascii=False))
