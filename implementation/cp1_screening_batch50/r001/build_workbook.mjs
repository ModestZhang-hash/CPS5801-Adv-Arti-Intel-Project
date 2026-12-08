import fs from 'node:fs/promises';
import path from 'node:path';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';
const root=process.cwd();
const out=path.join(root,'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50');
if (await fs.stat(path.join(out,'REVIEW_WORKFLOW.json')).then(()=>true,()=>false)) { throw new Error('Historical Excel writer disabled; use r003/review_workflow.py.'); }
const d=JSON.parse(await fs.readFile(path.join(out,'review_data.json'),'utf8'));
const wb=Workbook.create();
const names=['阶段汇总','首批50条','组件记录','人工审阅','原始来源','全部500条'];
const sheets=Object.fromEntries(names.map(n=>[n,wb.worksheets.add(n)]));
const col=n=>{let s='';while(n>0){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26);}return s;};
function table(name,title,headers,rows,widths){
 const s=sheets[name],end=col(headers.length),last=rows.length+5;
 s.showGridLines=false;s.getRange(`A1:${end}${last}`).format.font={name:'Arial',size:10,color:'#26364A'};
 s.getRange('A2').values=[[title]];s.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#173E66'};
 s.getRange(`A5:${end}${last}`).values=[headers,...rows];
 s.getRange(`A5:${end}5`).format={fill:'#24476B',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},rowHeight:34,wrapText:true,horizontalAlignment:'center',verticalAlignment:'center'};
 s.getRange(`A6:${end}${last}`).format={verticalAlignment:'top',wrapText:true,rowHeight:48};
 for(let i=0;i<headers.length;i++)s.getRange(`${col(i+1)}5:${col(i+1)}${last}`).format.columnWidth=widths[i]??24;
 s.tables.add(`A5:${end}${last}`,true,'T'+names.indexOf(name)).showFilterButton=true;
 s.freezePanes.freezeRows(5);s.freezePanes.freezeColumns(name==='人工审阅'?2:2);
 return s;
}
const humanRows=d.components.map(c=>[c.component_id,c.parent_source_id,c.batch_rank,c.screening_status,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,c.final_exclusion_reason,null,null]);
for(const p of d.batch.filter(p=>p.component_count===0))humanRows.push([p.source_id+'#NO_COMPONENT',p.source_id,p.processing_rank,p.screening_status,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,null,p.final_exclusion_reason,null,null]);
humanRows.sort((a,b)=>a[2]-b[2]||a[0].localeCompare(b[0]));
const extraHeaders=['答案类型','必需命题','benchmark组件映射','benchmark比较说明','快照许可状态','本人直接查阅原始来源','冲突处理说明','全部排除理由','执行文本不泄露答案'];
for(const row of humanRows)row.push(...Array(extraHeaders.length).fill(null));
const hn=humanRows.length+5;
const h=table('人工审阅','人工审阅与真值记录',['组件/零组件记录ID','来源父ID','顺序','人工决定','审阅者','开始 UTC','结束 UTC','有效分钟','确认执行文本','时间与地域范围','独立核验答案','可接受别名与精度','原始来源发布者','原始来源标题','原始来源URL','页/段/表定位','发表与有效日期','访问 UTC','证据说明','快照路径或限制说明','快照 SHA-256','冲突已解决','原始 benchmark','benchmark比较','原子性已确认','重复已确认','family已确认','暴露已确认','确认 U/H','主要排除理由','补充说明','记录完整性',...extraHeaders],humanRows,[43,29,8,23,16,24,24,12,62,40,32,34,28,44,65,32,28,24,48,48,66,16,35,28,16,16,16,16,14,26,48,26,23,58,58,58,28,26,58,42,26]);
h.getRange(`E6:AE${hn}`).format.fill='#FFF4D5';h.getRange(`AG6:AO${hn}`).format.fill='#FFF4D5';
h.getRange(`AK6:AK${hn}`).dataValidation={rule:{type:'list',values:['PERMITTED_CAPTURE','COPY_NOT_PERMITTED']}};
for(const cc of ['AL','AO'])h.getRange(`${cc}6:${cc}${hn}`).dataValidation={rule:{type:'list',values:['YES','NO']}};
for(const cc of ['F','G','R'])h.getRange(`${cc}6:${cc}${hn}`).setNumberFormat('yyyy-mm-dd hh:mm:ss" UTC"');
h.getRange(`D6:D${hn}`).dataValidation={rule:{type:'list',values:['PENDING_SCREEN','PASS','EXCLUDED_PRE_RUN']}};
h.getRange(`X6:X${hn}`).dataValidation={rule:{type:'list',values:['BENCHMARK_MATCH','BENCHMARK_STALE_OR_WRONG','BENCHMARK_UNCLEAR']}};
for(const cc of ['Y','Z','AA','AB'])h.getRange(`${cc}6:${cc}${hn}`).dataValidation={rule:{type:'list',values:['YES','NO']}};
h.getRange(`V6:V${hn}`).dataValidation={rule:{type:'list',values:['YES','NO','N/A_NO_CONFLICT']}};
h.getRange(`AC6:AC${hn}`).dataValidation={rule:{type:'list',values:['U','H']}};
h.getRange(`H6:H${hn}`).setNumberFormat('0.0');
for(let r=6;r<=hn;r++)h.getRange(`AF${r}`).formulas=[[`=IF(D${r}="EXCLUDED_PRE_RUN",IF(AND(AD${r}<>"",AN${r}<>"",E${r}<>"",F${r}<>"",G${r}<>"",ISNUMBER(H${r}),H${r}>=0),"人工排除已记录","规则排除/待补签"),IF(D${r}<>"PASS","待审阅",IF(AND(E${r}<>"",F${r}<>"",G${r}<>"",ISNUMBER(H${r}),H${r}>=0,I${r}<>"",J${r}<>"",K${r}<>"",L${r}<>"",M${r}<>"",N${r}<>"",O${r}<>"",P${r}<>"",Q${r}<>"",R${r}<>"",S${r}<>"",T${r}<>"",OR(AND(AK${r}="PERMITTED_CAPTURE",LEN(U${r})=64),AND(AK${r}="COPY_NOT_PERMITTED",U${r}="",LEFT(T${r},11)="LIMITATION:",LEN(T${r})>20)),OR(V${r}="YES",V${r}="N/A_NO_CONFLICT"),W${r}<>"",OR(X${r}="BENCHMARK_MATCH",X${r}="BENCHMARK_STALE_OR_WRONG",X${r}="BENCHMARK_UNCLEAR"),Y${r}="YES",Z${r}="YES",AA${r}="YES",AB${r}="YES",OR(AC${r}="U",AC${r}="H"),AG${r}<>"",AH${r}<>"",AI${r}<>"",AJ${r}<>"",AL${r}="YES",AM${r}<>"",AO${r}="YES",RIGHT(A${r},13)<>"#NO_COMPONENT",COUNTIFS('首批50条'!$B$6:$B$55,B${r},'首批50条'!$F$6:$F$55,"EXCLUDED_PRE_RUN")=0),"已完成","PASS记录不完整")))`]];
h.getRange(`AF6:AF${hn}`).conditionalFormats.add('containsText',{text:'不完整',format:{fill:'#FDE2DE',font:{color:'#9F2521'}}});
h.getRange('A3').values=[['本人查阅来源后填写黄色字段；共用时间只记一次。快照须有许可和哈希，禁止复制时注明 LIMITATION:。右侧AG–AO补齐协议字段。']];h.getRange('A3').format.columnWidth=43;
const bn=d.batch.length+5;
const b=table('首批50条','首批50条固定处理队列',['顺序','来源ID','来源文件','原始问题','组件数','规则记录状态','建议理由','人工完成','逐条事项','原始来源键','暂定family','别名目标','实际人工分钟'],d.batch.map(p=>[p.processing_rank,p.source_id,p.source_file,p.original_query,p.component_count,p.screening_status,p.proposed_reason,null,p.issue_zh,p.source_keys.join(', '),p.family_ids_provisional.join(', '),p.alias_targets.join(', '),null]),[8,29,18,70,10,23,27,15,74,36,46,46,17]);
b.getRange('A3').values=[['6条直接历史题 + 1条保留记录按既有ID排除。其余43条仍待人工或语义核验。']];
for(let r=6;r<=bn;r++){
 b.getRange(`H${r}`).formulas=[[`=IF(COUNTIFS('人工审阅'!$B$6:$B$${hn},B${r})=0,"待补记录",IF(COUNTIFS('人工审阅'!$B$6:$B$${hn},B${r},'人工审阅'!$AF$6:$AF$${hn},"已完成")+COUNTIFS('人工审阅'!$B$6:$B$${hn},B${r},'人工审阅'!$AF$6:$AF$${hn},"人工排除已记录")=COUNTIFS('人工审阅'!$B$6:$B$${hn},B${r}),"是","否"))`]];
 b.getRange(`M${r}`).formulas=[[`=IF(COUNTIFS('人工审阅'!$B$6:$B$${hn},B${r},'人工审阅'!$E$6:$E$${hn},"<>")=0,"",SUMIFS('人工审阅'!$H$6:$H$${hn},'人工审阅'!$B$6:$B$${hn},B${r}))`]];
}
b.getRange(`M6:M${bn}`).setNumberFormat('0.0');
const c=table('组件记录','完整组件枚举与暂定关系',['组件ID','父来源ID','顺序','组件序号','拟定独立文本','拟定U/H','原始时间范围','暂定family ID','规则状态','建议理由','原始来源键','语义/范围事项'],d.components.map(c=>[c.component_id,c.parent_source_id,c.batch_rank,c.component_ordinal,c.proposed_wording,c.proposed_stratum??'UNRESOLVED',c.reference_scope,c.family_id_provisional,c.screening_status,c.proposed_reason,c.source_keys.join(', '),c.issue_zh]),[43,29,8,10,84,14,50,46,23,27,38,76]);
c.getRange('A3').values=[['57个组件来自48条父记录；2条保留零组件。全框架family尚未冻结，拟定文本均不是执行输入。']];
const sr=table('原始来源','原始来源发现与访问记录',['来源键','发布者','页面标题','URL','页/段/表定位','发表日期','事件/有效日期','助手访问结果','辅助核验命题','适用性与待确认','助手访问日期','原始快照状态'],d.sources.map(s=>[s.source_key,s.publisher,s.title,s.url,s.locator,s.publication_date??'未知',s.effective_event_date??'未知',s.assistant_access,s.assistant_proposition,s.applicability,d.source_access_date,'未捕获原始快照/待人工记录']),[26,38,64,76,52,25,33,44,72,82,18,35]);
sr.getRange('A3').values=[['直接打开与搜索发现分别记录。发表/事件/访问时间分开。此表不构成人工批准。']];
const f=table('全部500条','完整500条来源框架',['来源ID','文件','原ID','原始位置','固定处理顺序','首批','原始问题','原始行SHA-256（含换行）','文件SHA-256','历史ID重叠','保留ID重叠','来源记录状态'],d.frame.map(p=>[p.source_id,p.source_file,p.raw_id,p.raw_position,p.processing_rank,p.batch===1?'是':'否',p.original_query,p.raw_line_sha256_including_delimiter,p.raw_file_sha256,p.prior_id_overlap?'是':'否',p.reserved_id_overlap?'是':'否',p.screening_status]),[30,19,10,12,15,10,86,70,70,17,17,25]);
f.getRange('A3').values=[['三个原始文件哈希与manifest一致。500条全部保留，450条未做本批逐条处理。答案及证据未复制。']];
const s=sheets['阶段汇总'];s.showGridLines=false;s.tabColor='#24476B';
s.getRange('A1:F32').format.font={name:'Arial',size:10,color:'#26364A'};
s.getRange('A2').values=[['CP1 首批50条阶段记录']];s.getRange('A2').format.font={size:14,bold:true,color:'#173E66'};
s.getRange('A4:C17').values=[['阶段指标','数量 / 状态','口径'],['全框架登记',500,'三份来源文件完整核验'],['助手处理原始记录',50,'10 fact + 10 int + 30 refine'],['组件记录',57,'原始记录与组件分别计数'],['人工已完成原始记录',null,'所有组件或零组件排除已签字'],['按ID规则排除父记录',7,'6条历史 + 1条保留'],['人工完整PASS组件',null,'人工审阅全部必填完成'],['待人工或语义复核父记录',43,'包含重复及family排除建议'],['已完成人工父记录有效分钟',null,'只计人工完整父记录'],['全部已填写有效分钟',null,'包括部分审阅时间'],['已完成父记录平均分钟',null,'缺人工记录时不估算'],['余下450条工时情景（小时）',null,'仅按已完成平均换算，需每50条更新'],['完整框架U/H容量','未知','首批拟定分层不代表容量'],['版本与人工筛查状态','内容等价/待人工审阅','历史与当前版本仅有段落换行差异']];
s.getRange('A4:C4').format={fill:'#24476B',font:{bold:true,color:'#FFFFFF'},rowHeight:28};
s.getRange('A5:C17').format.rowHeight=31;
s.getRange('A4:A32').format.columnWidth=37;s.getRange('B4:B32').format.columnWidth=26;s.getRange('C4:C32').format.columnWidth=63;
s.getRange('B8').formulas=[[`=COUNTIFS('首批50条'!$H$6:$H$${bn},"是")`]];
s.getRange('B10').formulas=[[`=COUNTIFS('人工审阅'!$D$6:$D$${hn},"PASS",'人工审阅'!$AF$6:$AF$${hn},"已完成")`]];
s.getRange('B12').formulas=[[`=IF(B8=0,"未记录",SUMIFS('首批50条'!$M$6:$M$${bn},'首批50条'!$H$6:$H$${bn},"是"))`]];
s.getRange('B13').formulas=[[`=IF(COUNT('人工审阅'!$H$6:$H$${hn})=0,"未记录",SUM('人工审阅'!$H$6:$H$${hn}))`]];
s.getRange('B14').formulas=[['=IF(B8=0,"待人工实测",B12/B8)']];
s.getRange('B15').formulas=[['=IF(B8=0,"待人工实测",450*B14/60)']];s.getRange('B12:B15').setNumberFormat('0.0');
s.getRange('A20:C25').values=[['必要的后续确认','当前记录','下一步'],['v2.5版本复核','当前 1606d900…；历史 f3e94237…','已重建历史哈希：仅4个换行差异'],['T0（UTC）',d.activation.T0_utc,'本批参考时间已记录，v2.5内容等价已核验'],['组件记录时间','部分网页发现后落盘','如实保留偏差，人工复核拆分完整性'],['快照与人工时间','尚未记录','审阅时保存允许快照或真实限制说明'],['第二标注者','Dr. Omar Dib 已同意','实验输出后按协议进行独立盲审']];
s.getRange('A20:C20').format={fill:'#E8EEF5',font:{bold:true},rowHeight:28};
s.getRange('A21:C25').format={wrapText:true,rowHeight:46,verticalAlignment:'center'};
s.getRange('B22').setNumberFormat('yyyy-mm-dd hh:mm:ss" UTC"');
s.getRange('A28:C30').values=[['填写入口','人工审阅黄色字段','按固定顺序填写身份、日期、真实分钟及判断'],['原始来源使用','只作辅助材料','直接查阅原始网页，不根据答案难易挑题'],['工作量判断','尚无实测速度','现在不推算500条完成日期，不更改40/20配额']];s.getRange('A28:C30').format={wrapText:true,rowHeight:43};
wb.recalculate();
// Meaningful workflow checks: incomplete PASS never counts as completion; recorded exclusion updates parent totals.
const savedHumanRow=h.getRange('A6:AO6').values;
const first=6, savedD=h.getRange('D6').values;
h.getRange('D6').values=[['PASS']];wb.recalculate();
if(h.getRange('AF6').values[0][0]!=='PASS记录不完整'||s.getRange('B10').values[0][0]!==0)throw new Error('Incomplete PASS guard failed');
h.getRange('D6').values=[['EXCLUDED_PRE_RUN']];h.getRange('E6:H6').values=[['Synthetic verification only','2026-10-03T08:00:00Z','2026-10-03T08:04:00Z',4]];h.getRange('AD6').values=[['AMBIGUOUS_SCOPE']];h.getRange('AN6').values=[['AMBIGUOUS_SCOPE']];wb.recalculate();
if(s.getRange('B8').values[0][0]!==1||s.getRange('B12').values[0][0]!==4)throw new Error('Human completed-parent/time recalculation failed');
h.getRange('D6').values=savedD;h.getRange('E6:H6').clear({applyTo:'contents'});h.getRange('AD6').clear({applyTo:'contents'});h.getRange('AN6').clear({applyTo:'contents'});wb.recalculate();
if(s.getRange('B8').values[0][0]!==0||s.getRange('B13').values[0][0]!=='未记录')throw new Error('Synthetic edits were not restored');
// A complete review must distinguish a saved snapshot from an explicit documented capture limitation.
h.getRange('D6:AE6').values=[['PASS','Synthetic verification only','2026-10-03T08:00:00Z','2026-10-03T08:04:00Z',4,'Synthetic wording','Synthetic scope','Synthetic answer','Synthetic alias','Synthetic publisher','Synthetic title','https://example.invalid/verification','Synthetic paragraph','Synthetic effective date','2026-10-03T08:04:00Z','Synthetic evidence','synthetic-snapshot.html',null,'N/A_NO_CONFLICT','Synthetic benchmark','BENCHMARK_MATCH','YES','YES','YES','YES','H',null,'Synthetic verification only']];
wb.recalculate();
if(h.getRange('AF6').values[0][0]!=='PASS记录不完整')throw new Error('Missing snapshot hash was accepted');
h.getRange('AG6:AO6').values=[['Synthetic entity','Synthetic required proposition','Synthetic direct benchmark mapping','Synthetic match rationale','PERMITTED_CAPTURE','YES','Synthetic no conflict',null,'YES']];
h.getRange('U6').values=[['a'.repeat(64)]];wb.recalculate();
if(h.getRange('AF6').values[0][0]!=='已完成'||s.getRange('B10').values[0][0]!==1)throw new Error('Complete PASS was not counted');
h.getRange('U6').clear({applyTo:'contents'});h.getRange('AK6').values=[['COPY_NOT_PERMITTED']];h.getRange('T6').values=[['LIMITATION: Synthetic capture restriction for verification only']];wb.recalculate();
if(h.getRange('AF6').values[0][0]!=='已完成')throw new Error('Documented capture limitation was rejected');
for(const cc of ['AG','AH','AI','AJ','AL','AM','AO']){
 const saved=h.getRange(cc+'6').values;h.getRange(cc+'6').clear({applyTo:'contents'});wb.recalculate();
 if(h.getRange('AF6').values[0][0]!=='PASS记录不完整')throw new Error('Required protocol field missing: '+cc);
 h.getRange(cc+'6').values=saved;
}
h.getRange('A6:AE6').values=[savedHumanRow[0].slice(0,31)];h.getRange('AG6:AO6').values=[savedHumanRow[0].slice(32)];wb.recalculate();
if(s.getRange('B8').values[0][0]!==0||s.getRange('B10').values[0][0]!==0||s.getRange('B13').values[0][0]!=='未记录')throw new Error('PASS fixture was not restored');
const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:30},summary:'Final formula error scan'});
await fs.writeFile(path.join(out,'workbook_checks.json'),JSON.stringify({human_workflow_recalculation:true,incomplete_PASS_guard:true,snapshot_or_documented_limitation_guard:true,complete_PASS_recalculation:true,required_protocol_fields_guard:true,synthetic_edits_restored:true,formula_error_scan:errors.ndjson},null,2));
for(const [name,range] of [['阶段汇总','A1:C30'],['首批50条','A1:I10'],['组件记录','A1:G9'],['人工审阅','A1:I9'],['原始来源','A1:D9'],['全部500条','A1:G9']]){
 const preview=await wb.render({sheetName:name,range,scale:1,format:'png'});
 await fs.writeFile(path.join(out,`preview_${names.indexOf(name)}.png`),new Uint8Array(await preview.arrayBuffer()));
}
const extraPreview=await wb.render({sheetName:'人工审阅',range:'AF5:AO9',scale:1,format:'png'});
await fs.writeFile(path.join(out,'preview_human_required_fields.png'),new Uint8Array(await extraPreview.arrayBuffer()));
const xlsx=await SpreadsheetFile.exportXlsx(wb);await xlsx.save(path.join(out,'CP1_batch50_screening.xlsx'));
console.log(JSON.stringify({output:path.join(out,'CP1_batch50_screening.xlsx'),sheets:names,human_rows:humanRows.length,formula_errors:errors.ndjson}));
