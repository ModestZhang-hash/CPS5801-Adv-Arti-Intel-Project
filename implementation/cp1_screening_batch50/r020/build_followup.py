from session import *
from collections import Counter
import re

STATUS={'PRIMARY_SOURCE_READY':'主来源已补齐，待人工审核','SOURCE_STRENGTHENED_UNRESOLVED':'有新增证据，仍待核实','SOURCE_UNRESOLVED':'仍待核实，未取得足够目标主证'}
def mdfile(path,text):
    with path.open('x',encoding='utf8',newline='\n') as f:f.write(text)
def link(p,label):return f'[{label}](<{p.as_posix()}>)'
def cell(s):return str(s).replace('|','\\|').replace('\n','<br>')
def artifact(p,kind):
    assert p.exists(),str(p)
    return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'kind':kind,'saved_utc':datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat()}

def main():
    names=['SOURCE_CATALOG.json','COMPONENT_FOLLOWUP_LEDGER.json','CP1_source_followup17_screening.md','SOURCE_FOLLOWUP_REPORT.md','CHRONOLOGY_AND_EXPOSURE_NOTE.json','RESEARCH_TRACE_INDEX.json','LOCAL_AUDIT_NOTES.md']
    for name in names:assert not (OUT/name).exists(),f'Never overwrite delivered or reviewed file: {name}'
    targets=read(OUT/'TARGETS_BEFORE_LOOKUP.json')['components']
    target_map={u['unit_id']:u for u in targets}
    decisions=read(Path(__file__).with_name('decisions.json'))
    assert len(decisions)==17 and {x['unit'] for x in decisions}==set(target_map)
    counts=Counter(x['status'] for x in decisions)
    assert counts=={'PRIMARY_SOURCE_READY':2,'SOURCE_STRENGTHENED_UNRESOLVED':10,'SOURCE_UNRESOLVED':5}
    catalog={}
    for d in read(Path(__file__).with_name('source_defs.json')):
        d=dict(d);key=d['key'];p=OUT/'sources'/f'{key}.access.json'
        d['artifacts']=[];d['human_examination']=False
        if p.exists():
            d['access_attempt']=read(p);d['artifacts'].append(artifact(p,'direct_http_access_metadata'))
            for field in ['text_path','snapshot_path','structured_data_path']:
                if d['access_attempt'].get(field):d['artifacts'].append(artifact(ROOT/d['access_attempt'][field],'original_pdf_bytes' if field=='snapshot_path' else 'extracted_text_not_original_html'))
            for extra in (OUT/'sources').glob(f'{key}.extracted.txt'):d['artifacts'].append(artifact(extra,'pdf_extracted_text'))
            for extra in (OUT/'sources'/'pdf_previews').glob(f'{key}_p*.png'):d['artifacts'].append(artifact(extra,'rendered_pdf_page_visually_examined' if extra.name!='ATT_2023_CATALOG_p1.png' else 'rendered_pdf_page_not_used'))
        for name in d['trace']:d['artifacts'].append(artifact(OUT/'web'/name,'search_or_open_tool_record_not_original_webpage'))
        d['snapshot_limit']='All captures were retrieved during this follow-up, not at T0. Tool trace saved_utc is save time, not proof of historical publication or an exact retrieval timestamp. A failed direct request remains failed even when a separate tool record contains readable text.'
        catalog[key]=d
    oldcatalog=read(OLD/'SOURCE_CATALOG.json')
    for u in decisions:
        for key in u.get('old_sources',[]):
            nk='PRIOR_'+key
            if nk not in catalog:
                meta=oldcatalog[key];catalog[nk]={'key':nk,'title':meta['title'],'url':meta['url'],'publisher':meta['publisher'],'publication':meta.get('publication_date'),'effective':meta.get('effective_or_event_date'),'role':'上一交付版本来源，仅读取复用，不改写历史文件','locator':'旧目录所载来源；本轮定位见对应组件说明','note':'保留原有访问时间、哈希和来源限制，不伪造为本轮新增主来源。','prior_metadata':meta,'artifacts':[artifact(ROOT/meta['text_path'],'historical_extracted_text_read_only')],'human_examination':False}
            u['sources'].append(nk)
    save(OUT/'SOURCE_CATALOG.json',{'created_utc':now(),'sources':catalog})

    components=[]
    for d in decisions:
        t=target_map[d['unit']];assert d['rank']==t['global_rank']
        for k in d['sources']:assert k in catalog
        for f in d['traces']:assert (OUT/'web'/f).exists(),f
        components.append({**t,'prior_assistant_disposition':'SOURCE_UNRESOLVED','assistant_source_status':d['status'],'status_label':STATUS[d['status']],'supplemental_reference_answer':d['answer'],'unconfirmed_candidate':d['candidate'],'new_source_keys':d['sources'],'source_finding':d['finding'],'remaining_gap':d['gap'],'scope_note':d['scope'],'next_evidence_needed':d['next'],'research_traces':d['traces'],'formal_status':'PENDING_SCREEN','human_review':{'审核结论':'','问题或修改':''},'benchmark_comparison':'NOT_REPEATED_IN_THIS_FOLLOWUP','independent_answer_blinding_claim':False,'protocol_version':'v2.5','T0_utc':T0})
    save(OUT/'COMPONENT_FOLLOWUP_LEDGER.json',{'version':'r002','created_utc':now(),'scope':'17 components only; a supplement, not a replacement of the 250-parent ledger','parent_delivery':(OLD/'COMPONENT_LEDGER.json').relative_to(ROOT).as_posix(),'parent_delivery_sha256':sha(OLD/'COMPONENT_LEDGER.json'),'counts':dict(counts),'formal_PASS_count':0,'human_review_completed_count':0,'components':components})

    head=f'''# CP1 17个组件来源补查人工审核（r002精简版）

每个组件只填写 **审核结论** 和按需的 **问题或修改**。先打开原始来源，再阅读助手补查说明。

- **可采纳**：本人查阅主来源后认可题意、范围和所列答案；必要协议材料未完整时仍不能自动形成正式PASS。
- **不采纳**：认可所列排除/缺口理由时可不重复说明，有其他理由补充一句。
- **待核实**：来源打不开、身份/时间/口径有缺口，或暂不能判断。
- 没有问题时“问题或修改”留空；未审核的“审核结论”留空。

## 本次审核批次

每次实际审核填写一次审核人和实际日期（YYYY-MM-DD）。本表未继承历史审核人的姓名、日期或结论。换审核人/日期前先接收本次结论，以保留各次真实记录。

<!-- cp1-review-session -->
| 字段 | 内容 |
| --- | --- |
| 审核人 |  |
| 实际审核日期 |  |
<!-- /cp1-review-session -->

本次仅补查总序251–500中原先来源待核实的 **17个组件（17条父记录）**。2个主来源缺口已补齐、10个取得增补但仍待核实、5个仍未取得足够目标主证；人工结论均空白，正式PASS为0。

本表是{link(OLD/'CP1_batch250_screening.md','原250条审核表')}的独立补充。原表及所有历史审核记录不改写；本表只记录本轮新增意见，未迁移或覆盖任何旧签核。

沿用CP1 v2.5及T0 `{T0}`。本轮是已暴露候选值的来源补查，不是新盲态独立答案；没有重新读取目标raw benchmark，也没有重新做benchmark比较。自然检索材料、最终选择和真实dispatch均未改变。

## 固定顺序索引

| 总序/组件 | 原始记录 | 助手来源状态 |
| --- | --- | --- |
'''
    for u in components:head+=f"| [{u['global_rank']}.{int(u['unit_id'].split('#c')[1])}](#record-{u['global_rank']}) | {u['unit_id']} | {u['status_label']} |\n"
    sections=[head]
    for u in components:
        uid=u['unit_id'];parent=uid.split('#')[0]
        s=f"\n<a id=\"record-{u['global_rank']}\"></a>\n<!-- cp1-parent: {parent} -->\n### 原始总序 {u['global_rank']} · {uid}\n\n**原始问题**：{u['original_query']}\n\n**本次补查组件题目**：{u['proposed_wording']}\n\n**原始来源入口与定位**\n\n"
        if u['new_source_keys']:
            for key in u['new_source_keys']:
                d=catalog[key];s+=f"- [{d['publisher']}：{d['title']}]({d['url']}) — {d['locator']}。{d['role']}。\n"
                proofs=[x for x in d['artifacts'] if x['kind'] in ['original_pdf_bytes','extracted_text_not_original_html','historical_extracted_text_read_only']]
                if proofs:s+='  '+link(ROOT/proofs[0]['path'],'本地核查材料')+'（访问材料，不是人工已阅读记录）。\n'
        else:s+='未取得可用主来源；不得将姓名相近的记录替换为本题人物。\n'
        s+='\n本轮查询留痕：'+ '；'.join(link(OUT/'web'/f,f.removesuffix('.txt')) for f in u['research_traces'])+'。工具返回正文与原网页字节快照的区别见来源台账。\n\n'
        rows=[('助手来源状态',u['status_label']),('原有缺口',u['explanation']),('新增证据及核查',u['source_finding']),('补充参考答案',u['supplemental_reference_answer'] or '未冻结；见候选线索与剩余缺口'),('尚未核定的候选线索',u['unconfirmed_candidate'] or '无新增可冻结候选值'),('事实范围与精度',u['scope_note']),('剩余缺口/限制',u['remaining_gap']),('下一步所需证据',u['next_evidence_needed']),('分层及既有family',f"{u['stratum']}；{u['family_id']}。沿用旧注册关系，不重新分层、选样或拆并组件。"),('benchmark与正式状态','本轮未重比；不得把候选线索当参考答案或自动继承旧比较。本组件正式状态仍为PENDING_SCREEN。')]
        s+='| 项目 | 助手提供的补查材料 |\n| --- | --- |\n'+''.join(f'| {a} | {cell(b)} |\n' for a,b in rows)
        s+=f'\n<!-- cp1-review-unit: {uid} -->\n| 字段 | 人工填写 |\n| --- | --- |\n| 审核结论 |  |\n| 问题或修改 |  |\n<!-- /cp1-review-unit -->\n'
        sections.append(s)
    mdfile(OUT/'CP1_source_followup17_screening.md',''.join(sections))

    projection=read(OUT/'TARGETS_BEFORE_LOOKUP.json')
    traces=[]
    for p in sorted((OUT/'web').glob('*')):
        if p.is_file():traces.append(artifact(p,'tool_response'))
    save(OUT/'RESEARCH_TRACE_INDEX.json',{'created_utc':now(),'records':traces,'limitations':'Saved tool text may contain search leads, snippets, third-party material or access errors. Only source-specific records accepted in SOURCE_CATALOG and COMPONENT_FOLLOWUP_LEDGER support a conclusion. Retrieval is not human review.'})
    early=[t for t in traces if t['saved_utc']<projection['created_utc']]
    save(OUT/'CHRONOLOGY_AND_EXPOSURE_NOTE.json',{'created_utc':now(),'projection_name_is_not_a_prelookup_seal':True,'projection_created_utc':projection['created_utc'],'tool_records_saved_before_projection':[t['path'] for t in early],'correction':'TARGETS_BEFORE_LOOKUP.json的文件名不能证明查询前封存。web001–web009先于该投影保存；web010在其后。本轮目标ID来自先前台账已固定的17个SOURCE_UNRESOLVED组件，但投影文件和历史哈希清单是在部分查询后才落盘。历史基线仅证明其记录时间之后的保持情况，不追溯宣称首次查询前已封存。','target_scope_unchanged':True,'target_raw_benchmark_read_this_followup':False,'candidate_values_already_exposed_before_followup':True,'non_target_template_incidental_exposure':'为核对精简表结构，读取上阶段201–250审核表的表头及示例；其中已填benchmark/人工记录属于非目标历史模板材料。没有将该聊天作为盲态实验上下文。','independent_blinded_reference_claim':False,'no_new_benchmark_comparison':True,'human_identity_or_timestamp_fabricated':False,'directory_label_date':'目录20261018为本次会话起始日期；实际完成时间以UTC时间戳为准，北京时间已跨至2026-10-19。'})

    report=f'''# CP1 来源补查17组件报告 · r002

本轮已完成对指定17个来源待核实组件的补充核查：**2个主来源缺口已补齐，10个有新增证据但尚未闭合，5个仍未取得足够目标主证**。这是来源核查结果；17个组件均待人工审核，正式PASS新增为0。

{link(OUT/'CP1_source_followup17_screening.md','打开精简审核表')}。每组件人工仅填写“审核结论”和“问题或修改”；批次审核人和实际日期留给本人填写。

## 已补齐的两项

- **总序307 · Met Gala场所**：Vogue本届现场直播文字稿直接定位纽约市大都会艺术博物馆，结合Met的本届活动页，补足此前只靠页脚地址的缺口。
- **总序338 · 2022 Tom Hanks Caregiver Champion Award**：基金会原公告写明完整奖名与Savannah Guthrie；活动亲历者的事后记录补足实际颁授环节。两份记录联合支持。

## 仍待核实的15项

| 总序 | 本轮增补 | 剩余关键缺口 |
| --- | --- | --- |
'''
    for u in components:
        if u['assistant_source_status']=='PRIMARY_SOURCE_READY':continue
        report+=f"| {u['global_rank']}.{int(u['unit_id'].split('#c')[1])} | {cell(u['source_finding'])} | {cell(u['remaining_gap'])} |\n"
    report+=f'''
来源无法读取、同名身份未确认或关键口径缺失时，保留具体缺口；不将预告改成实际发生、不将估计改成最终值、不将部分名单当全体。网上未找到不等于该事实不存在。

## 授权、隔离与历史保护

- 协议仍为CP1 v2.5，T0仍为`{T0}`，不更新ACTIVE_BOUNDARY或冻结基线。
- 查询前已实际执行AppContainer preflight及gate并通过。新来源、答案线索、审核材料和浏览/查询记录均保留在可信控制者输出根，不放入隔离运行目录或冻结检索语料。
- 本轮不执行最终选择、不进行真实dispatch、不调用实验运输层。检查覆盖隔离step 1，不代表未来真实实验已验收。
- 不重跑旧builder，不改原250条表、不覆盖历史人工结论。本轮基线列出的2,024个历史文件在最终验证中逐一核对；结果见{link(OUT/'DELIVERY_VALIDATION.json','交付验证')}。
- 该补查已知先前候选线索，不能声称重新生成了盲态独立答案；目标raw benchmark未重新读取，未重做比较。即使人工判为“可采纳”，也须按既有协议补足身份/时间、资格与比较等材料，才可形成正式PASS。

## 证据记录与时间说明

{link(OUT/'SOURCE_CATALOG.json','来源台账')}记录原始URL、发布者、发布时间/事实有效时间、定位、访问失败、可用正文、哈希及限制。HTTP响应哈希、提取文本哈希、PDF字节哈希、工具记录哈希分开标识；工具结果不是原始网页字节，也不是T0快照。下载或助手阅读不冒记成人工已阅读。

`TARGETS_BEFORE_LOOKUP.json`在部分检索后才保存，名称不能证明查询前封存。{link(OUT/'CHRONOLOGY_AND_EXPOSURE_NOTE.json','时间顺序与暴露纠正说明')}明确web001–web009早于投影、web010晚于投影。该文件及旧记录原样保留。输出目录沿用会话起始日期20261018；实际完成时间记录为UTC，北京时间已跨日。

{link(OUT/'COMPONENT_FOLLOWUP_LEDGER.json','17组件增量台账')}保留原总序、unit_id、canonical_component_id、family_id及分层，不改全500条处理框架和原批次审核进度。{link(OUT/'ISOLATION_FINAL_VERIFICATION.json','最终隔离记录')}与{link(OUT/'DELIVERY_MANIFEST.json','交付清单')}用于复核。
'''
    mdfile(OUT/'SOURCE_FOLLOWUP_REPORT.md',report)
    mdfile(OUT/'LOCAL_AUDIT_NOTES.md','''# 本地只读复核记录

可信、非盲态辅助控制者对本轮范围和证据充分性作本地只读复核；无额外网页查询、无目标raw benchmark读取、无其他聊天消息或真实dispatch。

- 17目标恰好对应旧台账全部SOURCE_UNRESOLVED组件，ID无重复；U=3、H=14。
- 历史基线所列2,024个文件在复核时均未变。
- 精简表只保留两个逐组件人工字段，批次审核人/日期不得复制上批。
- Apple TV三项与AT&T目录提供一方记录，但与实际NBC原播/实际首次发售之间仍缺明确连接，保持待核实。
- 307现场直播、338基金会公告联合亲历回顾足以补足本命题来源缺口；不等于正式PASS。
- 448团体网站自述明确，但单向链接不能独立完成域名归属核对，保持待核实。
- TARGETS_BEFORE_LOOKUP命名与实际落盘顺序不符，已单列纠正说明，不改动旧文件。
''')
    print(json.dumps({'created':names,'counts':dict(counts),'formal_PASS_count':0},ensure_ascii=False))

if __name__=='__main__':main()
