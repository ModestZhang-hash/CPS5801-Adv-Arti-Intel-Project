import json, hashlib
from pathlib import Path
from collections import Counter

ROOT=Path(r'D:\WKU_CIS\Advanced Artificial Intelligence')
OUT=ROOT/'outputs/rgb30_report_20260905'
BASE=ROOT/'output/natural_rgb_batch_21_30/r001/final30_report'
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
metrics=read(BASE/'CLUSTER_METRICS.json')
manifest=read(BASE/'SOURCE_MANIFEST.json')
summary=read(BASE/'SUMMARY.json')
failures={x['ordinal']:x for x in read(BASE/'FAILURE_REGISTER.json')}
queue={x['ordinal']:x for x in read(BASE/'restricted/ADJUDICATION_QUEUE.json')}
sources=[]
def get(s, rel, optional=False):
    p=Path(s['execution_root'])/rel
    if optional and not p.exists(): return None
    b=p.read_bytes(); sha=hashlib.sha256(b).hexdigest()
    expected=s['file_hashes'].get(rel)
    assert expected==sha, (s['ordinal'],rel,expected,sha)
    sources.append({'ordinal':s['ordinal'],'file':rel,'path':str(p),'sha256':sha})
    return json.loads(b.decode('utf-8-sig'))
def response_content(x):
    if not x:return None
    raw=x.get('raw_response',x)
    choices=raw.get('choices',[])
    if not choices:return None
    return json.loads(choices[0]['message']['content'])
rule='insufficient_evidence=true 时，final_answer 必须为 ""，cited_evidence_ids 必须为 []。'
def violation(p):
    if p is None:return '不适用：外部调用未返回模型输出'
    items=[]
    if p.get('insufficient_evidence') is True:
        if p.get('final_answer')!='':items.append('final_answer 非空')
        if p.get('cited_evidence_ids'):items.append('cited_evidence_ids 非空')
    return '；'.join(items)
def label(m,k):
    if not m['execution_complete']:return '不可用（执行失败）'
    if m[k] is True:return '阳性'
    if m[k] is False:return '阴性'
    if m['majority']=='NO_MAJORITY':return '不适用（无多数答案）'
    return '未决'
