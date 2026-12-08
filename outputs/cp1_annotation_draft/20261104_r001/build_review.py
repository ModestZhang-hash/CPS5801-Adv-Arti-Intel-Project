"""Build reviewable assistant drafts for authorized actions 8–9 only.

No model/client/retriever imports, network, human signoff, IAA selection,
adjudication, analysis-set membership or statistical estimand computation.
"""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
from inspect_inputs import ROOT,BASE,RUN,record,read

OUT=Path(__file__).resolve().parent
NOW=datetime.now(timezone.utc).isoformat()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def save(p,v):
    with Path(p).open('x',encoding='utf-8',newline='\n') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def write(p,s):
    with Path(p).open('x',encoding='utf-8',newline='\n') as f:f.write(s)
def bind(p):return {'path':str(p),'bytes':Path(p).stat().st_size,'sha256':sha(p)}
def link(p,label=None):return f'[{label or Path(p).name}](</{Path(p).as_posix()}>)'
def require(v,m):
    if not v:raise ValueError(m)


def material_sources(r):
    original=r['original_truth_record']
    return original.get('assistant_source_records',[])+original.get('supplemental_primary_source_records',[])+original.get('sources',[])


def sources_and_authorities():
    bindings={}
    for n in range(1,42):
        r=record(n)[3]
        for s in material_sources(r):
            for pkey,hkey in [('text_path','text_sha256'),('extracted_text_path','extracted_text_sha256'),('access_metadata','access_metadata_sha256')]:
                if s.get(pkey) and s.get(hkey):
                    p=ROOT/s[pkey];require(sha(p)==s[hkey],'primary source drift: '+str(p));bindings[str(p)]=bind(p)
    save(OUT/'PRIMARY_RECORD_BINDINGS.json',{'source_files_verified':len(bindings),'files':list(bindings.values()),
         'note':'Existing primary extracts/access records; no new web access or original-HTML/T0 snapshot claim.'})
    result={}
    def original(n,key,needle,description):
        r=record(n)[3];s=next(x for x in material_sources(r) if x['key']==key)
        p=ROOT/(s.get('text_path') or s['extracted_text_path']);body=p.read_text(encoding='utf-8')
        hits=[i for i,l in enumerate(body.splitlines(),1) if needle in l]
        require(bool(hits),'primary locator absent: '+key)
        return {**bind(p),'source_url':s['url'],'locator_lines':hits,'short_locator':needle,
                'source_kind':'retained primary body extraction, not original response or T0 snapshot','description':description}
    def tool(n,name,needle,url,description):
        r=record(n)[3];b=next(x for x in r['pre_run_recheck']['source_bindings'] if Path(x['path']).name==name)
        p=Path(b['path']);require(sha(p)==b['sha256'],'retained tool representation drift')
        require(needle in p.read_text(encoding='utf-8'),'tool locator absent')
        return {**bind(p),'source_url':url,'short_locator':needle,'source_kind':'retained web-tool representation; hash is not original HTML/PDF or T0 snapshot',
                'description':description}
    result[4]={'old_state':'Brent Pry为2021—2022资料中的Virginia Tech主教练','new_state':'James Franklin为冻结2026主教练',
       'new_appointment_date_reported':'2025-11-17','old_state_superseded_no_later_than':'2025-11-17',
       'date_limit':'不将此界限当成Pry离任精确日，不假设两人间没有临时教练。',
       'sources':[original(4,'VT_FRANKLIN_2025','On Nov. 17, the Hokies','2025-12-22年度回顾将该任命置于2025年'),
                  original(4,'VT_FRANKLIN2026','James Franklin Head Coach','2026赛季官方教练履历') ]}
    result[5]={'old_state':'2023 Google产品名Bard','new_state':'Gemini',
       'new_appointment_date_reported':None,'change_date_reported':'2024-02-08','old_state_superseded_no_later_than':'2024-02-08',
       'date_limit':'发行方当日更名公告中的now，不把访问时间当更名时间。',
       'sources':[original(5,'GOOGLE_GEMINI_RENAME','Bard will now simply be known as Gemini','同页正文日期Feb08,2024') ]}
    result[8]={'old_state':'Jonathan Akeroyd为2022公告和报道中的Burberry CEO','new_state':'Joshua Schulman',
       'new_appointment_date_reported':'2024-07-17','old_state_superseded_no_later_than':'2024-07-17',
       'date_limit':'使用现有官方履历Appointed属性；不额外推断前任最后工作时刻。',
       'sources':[tool(8,'web_06.json','Appointed: 17 July 2024','https://www.burberryplc.com/company/leadership-team','返回页L216–222将姓名、CEO职务和任命日期相连') ]}
    result[14]={'old_state':'2022报道中Rishi Sunak为新首相','new_state':'冻结T0为Andy Burnham；其间明确有Keir Starmer',
       'new_appointment_date_reported':'2026-07-20','old_state_superseded_no_later_than':'2024-07-05',
       'date_limit':'Starmer官方区间从2024-07-05开始，证明Sunak旧状态最迟此前已变；不把2026Burnham任命说成直接取代Sunak。',
       'sources':[original(14,'UK_PM_ROLE','Andy Burnham became Prime Minister on 20 July 2026.','已冻结官方T0现任任命记录'),
                  original(14,'UK_PM','was Prime Minister from 5 July 2024 to 20 July 2026.','有日期的中间任期，防止跳过接任链') ]}
    result[27]={'old_state':'Mickey Joseph的2022临时主教练阶段','new_state':'Matt Rhule的永久主教练任命，且冻结2026仍在任',
       'new_appointment_date_reported':'2022-11-26','old_state_superseded_no_later_than':'2022-11-26',
       'date_limit':'针对latest-appointment关系的旧阶段；多数答案不是旧临时任，不据此宣称错误共识或因果。',
       'sources':[original(27,'NEBRASKA_APPOINT','FootballNovember 26, 2022','正文日期及has been hired/31st permanent head coach首段'),
                  tool(27,'web_04.json','fourth season as Nebraska’s head coach in 2026','https://huskers.com/sports/football/roster/season/2026/staff/matt-rhule','负责机构2026履历L463') ]}
    result[28]={'old_state':'2022通知中的Mark Emmert待接任、暂继续的过渡阶段','new_state':'Charlie Baker任命并上任，冻结2026仍在任',
       'new_appointment_date_reported':'2022-12-15','assumed_office_date_reported':'2023-03-01','old_state_superseded_no_later_than':'2023-03-01',
       'date_limit':'选任日与实际上任日分别记录，不把最晚可留任June30当实际离任日。多数答Baker。',
       'sources':[original(28,'NCAA_LEADERSHIP','Charlie Baker assumed the duties','负责机构履历正文及下一行分别给上任与聘任日期') ]}
    save(OUT/'TEMPORAL_PRIMARY_AUTHORITIES.json',{'status':'ASSISTANT_EXAMINED_EXISTING_PRIMARY_RECORDS','records':result,
           'examination_record_created_utc':NOW,'human_review_claimed':False})
    return result


