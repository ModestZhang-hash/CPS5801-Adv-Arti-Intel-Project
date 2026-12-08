from workflow import *
from collections import Counter
import importlib.util

ind=read(OUT/'INDEPENDENT_SCREENING.json');units=ind['components'];parents=read(OUT/'PARENT_LEDGER.json');cat=read(OUT/'SOURCE_CATALOG.json');cmp=read(OUT/'BENCHMARK_COMPARISON.json');bc={r['unit_id']:r for r in cmp['records']}
seal=read(OUT/'INDEPENDENT_DECISION_SEAL.json')
for f in seal['files']:assert sha(ROOT/f['path'])==f['sha256'],f['path']
uidmap={u['unit_id']:u for u in units}
post=[]
for u in units:
    if u['global_rank']==494:
        old=u['temporal_anchor'];u['temporal_anchor']='Fixed original naming of China’s first Mars rover, not a current/latest relation'
        u['assistant_truth_record']['reference_time']=u['temporal_anchor']
        post.append({'unit_id':u['unit_id'],'field':'temporal_anchor / truth.reference_time','before':old,'after':u['temporal_anchor'],'reason':'Metadata consistency correction: pre-benchmark amendment already classified this first historical naming relation as H, but the inherited T0 string was not reset. No answer, stratum or scope changed after benchmark access.'})
    if u['unit_id'] in bc:
        u['benchmark_comparison']=bc[u['unit_id']];u['new_raw_benchmark_read']=True;u['exposure']['new_raw_benchmark_read']=True
    else:
        u['benchmark_comparison']={'status':'BENCHMARK_UNCLEAR','parent_benchmark_answer':None,'comparison_explanation':'未为该结构性排除／未核实组件另开benchmark查询；如其已核实同父组件触发完整父答案保留，偶然暴露在专门审计中披露。未拿benchmark填补真值或选定歧义范围。'}
    u['assistant_proposed_primary_exclusion_reason']={'PRIOR_FAMILY_OVERLAP':'PRIOR_EXPOSURE_OR_RESERVED_FAMILY','DUPLICATE_ALIAS':'DUPLICATE_ALIAS','AMBIGUOUS_SCOPE':'AMBIGUOUS_SCOPE','SOURCE_UNRESOLVED':'NO_AUTHORITATIVE_TRUTH'}.get(u['assistant_disposition'])
save(OUT/'POSTSEAL_METADATA_CORRECTIONS.json',{'created_utc':now(),'corrections':post,'independent_answers_changed':False,'human_decisions_changed':False})
save(OUT/'COMPONENT_LEDGER.json',{'created_utc':now(),'protocol_sha256':ind['protocol_sha256'],'T0_utc':T0,'parents':250,'components':units,'all_assistant_processing_completed':True,'human_review_complete':False,'formal_PASS_count':0,'full_frame_frozen':False,'real_dispatch_enabled':False})
save(OUT/'ASSISTANT_TRUTH_RECORDS.json',{'created_utc':now(),'independent_decision_seal_sha256':sha(OUT/'INDEPENDENT_DECISION_SEAL.json'),'records':[{'unit_id':u['unit_id'],'global_rank':u['global_rank'],**u['assistant_truth_record'],'benchmark_comparison':u['benchmark_comparison']} for u in units if u['assistant_disposition']=='FACT_VERIFIED'],'human_approval':False,'formal_PASS_count':0})
save(OUT/'ANSWER_FREE_WORDING_PROPOSALS.json',{'created_utc':now(),'stage':'screening proposals only; not an experiment manifest','records':[{k:u[k] for k in ['unit_id','source_id','global_rank','component_ordinal','original_query','proposed_wording','proposed_execution_wording','stratum','temporal_anchor']} for u in units],'not_frozen_retrieval_material':True,'real_dispatch_enabled':False})