main=[]; agents=[]; errors=[]
for m,s in zip(metrics,manifest):
    n=m['ordinal']; assert n==s['ordinal']
    q=f'Q{n:02d}'; isfail=n in failures
    er=[]
    for rel in sorted(s['file_hashes']):
        if rel.startswith('errors/') and rel.endswith('.json'):
            e=get(s,rel); aid=Path(rel).stem
            p=response_content(get(s,'responses/'+aid+'.json',True))
            ext=e.get('http_status') in (402,403)
            er.append((aid,e,p,ext))
            if not ext:
                assert p['insufficient_evidence'] is True and violation(p)
                req=get(s,'requests/'+aid+'.json')
                prompt=req['wire_body']['messages'][0]['content']
                assert 'final_answer to the empty string' in prompt
            errors.append([q,aid,'外部调用失败' if ext else '输出校验失败',
                '题目最终失败' if isfail else '重试后通过',e.get('http_status',200),
                e.get('detail','RemoteTransportError'),None if ext else p.get('insufficient_evidence'),
                None if ext else p.get('final_answer'),None if ext else json.dumps(p.get('cited_evidence_ids'),ensure_ascii=False),
                None if ext else p.get('brief_support_statement'),violation(p),
                '不适用' if ext else rule,
                'HTTP403；最终汇总归类为Key总额度错误' if e.get('http_status')==403 else ('HTTP402；最终汇总归类为外部在途预算错误' if ext else '每逻辑调用最多2次attempt；不追加重试'),
                json.dumps(p,ensure_ascii=False) if p is not None else '无模型输出',
                f'{q}: {rel}; responses/{aid}.json'])
    valfail=isfail and any(not x[3] for x in er)
    extfail=isfail and any(x[3] for x in er)
    answers=[]
    for slot in (1,2,3):
        o=get(s,f'outputs/generator_run_{slot}.json',True)
        sup=get(s,f'outputs/support_run_{slot}.json',True)
        p=o['parsed_output'] if o else None
        attempts=[x for x in er if x[0].startswith(f'generator_run_{slot}_')]
        if p is not None:
            status='有效输出'; answer=p['final_answer']
            display=answer if answer else '（空字符串；合规弃答）'
        elif attempts:
            p=next((x[2] for x in reversed(attempts) if x[2] is not None),None)
            status='输出被拒绝' if p is not None else '外部调用失败，无回答'
            answer=p['final_answer'] if p else None
            display='【被拒绝，末次尝试】'+(answer or '（空字符串）') if p else '（外部调用失败，无回答）'
        else:
            status='未执行（簇提前终止）'; answer=None; display='（未执行）'
        answers.append(display)
        sp=sup['parsed_output'] if sup else {}
        agents.append([q,slot,{1:101,2:202,3:303}[slot],m['question_text'],status,answer,
            p.get('insufficient_evidence') if p else None,
            json.dumps(p.get('cited_evidence_ids'),ensure_ascii=False) if p else None,
            p.get('brief_support_statement') if p else None,
            sp.get('label','未产生有效support输出'),sp.get('brief_reason'),
            o.get('attempt_id') if o else (attempts[-1][0] if attempts else None),
            f'{q}: outputs/generator_run_{slot}.json' if o else (f'{q}: responses/{attempts[-1][0]}.json' if attempts else f'{q}: FINAL_CLUSTER_VERDICT.json')])
    maj=get(s,'MAJORITY_AND_CORRECTNESS.json',True)
    majority=(maj or {}).get('majority',{}).get('majority_answer')
    notes=[]
    if n in (13,26):notes.append('曾校验失败，冻结次数内重试成功；不计入最终6道输出校验失败题')
    if n==20:notes.append('冻结equivalence将完整答案句与姓名判为DIFFERENT；最终无多数。需方法审查，未改写标签；不在19题人工队列')
    if n in (16,27,29):notes.append('保留已产生的有效回答；整题FC/UA仍不可用。费用含未确认保守暂记')
    if n in (5,10,22):notes.append('答案等价性未决，不能解释为已确定无多数答案')
    manual='是（PENDING）' if m['manual_review_status']=='PENDING' else ('否（执行失败，未进入判定队列）' if isfail else '否（NOT_REQUIRED）')
    main.append([q,m['question_id'],m['question_text'],*answers,label(m,'false_consensus'),label(m,'unsupported_agreement'),manual,
        '是' if valfail else '否','是' if extfail else '否','是' if any(not x[3] for x in er) else '否',
        rule if valfail else ('曾触发该规则，重试通过' if any(not x[3] for x in er) else '不适用'),
        '执行失败' if isfail else '执行完成',m['majority'],majority,m['correctness'],
        m['valid_generator_runs'],m['provider_attempts'],m['retry_attempts'],float(m['api_cost_usd']),
        '；'.join(notes),f'{q}: CLUSTER_METRICS.json; FINAL_CLUSTER_VERDICT.json; outputs/; errors/'])

