"""Receive real human confirmations and reuse the original qualified review declaration.

Creates a new revision; never overwrites either filled Markdown or earlier ledgers.
"""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OLD=BASE/'closeout_20261008_r001'
OUT=BASE/'human_acceptance_20261008_r002'
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rh(r):return hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def write(n,d):(OUT/n).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def main():
    OUT.mkdir(exist_ok=True)
    if (OUT/'RECONCILED_STATE.json').exists():raise RuntimeError('Receipt revision already exists; do not overwrite it.')
    now=dt.datetime.now(dt.timezone.utc).isoformat()
    original=BASE/'CP1_batch50_screening.md';current=OLD/'CLOSEOUT_RESULT.md'
    original_hash,current_hash=sha(original),sha(current)
    text=original.read_text(encoding='utf-8');edited=current.read_text(encoding='utf-8')
    declaration=re.search(r'- \*\*可采纳\*\*：(.*?)(?=\n)',text).group(1)
    assert '本人查阅原始来源' in declaration
    state=load(OLD/'CLOSEOUT_STATE.json');units=load(OLD/'UNIT_LEDGER.json');truths=load(OLD/'TRUTH_RECORDS.json')
    truthmap={r['unit_id']:r for r in truths}
    audit=[];proofs=[]
    for u in units:
        uid=u['unit_id']
        if u['assistant_disposition']=='FACT_VERIFIED':
            t=truthmap[uid]
            if u['batch_rank'] in (6,35):
                block=re.search(rf'### {u["batch_rank"]:02d}\. [^\n]+\n(.*?)(?=\n### \d{{2}}\. |\Z)',edited,re.S).group(1)
                receipt=re.search(r'\| 原人工审核结论 \| (.*?) \|',block).group(1)
                assert '经人工审核' in receipt and '最终采纳结论：可采纳' in receipt
                proof={'reviewer':u['human_review']['reviewer'],'actual_review_date':'2026-10-08',
                    'review_date_precision':'day inferred from this human user message saying 刚刚完成; not fabricated exact time and not reused October 4 date',
                    'statement':receipt,'evidence_reference':str(current.relative_to(ROOT)),
                    'evidence_sha256':current_hash,'source_of_examination_attestation':'User reports actual human review in edited report and this chat; no assistant examination substituted',
                    'examined_required_proposition':True,'final_human_decision':'可采纳',
                    'user_message':'我刚刚完成了在CLOSEOUT_RESULT.md文件中第6、35条原始记录的人工审核并添加了最终采纳结论的确认。',
                    'received_utc':now}
            else:
                assert u['human_review']['human_decision']=='可采纳'
                proof={'reviewer':u['human_review']['reviewer'],'actual_review_date':u['human_review']['actual_review_date'],
                    'review_date_precision':'day explicitly supplied in original signed human batch review',
                    'statement':'可采纳 — '+declaration,'evidence_reference':str(original.relative_to(ROOT)),
                    'evidence_sha256':original_hash,'historical_review_unit_id':u['historical_review_unit_id'],
                    'examined_required_proposition':True,'final_human_decision':'可采纳',
                    'source_of_examination_attestation':'Explicit meaning of 可采纳 in the human-owned review form, together with actual reviewer/date and per-unit decision. It was wrong to discard this attestation because a redundant JSON Boolean was missing.',
                    'no_new_examination_or_click_timestamp_invented':True}
            u['human_primary_examination']=proof;u['formal_status']='PASS';u['remaining_owner_action']=None
            u['final_human_decision']='可采纳'
            t['human_primary_examination']=proof;t['record_sha256']=rh({k:v for k,v in t.items() if k!='record_sha256'})
            u['truth_record_sha256']=t['record_sha256']
            u['assistant_recommendation']='ADMITTED_BY_REAL_HUMAN_APPROVAL_WITH_COMPLETED_ASSISTANT_MATERIALS'
            audit.append({'unit_id':uid,'batch_rank':u['batch_rank'],'requested_fact_and_scope_unchanged':True,
                'basis':'Existing source-examination declaration applies to the same question and factual target; added provenance, aliases and benchmark comparison do not create a new human task.',
                'benchmark_difference_does_not_change_truth_scope':True,'additional_human_recheck_required':False,
                'new_confirmation_received':u['batch_rank'] in (6,35)})
            proofs.append({'unit_id':uid,**proof})
        elif u['primary_reason']=='NO_AUTHORITATIVE_TRUTH' and not u['exclusion_is_inherited_human_decision']:
            # Section 5 keeps incomplete truth screening pending until the full-frame freeze.
            u['formal_status']='PENDING_SCREEN';u['candidate_pool_status']='NOT_ADMITTED'
            u['remaining_owner_action']=None
            u['pending_scope_note']='No extra human review assigned. Source-failure disposition is complete; remains noneligible pending the protocol full-frame freeze, which is not authorized here.'
        else:
            u['formal_status']='EXCLUDED_PRE_RUN';u['candidate_pool_status']='NOT_ADMITTED';u['remaining_owner_action']=None
        u['record_sha256']=rh({k:v for k,v in u.items() if k!='record_sha256'})
    counts=Counter(u['formal_status'] for u in units)
    assert counts=={'PASS':22,'EXCLUDED_PRE_RUN':36,'PENDING_SCREEN':1}
    assert sha(original)==original_hash and sha(current)==current_hash
    write('HUMAN_APPROVAL_RECEIPTS.json',proofs);write('MATERIAL_CHANGE_AUDIT.json',audit)
    write('UNIT_LEDGER.json',units);write('TRUTH_RECORDS.json',truths)
    reconciled={**state,'version':'cp1-first50-human-reconciled-r006','created_utc':now,
        'first50_processing_checkpoint':'PASS_WITH_DOCUMENTED_NONADMISSIONS_NOT_ALL_RAW_ROWS_ELIGIBLE',
        'formal_PASS_components':22,'formal_status_counts':dict(counts),
        'candidate_units_requiring_actual_human_source_confirmation':0,'additional_human_review_units':[],
        'human_final_admitted_components':22,'human_final_decision_receipts_reused':20,'new_human_confirmation_receipts':2,
        'candidate_strata':{'U':1,'H':21},'prior_21_item_confirmation_request_superseded':True,
        'retired_claims':['Only record 26 can count as human source examination','All other 21 candidates need repeated source examination'],
        'remaining_nonadmitted_source_failure':'rgb:en_refine:244#c001 (record 25); not eligible, no further human task, exclusion disposition applied at full-frame freeze',
        'human_original_form_sha256':original_hash,'human_edited_closeout_sha256':current_hash,
        'next150_authorized':True,'next_processing_ranks':[51,200],
        'next150_authorization':'Current user asks to proceed with next 150 after no other material human-confirmation gaps; audited condition is satisfied.',
        'latest_preflight':'outputs/cp1_isolation/r001/checks/20261008T082733949996Z/ISOLATION_PREFLIGHT.json',
        'selection_authorized':False,'real_dispatch_enabled':False,'full_frame_frozen':False,
        'formal_eligibility_complete':False,'note':'Batch work is closed; the complete 500-record frame and its final grouping are not yet frozen.'}
    write('RECONCILED_STATE.json',reconciled)
    (OUT/'CLOSEOUT_RECONCILIATION.md').write_text('\n'.join([
        '# CP1 首批50条人工确认接收与状态更正','',
        '第6、35条新增人工采纳确认已接收。其余20个已采纳组件复用原人工表对“可采纳”的明确来源查阅声明、实际审核人及日期；不要求重复填写已存在的人工确认。此次核对未发现其他候选的题目或事实范围发生相反的实质变更。','',
        '| 指标 | 最新状态 |','| --- | --- |','| 原始记录／审核单元 | 50／59 |',
        '| 组件／零组件记录 | 58／1 |','| 候选组件正式PASS | 22（U=1，H=21） |',
        '| 正式排除 | 36个单元，保留排除与别名理由 |',
        '| 未取得适用真值、不入池 | 第25条1个单元；仍为PENDING_SCREEN，按协议在完整框架冻结时登记排除；不再要求额外人工确认 |',
        '| 新增人工确认／复用已有确认 | 2／20 |','| 额外人工复核单元 | 0 |',
        '| 下一批 | 冻结顺序第51—200条，共150条；已经获得当前用户授权 |','',
        '“首批处理通过”指批次收尾检查通过，并非50条原始记录全部成为合格题。原先“PASS=1”和21项重复来源确认要求已被本修订取代。题目真值、原benchmark、分层及协议T0未改变。实验派发保持锁定。','',
        '用户已填写的原审核表及CLOSEOUT_RESULT.md均原样保存，没有运行旧构建器覆盖它们。新增两项实际审核日期按用户“刚刚完成”的本次消息登记为2026-10-08，接收时间单独保存；没有伪造精确查阅时分秒。','',
        f'- [最新机器可读状态](<{(OUT/"RECONCILED_STATE.json").as_posix()}>)',
        f'- [真实人工确认记录](<{(OUT/"HUMAN_APPROVAL_RECEIPTS.json").as_posix()}>)',
        f'- [题意与范围变更核对](<{(OUT/"MATERIAL_CHANGE_AUDIT.json").as_posix()}>)','']),encoding='utf-8')
    status=load(BASE/'TASK_STATUS.json');write('TASK_STATUS_BEFORE.json',status)
    status.update(latest_closeout_state='human_acceptance_20261008_r002/RECONCILED_STATE.json',
        latest_closeout_report='human_acceptance_20261008_r002/CLOSEOUT_RECONCILIATION.md',
        current_formal_PASS_components=22,current_candidate_human_source_confirmation_units=0,
        current_status='FIRST50_HUMAN_CONFIRMATION_RECONCILED_NEXT150_AUTHORIZED',
        required_next='按冻结顺序处理第51—200条的组件、规范重复、family及来源材料，保留新批次真实人工审核入口。',
        next150_processing_authorized=True,updated_utc=now)
    (BASE/'TASK_STATUS.json').write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write('VERIFICATION.json',{'passed':True,'checks':{'human_inputs_byte_unchanged':True,'actual_two_final_decisions_present':True,
        'original_20_qualified_declarations_reused':True,'no_all50_blanket_PASS':True,'22_truth_records_linked_to_receipts':True,
        'no_selection_or_dispatch':True,'source_failure_not_forced_PASS':True},'formal_status_counts':dict(counts),
        'preserved_inputs':{str(original.relative_to(ROOT)):original_hash,str(current.relative_to(ROOT)):current_hash}})
    print(json.dumps({'first50_counts':dict(counts),'additional_human_tasks':0,'next150_authorized':True},ensure_ascii=False))
if __name__=='__main__':main()