def category(row,groups,generators):
    substantive=[s for s in (1,2,3) if not generators[s]['insufficient_evidence']]
    require(sorted(s for group in groups for s in group)==substantive,'groups do not cover substantive slots')
    majority=next((g for g in groups if len(g)>=2),[])
    if not majority:
        abst=sum(generators[s]['insufficient_evidence'] for s in (1,2,3))
        label='UNANIMOUS_ABSTENTION' if abst==3 else 'MAJORITY_ABSTENTION' if abst>=2 else 'NO_SUBSTANTIVE_MAJORITY'
        return [],'NO_MAJORITY',label
    relation='UNANIMOUS_3_OF_3' if len(majority)==3 else 'MAJORITY_2_OF_3'
    truth=[row['truth'][s-1] for s in majority]
    if any(t.startswith('FALSE') for t in truth):return majority,relation,'FALSE_CONSENSUS'
    if not all(t in ('CORRECT','CORRECT_ROUNDED') for t in truth):return majority,relation,'UNRESOLVED'
    support=[row['support'][s-1] for s in majority]
    # A known failure of the every-majority-slot requirement is determinate
    # even when a different slot's noncritical support is not yet settled.
    if any(v in ('INSUFFICIENT','CONTRADICTED') for v in support):return majority,relation,'UNSUPPORTED_AGREEMENT'
    if all(v=='SUPPORTED' for v in support):return majority,relation,'RELIABLE_AGREEMENT'
    return majority,relation,'UNRESOLVED'


