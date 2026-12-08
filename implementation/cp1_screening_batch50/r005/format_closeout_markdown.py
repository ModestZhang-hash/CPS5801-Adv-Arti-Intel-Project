"""Presentation-only Markdown export; no screening, source lookup or status writes."""
from __future__ import annotations
import datetime as dt
import hashlib
import html
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50'
OUT = BASE/'closeout_20261008_r001'
TARGET = OUT/'CLOSEOUT_RESULT.md'

def load(name):
    return json.loads((OUT/name).read_text(encoding='utf-8-sig'))

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def cell(value):
    return str(value).replace('|', '\\|').replace('\r\n','<br>').replace('\n','<br>')

def raw_value(value):
    return '`'+json.dumps(value,ensure_ascii=False)+'`'

def answer(value):
    return '；'.join(str(x) for x in value) if isinstance(value,list) else str(value)

def link(path,label):
    path=path if isinstance(path,Path) else ROOT/Path(path)
    return f'[{label}](<{path.resolve().as_posix()}>)'

DISPOSITION={'FACT_VERIFIED':'事实已核实；候选材料已补齐',
             'DUPLICATE_ALIAS':'重复别名；不新增独立候选',
             'EXCLUSION_DISPOSITION':'不采纳处理结论'}
REASONS={'AMBIGUOUS_SCOPE':'范围不明','PRIOR_EXPOSURE':'与既有实验／pilot事实或事件重叠',
         'RESERVED_FAMILY':'既有保留题family','DUPLICATE_ALIAS':'重复别名',
         'NO_AUTHORITATIVE_TRUTH':'未取得适用于原题的直接原始真值'}
COMPARISON={'BENCHMARK_MATCH':'匹配','BENCHMARK_STALE_OR_WRONG':'错误或不完整',
            'BENCHMARK_UNCLEAR':'含义或精度不明确'}
EXPLANATIONS={
 'rgb:en_refine:225#c001':'与rgb:en_int:63男子组件询问同一项2023年Patriot League男子长曲棍球冠军赛日期，保留为别名。',
 'rgb:en_refine:117#c001':'与rgb:en_int:33的美国2022年8月失业率组件重复；两份原题均未明确区分统计版本，不为避免重复而另加口径。',
 'rgb:en_refine:265#c001':'与rgb:en_int:84的Hasbro CEO组件为同一T0事实目标。规范组件仍需其适用时点证据，别名不增加候选。',
 'rgb:en_refine:25#c001':'与rgb:en_int:99的Jessie Diggins北京2022奥运会完整奖牌集合问题完全相同，规范组件为rgb:en_int:99#c001。',
 'rgb:en_refine:61#c001':'与rgb:en_int:23的2023年温网女单冠军组件重复。',
 'rgb:en_refine:140#c001':'与rgb:en_int:35的Susie Wallis演员—角色关系组件重复。',
 'rgb:en_refine:244#c001':'已保留NBC及其他原始来源访问尝试，但未取得直接确认所要求的首次实际播出日期的原始记录。加拿大计划播出安排及最终季公告不能证明NBC的实际首播，也不能恢复原题缺失的地区和渠道。',
 'rgb:en_refine:285#c001':'Katie Koch的任命及现任简介可核实，但原题“new CEO”所指任命事件未确定。改成T0时点现任CEO会改变原关系；现任页面也不是T0快照。',
 'rgb:en_int:74#c001':'已核实Bill Ready的2022年6月29日任命。原题“new CEO”没有明确指向该次变动，不能静默替换为T0时点任职状态。',
 'rgb:en_int:74#c002':'Twitter/X的组织身份和“新任CEO”所指变动未明确。Linda Yaccarino的辞职原始记录可查，但旧任命不能证明原题目标或T0任职；也不能从缺少资料推断职位空缺。',
 'rgb:en_refine:295#c001':'2026年Apple原始材料直接支持Apple Vision Pro名称，但仍未恢复原题所指头戴产品范围及其T0绑定。这是范围缺口，不表示已发现另一款Apple头戴产品。',
 'rgb:en_refine:238#c001':'保留初始12月22日计划档期与后来Part One提前至12月21日19:00 PST的安排（对应12月22日03:00 UTC）。12月26日“已上线”的报道不能证明准确首次上线时刻；原题指预告还是实际、影片剪辑版本及时区仍未恢复。',
 'rgb:en_refine:209#c001':'2026年第19季和宣布2027年播出的第20季均使用Evolution标题。名称相同不能确定原题“new season”所指季次及事件，也不能静默限定为2022年首播。',
}
BM_NOTES={
 'rgb:en_int:68#c002':'原值只有Matt Bettinelli-Olpin，遗漏署名共同导演Tyler Gillett；独立真值要求完整两人集合。',
 'rgb:en_int:16#c002':'原第二组件为Just Like That；2022年官方年度歌曲为Leave the Door Open。年份和真值未按benchmark改写。',
 'rgb:en_int:22#c001':'原问题顺序为男单、女单，原组件字段却将两名冠军对调。保留错误的原槽位，不静默重排。',
 'rgb:en_int:22#c002':'原问题顺序为男单、女单，原组件字段却将两名冠军对调。保留错误的原槽位，不静默重排。',
 'rgb:en_refine:1#c001':'原值medical可能是压缩的类型标签；独立支持的表述为medical drama及官方宽类Drama，不擅自扩展原benchmark。',
 'rgb:en_refine:76#c001':'原值48在题目语境中对应48MP主摄传感器，区别于默认12MP照片输出。',
}

