"""Append review delivery and corrected raw component mapping; preserve prior seals."""
import json, hashlib, sys, re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from compare_benchmark import flat, matches, date
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next150_20261008_r001'
RAW=ROOT/'CP0-04B_Local_Execution/CP0-04B_Codex_Handoff_Package/execution/raw/rgb'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,data):
 with (OUT/name).open('x',encoding='utf8',newline='\n') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.write('\n')
def now():return datetime.now(timezone.utc).isoformat()
def md(s):return str(s).replace('\n',' ').replace('|','\\|')
def main():
 parents=read(OUT/'PARENT_PROJECTION.json'); ledger=read(OUT/'INDEPENDENT_COMPONENT_LEDGER.json');rows=ledger['components'];catalog=read(OUT/'SOURCE_CATALOG.json')
 initial=read(OUT/'BENCHMARK_COMPARISON.json'); comparisons={};raws={};loaded={}
 for row in rows:
  if row['assistant_disposition']!='FACT_VERIFIED':continue
  p=next(p for p in parents if p['processing_rank']==row['rank']);fn=p['source_file']
  if fn not in loaded:
   path=RAW/fn;assert sha(path)==p['raw_file_sha256'];loaded[fn]=path.read_bytes().splitlines(keepends=True)
  line=loaded[fn][p['raw_position']-1];assert hashlib.sha256(line).hexdigest()==p['raw_line_sha256_including_delimiter']
  raw=json.loads(line);assert str(raw['id'])==p['raw_id'] and raw['query']==p['original_query']
  fields={k:raw[k] for k in ('asnwer1','answer2') if k in raw}
  raws[p['source_id']]={'raw_answer':raw['answer'],'original_component_fields':fields,'raw_file_sha256':p['raw_file_sha256'],'raw_line_sha256':p['raw_line_sha256_including_delimiter'],'raw_position':p['raw_position']}
  key='asnwer1' if row['ordinal']==1 else 'answer2'
  mapped=fields[key] if key in fields else raw['answer']
  method='原始'+key+'字段，保持题目组件顺序，不按语义交换' if key in fields else '单组件原始answer字段，保持原值与嵌套结构'
  a=row['truth_record']['independent_answer'];vals=flat(mapped);state='BENCHMARK_UNCLEAR';why='原始值保留；当前别名、精度或完整性不足以判定完整等价。'
  if row['truth_record']['answer_type']=='SET':
   exp=[x.strip() for x in a.split(';')]
   if len(vals)==len(exp) and all(any(matches(e,v) for v in vals) for e in exp):state='BENCHMARK_MATCH';why='完整集合与独立真值一致，顺序不影响结果。'
  elif any(matches(a,v) for v in vals):state='BENCHMARK_MATCH';why='完整原始答案或日期表示与独立真值等价。'
  rk=(row['rank'],row['ordinal'])
  wrong={(87,1):'原始Billy Batson组件写Zachary Levi；独立角色来源为Asher Angel。',(117,1):'原始where组件绑定日期，未绑定会址；不交换原始字段。',(117,2):'原始when组件绑定Singapore；完整会议日期为12月6–10日，不交换原始字段。',(137,1):'原始start组件给2月20日，来源的开幕日为2月4日。',(137,2):'原始end组件给2月4日，来源的闭幕日为2月20日。',(177,1):'原始men组件给Iga Swiatek；男子冠军为Novak Djokovic。',(177,2):'原始women组件给ovak Djokovic（原始拼写保留）；女子冠军为Iga Swiatek。',(192,1):'原始director组件绑定首播日期；独立导演来源为Frank Marshall，不交换字段。'}
  if rk in wrong:state='BENCHMARK_DIFFERENCE';why=wrong[rk]
  if date(a) and state=='BENCHMARK_UNCLEAR':
   for v in vals:
    candidate=str(v).replace(',','').replace('.','');candidate=re.sub(r'(\d)(st|nd|rd|th)',r'\1',candidate);candidate=' '.join(candidate.split())
    for fmt in ('%B %d','%b %d','%d %B','%d %b'):
     try:dt=datetime.strptime(candidate,fmt)
     except ValueError:continue
     if dt.strftime('%m-%d')==a[5:]:state='BENCHMARK_PARTIAL';why='原始月日与独立真值相符，但原始值没有年份；没有向原始答案补写年份。'
  special={(97,1):('BENCHMARK_PARTIAL','18.76 billion与18,756 million的两位小数舍入相符；原始值不等于百万精度的完整数值。'),(97,2):('BENCHMARK_MATCH','16.93 billion对应16,934 million的两位小数舍入，已在独立精度记录中声明。'),(107,1):('BENCHMARK_MATCH','原始完整颜色集合silver、bronze与两枚奖牌一致；项目对应作为独立来源补充说明，不把颜色别名当作四枚奖牌。'),(130,1):('BENCHMARK_PARTIAL','原始数值2.45和1,112.4分别与磅／克数值一致，但原始答案没有单位。'),(133,1):('BENCHMARK_MATCH','Elon Musk与独立记录的最终买方／控制者一致；X Holdings I为法律交易实体补充说明。'),(144,1):('BENCHMARK_MATCH','Tears of the Kingdom是独立记录预先允许的清晰作品简称。'),(152,1):('BENCHMARK_PARTIAL','原始酒店名及城市相符，但省略L.A. LIVE具体场馆限定；不补写原始值。'),(152,2):('BENCHMARK_PARTIAL','原始April18只覆盖完整4月18–19日会议窗口的首日。'),(161,1):('BENCHMARK_MATCH','6.3 billion对应6,303 million的一位小数舍入，已在独立精度记录中声明。'),(187,2):('BENCHMARK_PARTIAL','原始Shoreline Amphitheatre与主旨演讲场馆一致，但没有表达活动同时线上举行的范围。')}
  if rk in special:state,why=special[rk]
  comparisons[row['unit_id']]={'unit_id':row['unit_id'],'rank':row['rank'],'ordinal':row['ordinal'],'raw_parent_answer':raw['answer'],'original_component_fields':fields,'mapped_component_answer':mapped,'mapping_method':method,'comparison':state,'explanation':why,'independent_truth_first':True,'independent_ledger_sha256':sha(OUT/'INDEPENDENT_COMPONENT_LEDGER.json'),'eligibility_changed_by_benchmark':False}
 save('BENCHMARK_COMPARISON_REVISION.json',{'created_utc':now(),'supersedes_mapping_only':'BENCHMARK_COMPARISON.json','initial_file_sha256':sha(OUT/'BENCHMARK_COMPARISON.json'),'reason':'使用原始asnwer1／answer2字段恢复明确组件绑定；不以benchmark改变题意、来源真值或资格。','parents':raws,'components':list(comparisons.values())})
 text=['# CP1 后续150条人工审核（精简版）','','每个审核单元只填写 **审核结论** 和按需的 **问题或修改**。先打开原始来源，再阅读参考答案与核验说明。','','- **可采纳**：本人查阅原始来源，确认题意、时间范围、参考答案及已列明的资格说明；必要材料未完整时仍须补齐，不能自动形成正式 PASS。','- **不采纳**：认可已列出的排除理由时，无需重复写；有其他原因时补充一句。','- **待核实**：来源打不开、范围含糊、资料冲突或暂时不能判断。','- 没有问题时“问题或修改”留空；未审核的“审核结论”留空。','','## 本次审核批次','','每次实际审核填写一次审核人和日期（YYYY-MM-DD）；无需逐题重复或补造时分秒。换审核人／日期前先接收本次结论，以保留各次真实审核记录。','','<!-- cp1-review-session -->','| 字段 | 内容 |','| --- | --- |','| 审核人 |  |','| 实际审核日期 |  |','<!-- /cp1-review-session -->','','固定原始处理总序 **51–200**，共 **150条父记录、180个组件审核单元**。多组件仍在各自父记录下；三批内部进度记录已保存，无需审核三份表。首批50条保持已关闭状态。','','助手已为81个组件建立独立来源答案；91个组件有已列明的排除建议（39个既往实验family重叠、39个题意范围不明确、13个等价别名）；8个组件尚缺足够来源证据，明确列为待核实。以上均为助手处理情况，人工结论尚未填写。','','协议v2.5及T0 `2026-10-03T07:18:08.027012Z`沿用；本次不进行最终选题或真实实验调度。当前职务的访问日期不替代T0有效日期，已在相关记录中说明证据范围。','','## 固定顺序索引','','| 本次顺序／总序 | 原始记录 | 组件数 |','| --- | --- | --- |']
 for i,p in enumerate(parents,1):text.append(f'| [{i:03d}／{p["processing_rank"]}](#record-{i:03d}) | {p["source_id"]} | {len(p["component_ids"])} |')
 dispositions={'FACT_VERIFIED':'已核验，待人工审核','PRIOR_FAMILY_OVERLAP':'建议不采纳：既往实验family重叠','DUPLICATE_ALIAS':'建议不采纳：等价别名','AMBIGUOUS_SCOPE':'建议不采纳：题意范围不明确','SOURCE_UNRESOLVED':'建议待核实：来源不足'}
 for i,p in enumerate(parents,1):
  text+=['',f'<a id="record-{i:03d}"></a>',f'<!-- cp1-parent: {p["source_id"]} -->',f'### {i:03d}. {p["source_id"]}（原始总序 {p["processing_rank"]}）','',f'**原始问题**：{md(p["original_query"])}','']
  for uid in p['component_ids']:
   row=next(r for r in rows if r['unit_id']==uid);truth=row.get('truth_record');bench=comparisons.get(uid)
   text +=[f'**组件 {row["ordinal"]}：{uid}**',f'拟定审核题目：{md(row["proposed_wording"])}','']
   if row['evidence_keys']:
    text+=['**原始来源入口与定位**','']
    for sk in row['evidence_keys']:
     s=catalog[sk];url=s.get('url') or s.get('requested_url');loc=truth['examined_locator'] if truth else '用于说明已列明的范围差异／核验尝试；未据此确认完整答案。'
     text.append(f'- [{sk}]({url}) — {md(loc)}')
    text.append('')
   else:text+=['原始来源：本组件已存在结构性排除理由，未为其另行检索答案。','']
   if truth:
    text +=[f'参考答案：**{md(truth["independent_answer"])}**。',f'适用范围与说明：{md(truth["scope"])}']
   else:text +=['参考答案：尚未建立可采纳的独立真值。']
   text +=[f'助手判断：**{dispositions[row["assistant_disposition"]]}**。{md(row["assistant_explanation"])}']
   if row['canonical_component_id']!=uid:text +=[f'对应独立登记的canonical组件：`{row["canonical_component_id"]}`。']
   if bench:text +=[f'原始答案比较（来源核验之后）：`{md(json.dumps(bench["mapped_component_answer"],ensure_ascii=False))}`。{md(bench["explanation"])}']
   elif row['assistant_disposition']=='SOURCE_UNRESOLVED':text +=['原始答案比较：没有完整独立真值，不用原始答案反推参考答案。']
   text+=['',f'<!-- cp1-review-unit: {uid} -->','| 字段 | 内容（人工填写） |','| --- | --- |','| 审核结论 |  |','| 问题或修改 |  |','<!-- /cp1-review-unit -->','']
 text+=['## 辅助记录','','三批内部记录、来源文本／访问失败证据及原始答案比较存放在本表同目录，仅用于助手核对与恢复。无需填写其他审核表。来源正文为助手实际读取记录；不代表你已查阅，也不代表保存了T0时点网页。']
 form='\n'.join(text)+'\n'
 sys.path.insert(0,str(ROOT/'implementation/cp1_screening_batch50/r003'))
 from review_workflow import parse_form
 expected=[u for p in parents for u in p['component_ids']];session,values,contexts=parse_form(form,expected)
 assert len(parents)==150 and len(rows)==180 and len(expected)==180
 assert all(not x for x in session.values()) and all(not v['decision'] and not v['note'] for v in values.values())
 assert re.findall(r'<!-- cp1-parent: ([^\n]+) -->',form)==[p['source_id'] for p in parents]
 with (OUT/'CP1_batch150_screening.md').open('x',encoding='utf8',newline='\n') as f:f.write(form)
 save('PARENT_SCREENING_LEDGER.json',{'created_utc':now(),'parents':[{**p,'assistant_processing_complete':True,'review_unit_ids':p['component_ids'],'component_dispositions':{u:next(r['assistant_disposition'] for r in rows if r['unit_id']==u) for u in p['component_ids']},'human_review_complete':False} for p in parents]})
 save('REVIEW_ASSISTANT_RECORDS.json',{'version':'cp1-next150-r007','human_form':'CP1_batch150_screening.md','units':[{**r,'benchmark_comparison':comparisons.get(r['unit_id']),'presentation_sha256':contexts[r['unit_id']]} for r in rows],'human_review_received':False,'formal_PASS_count':0,'selection_authorized':False,'real_dispatch_enabled':False,'legacy_50_builder_used':False})
 save('DELIVERY_VALIDATION.json',{'created_utc':now(),'parents':150,'components':180,'first_original_rank':51,'last_original_rank':200,'one_simplified_human_form':True,'two_editable_fields_per_unit':True,'human_identity_and_decisions_blank':True,'parent_markers_exact_order':True,'existing_parser_read_only_validation':'r003.parse_form','benchmark_counts':dict(Counter(x['comparison'] for x in comparisons.values())),'assistant_disposition_counts':dict(Counter(r['assistant_disposition'] for r in rows)),'formal_PASS_count':0,'no_final_selection_or_real_dispatch':True,'form_sha256':sha(OUT/'CP1_batch150_screening.md')})
 print(json.dumps({'delivered_parents':len(parents),'review_units':len(rows),'benchmark':dict(Counter(x['comparison'] for x in comparisons.values()))},ensure_ascii=False))
if __name__=='__main__':main()