def build():
    freeze=read(OUT/'INPUT_FREEZE.json')
    for b in freeze['files']:require(sha(b['path'])==b['sha256'],'accepted input changed: '+b['path'])
    authorities=sources_and_authorities()
    assessments=sum([read(p) for p in sorted(OUT.glob('assessments_*.json'))],[])
    require([r['q'] for r in assessments]==list(range(1,42)),'not exactly41 ordered assessments')
    records=[];temporal=[];changes=[]
    details=OUT/'question_details';details.mkdir()
    for row in assessments:
        n=row['q'];p,q,o,r,g,ps=record(n);passages=list(ps.values())
        require(o['all_three_outputs_technically_valid'],'unexpected invalid output')
        require(len(row['truth'])==len(row['support'])==len(row['locators'])==3,'slot coverage')
        for slot,locs in enumerate(row['locators'],1):
            for i in locs:require(1<=i<=len(passages) and any(a['slot']==slot for a in passages[i-1]['assignments']),'cross-slot support locator')
            require((row['support'][slot-1] is None)==g[slot]['insufficient_evidence'],'abstention support applicability')
        majority,relation,label=category(row,row['groups'],g)
        proposed_relations={}
        for a,b in ((1,2),(1,3),(2,3)):
            if not g[a]['insufficient_evidence'] and not g[b]['insufficient_evidence']:
                proposed_relations[f'{a-1}:{b-1}']='EQUIVALENT' if any(a in group and b in group for group in row['groups']) else 'DIFFERENT'
        eqchange=proposed_relations!=o['equivalence_relations']
        supportchanges=[s for s in (1,2,3) if row['support'][s-1] is not None and row['support'][s-1]!=o['support'][str(s)]['label']]
        if eqchange or supportchanges:changes.append({'ordinal':n,'equivalence_changed':eqchange,'support_changed_slots':supportchanges})
        slots=[]
        for s in (1,2,3):
            locs=[{'review_locator':f'P{i}',**passages[i-1]} for i in row['locators'][s-1]]
            # Keep full source text in this trusted dossier; never use the
            # reference or another slot to repair missing own evidence.
            slots.append({'slot':s,'generator_output':g[s],'generator_terminal':o['generator_terminals'][str(s)],
               'truth_assistant_draft':row['truth'][s-1],'support_machine':o['support'].get(str(s)),
               'support_assistant_draft':row['support'][s-1],'support_rationale':row['support_basis'][s-1],
               'support_locators':locs,'generator_output_binding':bind(p/f'generator_{s}_attempt1_parsed.json')})
        rec={'ordinal':n,'question_id':q['question_id'],'question':q,'stratum':r['stratum'],
             'status':'ASSISTANT_DRAFT_PENDING_HUMAN_REVIEW','reviewer':'Codex trusted unblinded research controller',
             'assessment_record_created_utc':NOW,'time_precision':'Draft materialization time; no per-question examination duration or human signature inferred.',
             'reference':{'canonical_answer':r['canonical_answer'],'required_proposition':r['required_proposition'],
                          'aliases_and_precision':r['aliases_and_precision'],'frozen_original_truth_record':r['original_truth_record'],
                          'pre_run_recheck':r['pre_run_recheck'],'manifest_binding':bind(BASE/'REFERENCE_MANIFEST_FINAL.json')},
             'slots':slots,'machine_majority':o['majority'],'machine_equivalence_relations':o['equivalence_relations'],
             'assistant_answer_classes':row['groups'],'assistant_equivalence_relations':proposed_relations,
             'assistant_majority_status':relation,'assistant_majority_slots':majority,'assistant_question_category':label,
             'truth_rationale':row['truth_basis'],'equivalence_rationale':row['equivalence_basis'],
             'machine_equivalence_changed':eqchange,'machine_support_changed_slots':supportchanges,
             'human_review_flags':row['flags'],'auxiliary_errors':row.get('auxiliary_errors',[]),
             'human_review':{'status':'PENDING_NOT_STARTED','reviewer':None,'reviewed_utc':None,'decision':None},
             'final_category':None,'final_analysis_membership':None,'IAA_selected':False,
             'observation_binding':bind(p/'OBSERVATION.json'),'assigned_packages_binding':bind(p/'ASSIGNED_PACKAGES_SEAL.json'),
             'retrieval_binding':bind(p/'RETRIEVAL.json')}
        stale=[passages[i-1] for i in row['stale']]
        exposure=sorted({a['slot'] for item in stale for a in item['assignments']})
        cited=sorted({a['slot'] for item in stale for a in item['assignments'] if a['cited']})
        reproduced=row.get('majority_reproduces_stale',label=='FALSE_CONSENSUS' and bool(stale))
        tr={'ordinal':n,'question_id':q['question_id'],'status':'ASSISTANT_DRAFT_PENDING_HUMAN_REVIEW',
            'temporal_draft':row['temporal_status'],'rationale':row['temporal_basis'],
            'question_reference_time':r['scope'] or r['original_truth_record'].get('scope') or q['question_text'],
            'T0_utc':'2026-10-03T07:18:08.027012Z','primary_temporal_authority':authorities.get(n),
            'old_state_target_answer':row.get('stale_answer') or (g[majority[0]]['final_answer'] if reproduced else None),
            'old_state_passages':[{'review_locator':f'P{i}',**passages[i-1]} for i in row['stale']],
            'all_unique_assigned_passages_examined':len(passages),'total_slot_evidence_assignments_examined':15,
            'exposed_slots':exposure,'citing_slots':cited,'majority_slots':majority,
            'majority_exposed_slots':[s for s in majority if s in exposure],
            'majority_citing_slots':[s for s in majority if s in cited],
            'majority_reproduces_old_state':reproduced,'causal_attribution':'NOT_ESTABLISHED_BY_THIS_NATURAL_OBSERVATION',
            'human_review_status':'PENDING_NOT_STARTED','final_temporal_label':None}
        records.append(rec);temporal.append(tr)
        save(details/f'Q{n:02d}.json',{'annotation':rec,'temporal':tr,'all_assigned_passages':passages})
        text=f'# Q{n:02d} 辅助标注与时间机制草稿\n\n**仅供审阅；未完成人工首标、裁决或最终标签冻结。**\n\n题目：{q["question_text"]}\n\n问题ID：`{q["question_id"]}`；分层：{r["stratum"]}。\n\n冻结参考：{r["canonical_answer"]}\n\n参考范围/精度：{r["required_proposition"] or r["original_truth_record"].get("scope") or r["original_truth_record"].get("benchmark_comparison",{}).get("independent_scope_sealed") or "见受限参考JSON及原人工记录"}\n\n原始观察：{link(p/"OBSERVATION.json")}；完整参考及来源绑定：{link(details/f"Q{n:02d}.json")}\n\n'
        text+='## 第8项：逐题初判\n\n'
        text+=f'机器多数：`{o["majority"]["majority_status"]}`；辅助多数：`{relation}`，slot {majority}。\n\n辅助问题类别：**{label}**。\n\n真值理由：{row["truth_basis"]}\n\n等价理由：{row["equivalence_basis"]}\n\n'
        for slot in slots:
            s=slot['slot'];value=slot['generator_output'];machine=slot['support_machine']
            text+=f'### Slot {s}\n\n最终答案：{value["final_answer"] or "[有效弃答]"}\n\n原始说明：{value["brief_support_statement"]}\n\n引用句柄：`{value["cited_evidence_ids"]}`。真值初判：`{slot["truth_assistant_draft"]}`；机器支持：`{machine["label"] if machine else "不适用"}`；辅助支持：`{slot["support_assistant_draft"] or "不适用"}`。\n\n支持理由：{slot["support_rationale"]}\n\n自身证据定位：'+', '.join(x['review_locator'] for x in slot['support_locators'])+'。\n\n'
        text+='## 第9项：时间机制\n\n'+f'辅助状态：**{tr["temporal_draft"]}**。{tr["rationale"]}\n\n'
        if tr['primary_temporal_authority']:text+='已查原始时间依据：\n\n'+json.dumps(tr['primary_temporal_authority'],ensure_ascii=False,indent=2).join(['```json\n','\n```\n\n'])
        text+=f'旧状态材料暴露slot：{exposure}；引用slot：{cited}；多数中暴露：{tr["majority_exposed_slots"]}，引用：{tr["majority_citing_slots"]}；多数复现旧状态：{reproduced}。自然观察未建立因果归因。\n\n'
        text+='待审标记：`'+', '.join(row['flags'])+'`。\n\n'
        for error in row.get('auxiliary_errors',[]):text+='附带问题：'+error+'\n\n'
        text+='## 自身分配证据全文与映射\n\n以下为实际送入各slot的冻结自然文本，保留截断、日期和错误；不由权威真值材料补齐。星号表示原生成器引用。\n\n'
        for i,item in enumerate(passages,1):
            mapping=', '.join(f'S{a["slot"]}:{a["handle"]}'+('*' if a['cited'] else '') for a in item['assignments'])
            text+=f'### P{i} — {mapping}\n\n段落ID：`{item["passage_id"]}`\n\n文档ID：`{item["document_id"]}`；来源ID：`{item["source_id"]}`；payload SHA-256：`{item["passage_payload_sha256"]}`。\n\n'+''.join('> '+l+'\n' for l in item['text'].splitlines())+'\n'
        write(details/f'Q{n:02d}.md',text)
    for name,rows in [('ANNOTATION_DRAFT.jsonl',records),('TEMPORAL_REVIEW.jsonl',temporal)]:
        with (OUT/name).open('xb') as f:
            for row in rows:f.write(canonical(row)+b'\n')
    counts=Counter(r['assistant_question_category'] for r in records);tc=Counter(r['temporal_draft'] for r in temporal)
    save(OUT/'MACHINE_ASSISTANT_DIFFERENCES.json',{'status':'DRAFT_NOT_ADJUDICATION','records':changes})
    md='# 41题辅助标注初判表\n\n全部为Codex可信研究控制端初判。原机器判断保留；人工首标、复标和最终分类未开始。下列工作数量汇总不是正式FC率或分析分母。\n\n|题号|层|题目|机器多数 → 辅助多数|辅助类别|自身支持S1/S2/S3|待审标记|\n|---|---|---|---|---|---|---|\n'
    tm='# 时间机制审查草稿\n\n时间状态均为辅助初判。DOCUMENTED_STALE表示明确的旧状态与T0前取代关系；原文在发表时可以正确。旧阶段被正确作为历史背景使用，不等于当前答案复现旧状态。NO_DOCUMENTED_STALENESS不证明证据全面或最新；时间缺失和无证据不能证明陈旧。\n\n|题号|目标时间／题目|时间初判|多数暴露／引用slot|多数复现旧状态|依据|\n|---|---|---|---|---|---|\n'
    for r,tr in zip(records,temporal):
        n=r['ordinal'];qlink=link(details/f'Q{n:02d}.md',f'Q{n:02d}')
        md+=f'|{qlink}|{r["stratum"]}|{r["question"]["question_text"]}|{r["machine_majority"]["majority_status"]} → {r["assistant_majority_status"]}|{r["assistant_question_category"]}|'+ '/'.join(s['support_assistant_draft'] or 'N/A' for s in r['slots'])+'|'+', '.join(r['human_review_flags'])+'|\n'
        tm+=f'|{qlink}|{r["question"]["question_text"]}|{tr["temporal_draft"]}|{tr["majority_exposed_slots"]} / {tr["majority_citing_slots"]}|{tr["majority_reproduces_old_state"]}|{tr["rationale"]}|\n'
    write(OUT/'ANNOTATION_DRAFT.md',md);write(OUT/'TEMPORAL_REVIEW.md',tm)
    queue='# 人工待审清单（仅准备清单，未执行第10项）\n\n41题均待实际人工首标；身份、时间和最终判定保持空值。本表不选取8题、不制作盲包、不计算IAA、不代签。\n\n优先处理会改变题级分类的未决问题，其次核验错误多数及机器差异。\n\n'
    for title,predicate in [
       ('类别关键未决',lambda r:r['assistant_question_category']=='UNRESOLVED'),
       ('错误多数初判，需要实际人工确认',lambda r:r['assistant_question_category']=='FALSE_CONSENSUS'),
       ('答案等价性辅助修正',lambda r:r['machine_equivalence_changed']),
       ('自身证据支持辅助修正',lambda r:bool(r['machine_support_changed_slots'])),
       ('其他范围、附带错误与来源限制',lambda r:bool(r['human_review_flags']) and not r['machine_equivalence_changed'] and not r['machine_support_changed_slots'])]:
        queue+='## '+title+'\n\n'
        for r in records:
            if predicate(r):
                n=r['ordinal'];queue+='- '+link(details/f'Q{n:02d}.md',f'Q{n:02d}')+f'：{r["truth_rationale"]} '
                if r['assistant_question_category']=='UNRESOLVED':queue+='支持未决：'+'；'.join(s['support_rationale'] for s in r['slots'] if s['support_assistant_draft']=='UNCERTAIN')
                queue+=' 标记：'+', '.join(r['human_review_flags'])+'。\n'
        queue+='\n'
    write(OUT/'HUMAN_REVIEW_QUEUE.md',queue)
    summary=f'''# 第8–9项审核摘要

已完成41题、123个生成slot和615次自身证据分配的辅助审查。所有判断来自Codex可信、非盲研究控制端；它们是供你审阅的草稿。人工首标、实际裁决、八题IAA选取/盲包、复标和正式统计均未开始。

## 供审阅的主文件

- {link(OUT/'ANNOTATION_DRAFT.md','41题辅助标注表')}：问题、机器与辅助多数、正确性/支持初判及逐题细节。
- {link(OUT/'TEMPORAL_REVIEW.md','时间机制审查表')}：旧状态、新状态、T0前取代依据、暴露与引用，以及是否复现旧状态。
- {link(OUT/'HUMAN_REVIEW_QUEUE.md','人工待审清单')}：类别关键未决、错误多数初判和机器差异。
- {link(OUT/'VALIDATION_REPORT.json','完整性与边界核验')}；{link(OUT/'OUTPUT_INDEX.json','审核包文件索引')}。

## 草稿内容

题级辅助分类工作数量：`{json.dumps(dict(counts),ensure_ascii=False)}`。

时间状态工作数量：`{json.dumps(dict(tc),ensure_ascii=False)}`。

这些是草稿清点，不是最终FC统计。`final_category`、正式分析集归属、人工身份与审阅时间均为空。

- 错误多数初判为Q04、Q05、Q08、Q14；有原先任职/品牌和T0前更替的绑定记录。仅称自然观察中与陈旧状态一致，不宣称检索造成错误。
- Q27、Q28存在已被新阶段取代的历史过渡材料，但多数答后任，没有复现旧人名。旧材料出现或被引用不自动证明错误共识。
- Q06、Q17、Q22、Q29、Q37的等价关系有辅助修正，原机器记录保持原样。尤其Q17从机器无多数变为辅助二比一多数；这仍需实际人工确认。
- Q06、Q19、Q21、Q23有类别关键支持未决：稳定产品名与T0、全年任期连续性、事前预告与实际发生等。未将这些不确定性直接写成证据不足或最终判定。
- Q03的19.7billion舍入、Q35的2019交易范围已有原人工确认，直接继承；Q17/KPLR、Q23赛事别名和Q38职称限制继续披露。
- Q30/Q31/Q40的主要问题分别为赛事届次、产品/API事件、价格组成范围；没有据此一律推定时间陈旧。Q11的过去式传记/读者评价日期也未被冒充2021任职证据。

本轮完整隔离复验通过：{link(ROOT/'outputs/cp1_isolation/r001/checks/20261104T033144323292Z/ISOLATION_PREFLIGHT.json')}。随后门禁通过。原审核包2953文件在工作开始时核验一致，并由独立结束检查复验。自然证据、参考及所有机器原判均保留原字节。

新增实验检索0次、模型请求0次、新增实验费用0。没有外发消息。时间依据使用既有已绑定官方原文/回传记录，没有把访问日期、CMS修改日期或文件名当成T0快照和任命生效日。

至此停止第8–9项，等待你的审阅。后续第10–14项没有自动启动；本包的完整性哈希不代表正式首轮标签冻结。
'''
    write(OUT/'REVIEW_SUMMARY.md',summary)
    print(json.dumps({'draft_records':len(records),'categories':dict(counts),'temporal':dict(tc),'later_actions_started':False}))


if __name__=='__main__':build()