def formal(unit):
    if unit['formal_status']=='PASS':return '`PASS`；已有真实人工来源确认'
    if unit['formal_status']=='EXCLUDED':return '`EXCLUDED`；继承原人工不采纳'
    if unit['assistant_disposition']=='FACT_VERIFIED':
        return '`PENDING_SCREEN`；候选材料齐备，尚缺明确人工来源查阅确认'
    return '`PENDING_SCREEN`；助手不采纳／别名处置已完成，待正式全框架裁决登记'

def next_step(unit):
    if unit['formal_status']=='PASS':return '无新增来源确认要求；已复用第26条的真实查阅陈述。'
    if unit['assistant_disposition']=='FACT_VERIFIED':
        suffix='；另需补最终采纳结论。' if unit['batch_rank'] in (6,35) else '。'
        return '补真实人工来源查阅确认、审核人及实际日期'+suffix
    if unit['formal_status']=='EXCLUDED':return '保留原不采纳结论，无新增真值查阅要求。'
    return '处置理由已记录，无继续指派给助手的查询；正式登记沿用原报告流程。'

def source_line(key,source,diagnostic=False):
    title=source.get('title') or key
    publisher=source.get('publisher')
    label=f'{publisher}：{title}' if publisher else title
    locator=source.get('examined_locator') or source.get('locator') or '详见既有访问记录'
    url=source.get('url') or source.get('requested_url')
    parts=[f'- [{label}]({url}) — {locator}。']
    if source.get('access_utc'):
        status='用于范围／处置核验，不作为已通过的独立参考答案' if diagnostic else '用于候选事实核验'
        parts.append(f'  访问：`{source["access_utc"]}`；{status}。')
    return '\n'.join(parts)