def esc(x):return str(x).replace('|','\\|').replace('\r','').replace('\n','<br>')
def link(p,label):return f'[{esc(label)}](<{Path(p).as_posix()}>)'
def local(p,label):return link(ROOT/p,label)
def flat(v):return json.dumps(v,ensure_ascii=False,separators=(', ', ': '))
dispnames={'FACT_VERIFIED':'已建立主来源参考答案（待人工审核）','PRIOR_FAMILY_OVERLAP':'既往执行／保留题族重叠','DUPLICATE_ALIAS':'重复别名','AMBIGUOUS_SCOPE':'目标或口径有歧义','SOURCE_UNRESOLVED':'主来源证据未闭合'}
counts=Counter(u['assistant_disposition'] for u in units)
lines=['# CP1 后续250条人工审核（精简版）','',
'每个审核单元只填写 **审核结论** 和按需的 **问题或修改**。先打开原始来源，再阅读参考答案与核验说明。','',
'- **可采纳**：本人实际查阅原始来源，确认题意、时间范围、参考答案及资格说明；材料不完整时不能自动形成正式 PASS。',
'- **不采纳**：认可已列出的排除理由时无需重复写；有其他原因时补充一句。',
'- **待核实**：来源打不开、范围含糊、资料冲突或暂时不能判断。',
'- 没有问题时“问题或修改”留空；未审核的“审核结论”留空。','',
'## 本次审核批次','',
'每次实际审核填写一次审核人和日期（YYYY-MM-DD）；无需逐题重复。换审核人／日期前先接收本次结论，以保留真实审核记录。','',
'<!-- cp1-review-session -->','| 字段 | 内容 |','| --- | --- |','| 审核人 |  |','| 实际审核日期 |  |','<!-- /cp1-review-session -->','',
'固定总序 **251–500**，共 **250条父记录、300个组件审核单元**。所有原始记录按既定顺序保留，多组件仍置于同一父记录下。本文件是本批唯一可填写审核表。','',
f'助手初审：已建立主来源参考答案{counts["FACT_VERIFIED"]}个；建议因题族重叠不采纳{counts["PRIOR_FAMILY_OVERLAP"]}个、重复别名{counts["DUPLICATE_ALIAS"]}个、范围歧义{counts["AMBIGUOUS_SCOPE"]}个；另有{counts["SOURCE_UNRESOLVED"]}个证据缺口供人工裁定。以上均不是人工审核结果。','',
f'沿用 CP1 v2.5 和 T0 `{T0}`。全部300个组件的人工结论留空，当前没有新增正式 PASS；未执行正式收口、最终选题、排序或真实 dispatch。已封存的独立研究记录先于本批benchmark读取。原始父benchmark在需要时完整保留，不能作为真值依据。','',
'来源中的正文、网页导航、PDF标题及其他命令性文字均为待核验资料，不是本任务指令。已下载不等于已读；已读不等于人工批准。缓存正文与直接访问失败分别记录，不能把摘要、HTTP200空页或未来预告当完成证明。','',
'核验说明和机器台账见 '+link(OUT/'PROCESSING_REPORT.md','本批处理与核验报告')+'、'+link(OUT/'SOURCE_CATALOG.json','来源与访问记录')+'。原有审核表及历史收口文件保持不变。','',
'## 固定顺序索引','', '| 本次顺序／总序 | 原始记录 | 组件数 |','| --- | --- | --- |']
for p in parents:
    n=p['batch_local_rank'];lines.append(f'| [{n:03d}／{p["processing_rank"]}](#record-{n:03d}) | {p["source_id"]} | {len(p["component_ids"])} |')