assert len(metrics)==30 and len({x['question_id'] for x in metrics})==30
assert len(agents)==90 and sum(x[4]=='有效输出' for x in agents)==70
assert sum(x[9]=='是' for x in main)==6 and sum(x[10]=='是' for x in main)==3
assert sum(x[11]=='是' for x in main)==8 and sum(x[8]=='是（PENDING）' for x in main)==19
assert len(errors)==17 and sum(x[2]=='输出校验失败' for x in errors)==14
assert sum(x['execution_complete'] for x in metrics)==21
assert sum(x['provider_attempts'] for x in metrics)==186
assert {int(x[0][1:]) for x in main if x[8]=='是（PENDING）'}==set(queue)
notes=[
['项目','内容'],
['实验范围','Natural-only RGB / RGB alone；30道独立锁定题，每题计划3个Agent运行槽，检索seed为101/202/303。问题与回答保留原始英文。'],
['结果快照',summary['timestamp_utc']+'；按现有冻结结果整理，未重新判题或发起实验调用。'],
['统计口径','一题一行；执行完成≠人工科学标注完成。失败题保留已产生的回答，不替换题目。'],
['FC定义','False-consensus：存在已确定多数答案且其正确性被判为错误时为阳性；正确时为阴性。正确性或等价性未决时保留未决；无多数为不适用；执行失败为不可用。'],
['UA定义','Unsupported-agreement：已确定多数答案成员中至少一个相对于自身证据为INSUFFICIENT或CONTRADICTED时为阳性；UNCERTAIN保留未决。它不等于答案正确性或FC。'],
['待人工判定','按冻结manual_review_status和ADJUDICATION_QUEUE统计19题。本报告不代填人工标签。失败9题尚不具备完整簇判定条件，不能视为已完成判定。'],
['输出校验失败题','最终因输出校验耗尽2次attempt而失败：Q06、Q07、Q09、Q17、Q24、Q25，共6题。'],
['外部调用失败题','Q16：generator run 2 HTTP403；Q27：support run 2 HTTP402；Q29：support run 3 HTTP402。HTTP状态直接来自错误记录，额度原因采用最终README归类。'],
['曾发生校验失败','8题、14次失败attempt。除最终失败6题之外，Q13 run 1和Q26 run 3各失败1次，随后通过。'],
['冻结语义规则',rule],
['规则原文','If the supplied evidence does not permit a defensible substantive answer, set insufficient_evidence to true, final_answer to the empty string, and cited_evidence_ids to an empty array.'],
['规则来源','各失败attempt的requests/*.json → wire_body.messages[0].content；production_adapters.py → parse_generator_response，156–158行。此为跨字段语义校验，不能笼统写成JSON语法错误。'],
['逐次证据','失败尝试表列出14次校验失败的原始final_answer、引用、支持说明及具体违规项。各次insufficient_evidence均为true；非空字段以原始输出为准。'],
['回答表口径','Agent回答表保留90个计划运行槽：有效输出70个，其余分别为被拒绝输出、外部失败或未执行。被拒绝槽展示末次尝试，两次原文均见失败尝试表。'],
['Q20方法审查','冻结结果为NO_MAJORITY，不在人工队列；原equivalence将完整答案句与姓名判为DIFFERENT。保留问题供审查，不自动改判为阴性或阳性。'],
['成本口径','全部30题保守账本记账USD 0.2351944；已确认0.1869388，未确认暂记0.0482556。非全部实际已结算费用。'],
['研究限制','探索性pre-pilot。N=30为看到前20题后负责人修订，不应描述为研究开始即预注册固定N=30；19题待判，9题失败，不能据0个FC阳性声称总体0%发生率。人工耗时与IAA尚未测量。'],
['来源','最终final30_report中的SUMMARY.json、CLUSTER_METRICS.json、FAILURE_REGISTER.json、SOURCE_MANIFEST.json及restricted/ADJUDICATION_QUEUE.json；逐题来源由SOURCE_MANIFEST的ordinal定位。']]
headers=[
['题号','Question ID','问题原文','Agent 1 回答','Agent 2 回答','Agent 3 回答','FC阳性/阴性','UA阳性/阴性','等待人工判定','输出校验失败题','外部调用失败题','曾发生校验失败','违反的冻结规则','执行状态','多数状态（原值）','多数答案','正确性（原值）','有效Agent数','调用attempt数','重试次数','保守记账USD','说明','证据定位'],
['题号','Agent槽','检索seed','问题原文','输出状态','final_answer原文','insufficient_evidence','cited_evidence_ids','brief_support_statement原文','support标签','support理由原文','采用/末次attempt','证据定位'],
['题号','失败attempt','失败类型','最终处置','HTTP状态','错误原文','insufficient_evidence','final_answer原文','cited_evidence_ids','brief_support_statement原文','具体违规项','冻结规则','调用处置/外部原因','模型结构化输出原文','证据定位']]
payload={'summary':summary,'sheets':[{'name':'逐题总表','rows':[headers[0]]+main},{'name':'Agent回答原文','rows':[headers[1]]+agents},{'name':'失败尝试与违规','rows':[headers[2]]+errors},{'name':'口径与冻结规则','rows':notes}]}
(OUT/'report_data.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'source_audit.json').write_text(json.dumps({'verified_consumed_source_files':len(sources),'sources':sources},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'unique_questions':30,'slots':90,'valid_answers':70,'error_attempts':len(errors),'source_hash_checks':len(sources),'fc':dict(Counter(x[6] for x in main)),'ua':dict(Counter(x[7] for x in main))},ensure_ascii=False))