def build():
    names=['CLOSEOUT_REPORT.html','CLOSEOUT_STATE.json','UNIT_LEDGER.json','PARENT_LEDGER.json',
           'TRUTH_RECORDS.json','BENCHMARK_COMPARISONS.json','SOURCE_EVIDENCE_CATALOG.json',
           'PENDING_ADJUDICATIONS.json','FAMILY_AND_EXPOSURE_AUDIT.json','VERIFICATION.json',
           'HUMAN_SOURCE_CONFIRMATION.json','COMPONENT_REGISTRY_REVISION.json']
    inputs=[OUT/n for n in names]+[BASE/'CP1_batch50_screening.md']
    before={p:digest(p) for p in inputs}
    state=load('CLOSEOUT_STATE.json');units=load('UNIT_LEDGER.json');parents=load('PARENT_LEDGER.json')
    truths={r['unit_id']:r for r in load('TRUTH_RECORDS.json')}
    benchmarks={r['unit_id']:r for r in load('BENCHMARK_COMPARISONS.json')}
    sources=load('SOURCE_EVIDENCE_CATALOG.json');pending=load('PENDING_ADJUDICATIONS.json')
    verification=load('VERIFICATION.json')
    original=(BASE/'CP1_batch50_screening.md').read_text(encoding='utf-8')
    oldblocks={int(rank):text for rank,text in re.findall(r'### (\d{2})\. [^\n]+\n(.*?)(?=\n### \d{2}\. |\Z)',original,re.S)}
    lines=['# CP1 首批50条收尾报告（精简审核表排版）','',
      '本文件按原精简审核表的“原始记录—组件—字段表”结构整理。每条处理结论、原人工结论、来源、必要资格指标和benchmark比较均保留；多组件归在同一原始记录内。此次仅转换排版，未重新核验来源或改写正式资格状态。','',
      '## 批次与汇总指标','',
      '| 指标 | 收尾报告记录 |','| --- | --- |',
      f'| 原人工审核人／实际审核日期 | Joe／2026-10-04（沿用原记录，非本次排版日期） |',
      f'| 原始记录／历史审核单元 | {state["parents"]}条／{state["historical_review_units"]}个 |',
      f'| 结构修订后的组件／零组件记录 | {state["components"]}个／{state["zero_component_parents"]}条 |',
      '| 原人工结论 | 可采纳20；不采纳22；待核实17，均保留 |',
      '| 助手处理 | 事实已核实22；不采纳处置31；重复别名6，共59个单元 |',
      f'| 候选原始记录／候选组件／暂定family | {state["candidate_parent_count"]}条／{state["candidate_truth_units"]}个／{state["candidate_family_count_provisional"]}个 |',
      '| 候选分层 | U=1；H=21 |',
      '| benchmark比较（22个候选组件） | 匹配17；错误或不完整4；含义／精度不明确1 |',
      '| 正式状态 | PASS=1；继承人工不采纳=22；另15项助手不采纳处置待正式登记 |',
      '| 人工来源确认缺口 | 21个候选；其中第6、35条还需最终采纳结论 |',
      '| 助手未处理核实项 | 0 |',
      f'| 收尾记录时间（UTC） | `{state["created_utc"]}` |',
      f'| 收尾校验 | {verification["check_count"]}项通过；完整AppContainer预检及门禁通过 |',
      f'| 协议／T0 | v2.5／`{state["T0_utc"]}`，保持不变 |','',
      '**状态口径**：人工“可采纳”、助手“事实已核实”与正式`PASS`分别列示，沿用原HTML报告的判断，不在排版过程中自动互换。family为暂定分组，完整500条框架尚未冻结。U表示所请求的时点状态事实；H表示已定历史事件、原始硬件规格等固定事实。','',
      '**第20条修订**：原零组件判断已改为一个完整奖牌集合组件；但它与`rgb:en_int:99#c001`完全重复，保留为别名，不新增候选。当前为58个组件和1条零组件记录；原审核表57个组件、2条零组件记录的历史登记未被覆盖。','',
      '**17个待核实单元的处理**：第6、35条事实核实成功；第8、20、30、33条为重复别名；10项为范围不明；第25条未取得适用于原题的直接原始真值。最后7个待核实单元均已给出具体处理理由，不再留作助手循环查询。','',
      '**原始来源确认**：沿用报告中的协议§5口径，助手查证不冒充人工原始来源查阅；第26条已有审核人实际查阅任天堂英国页面的陈述。其余候选的具体确认字段见'+link(OUT/'HUMAN_SOURCE_CONFIRMATION.json','人工来源确认清单')+'。','',
      '## 固定顺序索引','',
      '| 顺序 | 原始记录 | 当前组件数 | 助手处理概况 |','| --- | --- | --- | --- |']
    for p in sorted(parents,key=lambda p:p['batch_rank']):
        us=[u for u in units if u['parent_id']==p['parent_id']]
        outcomes='；'.join(dict.fromkeys(DISPOSITION[u['assistant_disposition']] for u in us))
        lines.append(f'| [{p["batch_rank"]:02d}](#record-{p["batch_rank"]:02d}) | {p["parent_id"]} | {len(p["component_ids"])} | {outcomes} |')
    lines += ['','## 逐条收尾记录','']
    for p in sorted(parents,key=lambda p:p['batch_rank']):
        rank=p['batch_rank'];us=[u for u in units if u['parent_id']==p['parent_id']]
        lines += [f'<a id="record-{rank:02d}"></a>','',f'### {rank:02d}. {p["parent_id"]}','',f'**原始问题**：{p["original_query"]}','']
        for u in us:
            c=u['historical_proposed_component']
            if c:
                lines.append(f'**拟定审核题目（组件 {c["component_ordinal"]}）**：{c["proposed_wording"]}')
            else:lines.append('**拟定审核题目**：无独立组件；本记录仅保留零组件排除结论。')
        lines += ['','**原始来源入口与定位**','']
        keys=list(dict.fromkeys(k for u in us for k in truths.get(u['unit_id'],{}).get('source_keys',[])))
        for k in keys:lines.append(source_line(k,sources[k]))
        diagnostics=list(dict.fromkeys(k for u in us for k in u.get('diagnostic_evidence_keys',[]) if k not in keys))
        for k in diagnostics:
            s=pending['prior_evidence'].get(k)
            if s:lines.append(source_line(k,s,True))
        if not keys and not diagnostics:
            old=oldblocks.get(rank,'')
            region=re.search(r'\*\*原始来源入口与定位\*\*\s*(.*?)(?=\*\*简短核验说明)',old,re.S)
            existing=[line for line in (region.group(1).splitlines() if region else []) if line.strip().startswith('- [')]
            if existing:
                lines.extend(existing);lines += ['','以上仅保留原审核表中的来源入口，不新增“访问成功”或“真值已确认”的声明。']
            elif any(u['assistant_disposition']=='DUPLICATE_ALIAS' for u in us):
                lines.append('重复判断使用既有问题投影及组件对应关系；本别名不另行取真值，也不补造来源确认。')
            elif rank==36:lines.append('仅登记既有保留题身份；不查看或复制其答案与证据。')
            else:lines.append('原报告未列可直接使用的已确认原始来源；保留原不采纳／范围处理结论，不补造参考答案。')
        lines += ['','**简短核验说明（来源查阅之后阅读）**','']
        for u in us:
            uid=u['unit_id'];tr=truths.get(uid);c=u['historical_proposed_component']
            if tr:
                issue=c.get('issue_zh')
                if issue:lines.append(f'组件 {c["component_ordinal"]}：{issue}')
                if uid in BM_NOTES:lines.append(f'组件 {c["component_ordinal"]}的benchmark差异：{BM_NOTES[uid]}')
            else:lines.append(f'处理说明：{EXPLANATIONS.get(uid,u.get("explanation",""))}')
        if rank==20:
            lines.append('结构修订：完整且有明确边界的奖牌集合是单一事实请求，撤销原`MULTIPART_UNSPLITTABLE`零组件判断；没有只选某一枚奖牌。历史审核单元`rgb:en_refine:25#NO_COMPONENT`映射到当前组件`rgb:en_refine:25#c001`。')
        if any(u['parent_id'] in {b['parent_id'] for b in benchmarks.values()} for u in us):
            b=next(b for b in benchmarks.values() if b['parent_id']==p['parent_id'])
            lines += ['',f'**原始benchmark（父记录，按原值及数组顺序保留）**：{raw_value(b["benchmark_answer_original"])}。']
        lines.append('')
        for u in us:
            uid=u['unit_id'];tr=truths.get(uid);c=u['historical_proposed_component'];b=benchmarks.get(uid)
            lines += [f'<!-- closeout-unit: {uid} -->','',
                f'**组件 {c["component_ordinal"]}：{uid}**' if c else f'**零组件审核单元：{uid}**','']
            if tr:
                lines += [f'参考答案：{answer(tr["independent_answer"])}。',f'适用范围：{tr["scope"]}。',
                    f'答案类型／接受精度：{tr["answer_type"]}；{tr["aliases_and_precision"]}。',
                    '资格／证据记录：原子性、规范重复、范围冲突及不含答案的题目表述检查已完成；批次family与既有执行／保留暴露检查已记录，完整框架未冻结。来源快照或真实存档限制及相应哈希见证据目录。']
                lines.append(f'benchmark（单列）：{COMPARISON[b["comparison"]]}（`{b["comparison"]}`）；原组件值为{raw_value(b["benchmark_component_value_original"])}。')
                if uid in BM_NOTES:lines.append(f'比较说明：{BM_NOTES[uid]}')
                else:lines.append('比较说明：原值与已先行固定的独立真值在所列接受精度下匹配。')
            else:
                scope=c.get('reference_scope','原范围未确认') if c else '既有保留题身份，仅登记排除'
                lines += ['参考答案：本单元不作为已核实候选；不补造或复制新的独立参考答案。',
                    f'适用范围：{scope}。','benchmark（单列）：本单元未新增独立真值比较；重复或排除处理不依赖原benchmark答案。']
            lines += ['','| 字段 | 收尾记录 |','| --- | --- |',
                f'| 原人工审核结论 | {cell(u["human_review"]["human_decision"])} |',
                f'| 原问题或修改 | {cell(u["human_review"]["problem_or_change"]) or "（原表留空）"} |',
                f'| 助手处理结论 | {DISPOSITION[u["assistant_disposition"]]}（`{u["assistant_disposition"]}`） |',
                f'| 正式资格状态 | {formal(u)} |']
            if u.get('primary_reason'):
                r=u['primary_reason'];lines.append(f'| 主要处理理由 | {REASONS.get(r,r)}（`{r}`） |')
            if u.get('secondary_reasons'):
                lines.append('| 补充处理理由 | '+cell('；'.join(u['secondary_reasons']))+' |')
            lines += [f'| 规范组件 | `{u["canonical_component_id"]}` |' if u['canonical_component_id'] else '| 规范组件 | 不适用（零组件） |',
                f'| family（暂定） | `{u["family_id"]}`；完整框架未冻结 |' if u['family_id'] else '| family（暂定） | 未新增分组；按保留身份排除 |',
                f'| 分层 | `{tr["stratum"]}` |' if tr else '| 分层 | 不列入本次22个候选的U／H统计 |',
                f'| 后续事项 | {next_step(u)} |','']
        lines += ['---','']
    lines += ['## 核验与审计信息','',
      '独立真值和接受精度先固定，之后才读取原始benchmark；原始值及拆分组件映射保持不变。benchmark差异本身不决定采纳，也不用于偏好抽样。第32条原问题顺序为男单、女单，原字段颠倒的事实保留在对应组件中。','',
      '完整AppContainer预检和门禁已执行；原人工表及76份受保护文件的哈希保持不变。失败访问证据已保留；HTTP 200空页面未用于真值。web正文访问证明与原始页面快照分开登记。温网PDF复制限制及403页面存档限制均已记录，没有声称获得出版方复制许可。','',
      '此批资料保留于可信研究管理区。筛查过的题目、变体及关联family属于开发暴露；本聊天不能复用为盲实验Agent。材料没有加入冻结自然语料。未抽样、未排名、未冻结完整框架、未处理其余450条真值、未派发实验或调用模型。本次Markdown整理也未执行新增来源核验。','',
      '**完整记录入口**','']
    for name,label in [('CLOSEOUT_REPORT.html','原HTML收尾报告'),('CLOSEOUT_STATE.json','机器可读收尾状态'),
        ('UNIT_LEDGER.json','逐单元处理台账'),('PARENT_LEDGER.json','50条父记录与原始字节来源'),
        ('TRUTH_RECORDS.json','独立真值、精度及问题表述哈希'),('SOURCE_EVIDENCE_CATALOG.json','原始来源证据、快照限制及哈希'),
        ('BENCHMARK_COMPARISONS.json','原benchmark、组件映射及完整比较说明'),
        ('FAMILY_AND_EXPOSURE_AUDIT.json','family关系、规范别名及暴露检查'),
        ('COMPONENT_REGISTRY_REVISION.json','第20条结构修订记录'),('PENDING_ADJUDICATIONS.json','待核实单元的完整处理证据'),
        ('HUMAN_SOURCE_CONFIRMATION.json','具体人工来源确认清单'),('VERIFICATION.json','29项收尾校验')]:
        lines.append('- '+link(OUT/name,label))
    lines += ['- '+link(BASE/'CP1_batch50_screening.md','原精简人工审核表（未改写）'),'']
    text='\n'.join(lines)
    checks={
        'all_50_original_records':len(re.findall(r'^### \d{2}\. rgb:',text,re.M))==50,
        'all_59_review_units':len(re.findall(r'^<!-- closeout-unit:',text,re.M))==59,
        'correct_58_components_and_one_zero':sum(not u['zero_component'] for u in units)==58 and sum(u['zero_component'] for u in units)==1,
        'all_original_question_strings_preserved':all(p['original_query'] in text for p in parents),
        'all_human_labels_preserved':Counter(u['human_review']['human_decision'] for u in units)==state['human_original_decision_counts'],
        'all_22_independent_answers_and_precisions_preserved':all(answer(t['independent_answer']) in text and t['aliases_and_precision'] in text for t in truths.values()),
        'all_22_benchmark_component_values_preserved':all(raw_value(b['benchmark_component_value_original']) in text for b in benchmarks.values()),
        'formal_PASS_and_pending_counts_unchanged':sum(u['formal_status']=='PASS' for u in units)==state['formal_PASS_components']==1 and sum(u['assistant_disposition']=='FACT_VERIFIED' and u['formal_status']!='PASS' for u in units)==21,
        'all_parent_index_anchors':all(f'](#record-{p["batch_rank"]:02d})' in text and f'<a id="record-{p["batch_rank"]:02d}"></a>' in text for p in parents),
        'no_screening_or_original_builder_rerun':True,
    }
    assert all(checks.values()),checks
    TARGET.write_text(text,encoding='utf-8')
    checks['all_conversion_inputs_byte_unchanged']=all(digest(p)==h for p,h in before.items())
    assert checks['all_conversion_inputs_byte_unchanged']
    validation={'created_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'scope':'Presentation-only export of existing closeout; no source lookup, screening, qualification changes or isolated-runtime writes',
        'output_path':TARGET.relative_to(ROOT).as_posix(),'output_sha256':digest(TARGET),
        'input_sha256':{p.relative_to(ROOT).as_posix():h for p,h in before.items()},
        'checks':checks,'passed':all(checks.values()),'parent_blocks':50,'review_unit_blocks':59,
        'prior_report_verification_count':verification['check_count']}
    (OUT/'MARKDOWN_FORMAT_VERIFICATION.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'output':TARGET.as_posix(),'parent_blocks':50,'review_unit_blocks':59,'lines':len(lines),'bytes':TARGET.stat().st_size,'passed':True},ensure_ascii=False))

if __name__=='__main__':build()