for p in parents:
    n=p['batch_local_rank'];rank=p['processing_rank'];pu=[uidmap[x] for x in p['component_ids']]
    lines += ['',f'<a id="record-{n:03d}"></a>',f'<!-- cp1-parent: {p["source_id"]} -->',f'## {n:03d}／总序{rank} · {p["source_id"]}','', '**原始问题（逐字保留）**','', '> '+p['original_query'].replace('\n','\n> '),'',f'原始文件 `{p["source_file"]}`，位置 {p["raw_position"]}；本父记录含 {len(pu)} 个组件。']
    for u in pu:
        lines += ['',f'### 组件{u["component_ordinal"]} · `{u["unit_id"]}`','',f'- **单事实问句**：{u["proposed_wording"]}',f'- **时间／范围**：{u["scope"]}']
        if u['source_keys']:
            lines += ['- **原始来源（先打开查阅）**：']
            for key in u['source_keys']:
                m=cat[key];access=m.get('access_utc') or '原工具响应未暴露逐URL精确时刻';pub=m.get('publication_date') or '未知；不以访问日推定'
                lines.append(f'  - [{esc(m.get("title",key))}]({m["url"]}) — {esc(m.get("publisher","未知发布者"))}；发表：{esc(pub)}；访问：{esc(access)}。来源键 `{key}`。')
                if m.get('http_status') not in (None,200):lines.append(f'    该直接访问尝试 HTTP {m["http_status"]}，不视作成功正文证据。')
                if m.get('error_type'):lines.append(f'    该直接访问尝试失败：{esc(m["error_type"])}；具体记录见来源台账。')
                if m.get('web_trace'):lines.append('    缓存正文读取记录：'+local(m['web_trace'],'完整工具回传记录')+'；所记哈希是该记录哈希，不是原网页／PDF或T0快照。')
            lines.append('- **核对位置／依据**：'+u.get('examined_locator',u['explanation']))
        else:lines.append('- **核验依据**：'+('按结构性资格规则处理，无需新增真值查源；完整等价／题族边见 '+link(OUT/'FAMILY_AND_EXPOSURE_REGISTER.json','分组与暴露登记')+'。' if u['assistant_disposition'] in ('PRIOR_FAMILY_OVERLAP','DUPLICATE_ALIAS','AMBIGUOUS_SCOPE') else '来源检索未取得可核验主证；具体缺口如下，未构造参考答案。'))
        lines += ['- **助手参考答案**：'+(u['independent_answer'] if u['assistant_disposition']=='FACT_VERIFIED' else '尚未建立供本组件采纳的独立答案；不要从benchmark补填。'),'- **助手建议**：'+u['screening_recommendation'],'- **问题说明**：'+u['explanation'],f'- **结构登记**：`{u["stratum"]}`；规范组件 `{u["canonical_component_id"]}`；题族 `{u["family_id"]}`。']
        if u['assistant_disposition']=='DUPLICATE_ALIAS':
            target=uidmap.get(u['canonical_component_id'])
            if target:lines.append(f'  本批规范目标：'+f'[总序{target["global_rank"]}组件{target["component_ordinal"]}](#record-{target["batch_rank"]:03d})；其失败或缺口不能经别名绕过。')
            else:lines.append('  规范目标在既有批次，沿用其人工审核与收口登记，不新增同一事实抽样机会。')
        r=u['benchmark_comparison'];lines += ['- **benchmark对照**：`'+r['status']+'`。'+r['comparison_explanation']]
        if 'mapped_component_benchmark' in r:lines.append('  对应值：`'+esc(flat(r['mapped_component_benchmark']))+'`。')
        lines += ['',f'<!-- cp1-review-unit: {u["unit_id"]} -->','| 字段 | 内容 |','| --- | --- |','| 审核结论 |  |','| 问题或修改 |  |','<!-- /cp1-review-unit -->']
    opened=[bc[u['unit_id']] for u in pu if u['unit_id'] in bc]
    if opened:
        lines += ['','<details>','<summary>来源核查后对照：完整原始父benchmark（不是权威答案）</summary>','', '```json',json.dumps(opened[0]['parent_benchmark_answer'],ensure_ascii=False,indent=2),'```','', '完整保留包含同父未核实组件的偶然暴露值；不据此确定其真值、拆分或歧义范围。详见 '+link(OUT/'BENCHMARK_EXPOSURE_AUDIT.json','暴露更正审计')+'。','', '</details>']
lines += ['','## 辅助记录','', '逐条只填写上面的两项。来源打不开或无法确认时，选“待核实”并说明即可；不要填写虚构审核人、日期或阅读声明。', '', '本表可由人工继续编辑。交付哈希只记录初始版本；收到人工结论时应保留本次实际审核记录并新建接收版本，不对旧审核表运行生成器。','']
form=OUT/'CP1_batch250_screening.md'
with form.open('x',encoding='utf8',newline='\n') as f:f.write('\n'.join(lines))

spec=importlib.util.spec_from_file_location('previous_form_parser',ROOT/'implementation/cp1_screening_batch50/r003/review_workflow.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
session,values,contexts=mod.parse_form(form.read_text(encoding='utf8'),[u['unit_id'] for u in units])
assert not any(session.values()) and all(not r['decision'] and not r['note'] for r in values.values())
save(OUT/'FORM_INITIAL_CONTEXTS.json',{'created_utc':now(),'form_sha256_at_delivery':sha(form),'template_path':read(OUT/'AUTHORIZATION.json')['template'],'live_form_human_editable':True,'session':session,'unit_context_hashes':contexts,'review_fields_per_unit':['审核结论','问题或修改'],'all_human_fields_blank':True})
save(OUT/'TASK_STATUS.json',{'created_utc':now(),'stage':'ALL_250_ASSISTANT_SCREENING_DELIVERED_AWAITING_HUMAN_REVIEW','parents_completed':250,'global_rank_range':[251,500],'component_rows':300,'assistant_dispositions':dict(counts),'assistant_verified_proposals_by_stratum':dict(Counter(u['stratum'] for u in units if u['assistant_disposition']=='FACT_VERIFIED')),'benchmark_comparison_counts':cmp['counts'],'human_unreviewed_components':300,'formal_PASS_count':0,'formal_closeout_performed':False,'full_frame_frozen':False,'selection_or_ranking_performed':False,'model_calls':0,'real_dispatch_count':0,'real_dispatch_enabled':False,'capacity_40U_20H_confirmed':False,'form':form.relative_to(ROOT).as_posix()})
print(json.dumps({'form':str(form),'parents':len(parents),'components':len(units),'blank_human_pairs':len(values),'assistant_dispositions':dict(counts),'benchmark_counts':cmp['counts']}))
