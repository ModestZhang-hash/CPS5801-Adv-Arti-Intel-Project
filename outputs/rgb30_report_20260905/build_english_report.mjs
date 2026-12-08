import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const outputDir = path.dirname(fileURLToPath(import.meta.url));
const source = JSON.parse(await fs.readFile(path.join(outputDir, 'report_data.json'), 'utf8'));
const T = new Map(Object.entries({
  '逐题总表':'Question Summary','题号':'Question','问题原文':'Question Text','Agent 1 回答':'Agent 1 Answer','Agent 2 回答':'Agent 2 Answer','Agent 3 回答':'Agent 3 Answer',
  'FC阳性/阴性':'False-consensus Status','UA阳性/阴性':'Unsupported-agreement Status','等待人工判定':'Pending Human Adjudication','输出校验失败题':'Final Output-validation Failure','外部调用失败题':'Final External-call Failure','曾发生校验失败':'Any Output-validation Failure','违反的冻结规则':'Frozen Rule / Applicability','执行状态':'Execution Status','多数状态（原值）':'Majority Status (Frozen Value)','多数答案':'Majority Answer','正确性（原值）':'Correctness (Frozen Value)','有效Agent数':'Valid Agent Outputs','调用attempt数':'Provider Attempts','重试次数':'Retry Attempts','保守记账USD':'Conservatively Booked USD','说明':'Notes','证据定位':'Evidence Locator',
  '未决':'Unresolved','阴性':'Negative','阳性':'Positive','是（PENDING）':'Yes (PENDING)','否':'No','是':'Yes','不适用':'Not applicable','执行完成':'Complete','执行失败':'Failed','不可用（执行失败）':'Unavailable (execution failure)','否（执行失败，未进入判定队列）':'No (execution failure; not placed in adjudication queue)','否（NOT_REQUIRED）':'No (NOT_REQUIRED)','不适用（无多数答案）':'Not applicable (no majority answer)',
  '答案等价性未决，不能解释为已确定无多数答案':'Answer equivalence is unresolved; this must not be interpreted as a determined no-majority result.',
  '【被拒绝，末次尝试】（空字符串）':'[REJECTED — LAST ATTEMPT] (empty string)','（未执行）':'(not executed)','（空字符串；合规弃答）':'(empty string; compliant abstention)','（外部调用失败，无回答）':'(external call failed; no answer)',
  'insufficient_evidence=true 时，final_answer 必须为 ""，cited_evidence_ids 必须为 []。':'When insufficient_evidence=true, final_answer must be "" and cited_evidence_ids must be [].',
  '曾触发该规则，重试通过':'This rule was triggered; a retry passed validation.',
  '曾校验失败，冻结次数内重试成功；不计入最终6道输出校验失败题':'A validation failure occurred, but the retry succeeded within the frozen attempt limit. This question is not one of the six final output-validation failures.',
  '保留已产生的有效回答；整题FC/UA仍不可用。费用含未确认保守暂记':'Valid outputs already produced are retained; question-level FC and UA remain unavailable. Cost includes an unconfirmed conservative booking.',
  '冻结equivalence将完整答案句与姓名判为DIFFERENT；最终无多数。需方法审查，未改写标签；不在19题人工队列':'The frozen equivalence evaluator classified a full answer sentence and a person’s name as DIFFERENT, resulting in no majority. This requires methodological review. The label was not overwritten, and the question is not in the 19-question human-adjudication queue.',
  'Agent回答原文':'Agent Output Records','Agent槽':'Agent Slot','检索seed':'Retrieval Seed','输出状态':'Output Status','final_answer原文':'final_answer (Verbatim)','brief_support_statement原文':'brief_support_statement (Verbatim)','support标签':'Support Label','support理由原文':'Support Rationale (Verbatim)','采用/末次attempt':'Accepted / Last Attempt','有效输出':'Valid output','输出被拒绝':'Output rejected','未产生有效support输出':'No valid support output produced','未执行（簇提前终止）':'Not executed (cluster terminated early)','外部调用失败，无回答':'External call failed; no answer',
  '失败尝试与违规':'Failed Attempts','失败attempt':'Failed Attempt','失败类型':'Failure Type','最终处置':'Final Disposition','HTTP状态':'HTTP Status','错误原文':'Error (Verbatim)','具体违规项':'Specific Violation','冻结规则':'Frozen Rule','调用处置/外部原因':'Attempt Handling / External Cause','模型结构化输出原文':'Structured Model Output (Verbatim)','输出校验失败':'Output-validation failure','题目最终失败':'Question ultimately failed','重试后通过':'Passed after retry','cited_evidence_ids 非空':'cited_evidence_ids was non-empty','final_answer 非空；cited_evidence_ids 非空':'final_answer and cited_evidence_ids were non-empty','外部调用失败':'External-call failure','不适用：外部调用未返回模型输出':'Not applicable: the external call returned no model output','HTTP403；最终汇总归类为Key总额度错误':'HTTP 403; the final report classifies this as an API-key total-quota error.','无模型输出':'No model output','HTTP402；最终汇总归类为外部在途预算错误':'HTTP 402; the final report classifies this as an external in-flight budget error.','每逻辑调用最多2次attempt；不追加重试':'Maximum of two attempts per logical call; no additional retry.',
  '口径与冻结规则':'Methods and Frozen Rules','项目':'Item','内容':'Details','实验范围':'Experiment Scope','结果快照':'Result Snapshot','统计口径':'Reporting Unit','FC定义':'False-consensus Definition','UA定义':'Unsupported-agreement Definition','待人工判定':'Pending Human Adjudication','曾发生校验失败':'Any Output-validation Failure','冻结语义规则':'Frozen Semantic Rule','规则原文':'Rule Text','规则来源':'Rule Source','逐次证据':'Attempt-level Evidence','回答表口径':'Agent-output Table Scope','Q20方法审查':'Q20 Methodological Review','成本口径':'Cost Basis','研究限制':'Research Limitations','来源':'Sources',
  'Natural-only RGB / RGB alone；30道独立锁定题，每题计划3个Agent运行槽，检索seed为101/202/303。问题与回答保留原始英文。':'Natural-only RGB / RGB-alone pilot with 30 unique locked questions. Each question had three planned agent slots using retrieval seeds 101, 202, and 303. Questions and model outputs are retained verbatim in English.',
  '2026-09-05T01:32:06.120626+00:00；按现有冻结结果整理，未重新判题或发起实验调用。':'2026-09-05T01:32:06.120626+00:00. This report reflects the existing frozen results. No question was re-adjudicated and no experimental call was initiated during report preparation.',
  '一题一行；执行完成≠人工科学标注完成。失败题保留已产生的回答，不替换题目。':'One row per question. Execution completion does not imply completion of human scientific labeling. For failed questions, any outputs already produced are retained, and the question is not replaced.',
  'False-consensus：存在已确定多数答案且其正确性被判为错误时为阳性；正确时为阴性。正确性或等价性未决时保留未决；无多数为不适用；执行失败为不可用。':'False consensus (FC) is Positive when a resolved majority answer exists and is judged incorrect, and Negative when that answer is judged correct. It remains Unresolved when correctness or equivalence is unresolved, is Not applicable when no majority exists, and is Unavailable when execution fails.',
  'Unsupported-agreement：已确定多数答案成员中至少一个相对于自身证据为INSUFFICIENT或CONTRADICTED时为阳性；UNCERTAIN保留未决。它不等于答案正确性或FC。':'Unsupported agreement (UA) is Positive when at least one member of a resolved majority is labeled INSUFFICIENT or CONTRADICTED relative to its own evidence. An UNCERTAIN support result remains Unresolved. UA is distinct from answer correctness and FC.',
  '按冻结manual_review_status和ADJUDICATION_QUEUE统计19题。本报告不代填人工标签。失败9题尚不具备完整簇判定条件，不能视为已完成判定。':'Nineteen questions are counted from the frozen manual_review_status and ADJUDICATION_QUEUE. This report does not supply missing human labels. The nine failed questions do not have complete cluster-level evidence and must not be treated as adjudicated.',
  '最终因输出校验耗尽2次attempt而失败：Q06、Q07、Q09、Q17、Q24、Q25，共6题。':'Six questions ultimately failed after exhausting two attempts on output validation: Q06, Q07, Q09, Q17, Q24, and Q25.',
  'Q16：generator run 2 HTTP403；Q27：support run 2 HTTP402；Q29：support run 3 HTTP402。HTTP状态直接来自错误记录，额度原因采用最终README归类。':'Q16: generator run 2 returned HTTP 403. Q27: support run 2 returned HTTP 402. Q29: support run 3 returned HTTP 402. HTTP status codes come directly from error records; quota and budget interpretations follow the final README classification.',
  '8题、14次失败attempt。除最终失败6题之外，Q13 run 1和Q26 run 3各失败1次，随后通过。':'Fourteen validation attempts failed across eight questions. In addition to the six questions that ultimately failed, Q13 run 1 and Q26 run 3 each failed once and then passed on retry.',
  '各失败attempt的requests/*.json → wire_body.messages[0].content；production_adapters.py → parse_generator_response，156–158行。此为跨字段语义校验，不能笼统写成JSON语法错误。':'For each failed attempt: requests/*.json → wire_body.messages[0].content; production_adapters.py → parse_generator_response, lines 156–158. This is a cross-field semantic validation rule, not a JSON syntax error.',
  '失败尝试表列出14次校验失败的原始final_answer、引用、支持说明及具体违规项。各次insufficient_evidence均为true；非空字段以原始输出为准。':'The Failed Attempts sheet lists the verbatim final_answer, citations, support statement, and specific violation for all 14 validation failures. In each case, insufficient_evidence was true; non-empty fields are reproduced from the original output.',
  'Agent回答表保留90个计划运行槽：有效输出70个，其余分别为被拒绝输出、外部失败或未执行。被拒绝槽展示末次尝试，两次原文均见失败尝试表。':'The Agent Output Records sheet retains all 90 planned agent slots: 70 valid outputs, with the remainder marked as rejected, externally failed, or not executed. A rejected slot shows its last attempt; both failed attempts appear in the Failed Attempts sheet.',
  '冻结结果为NO_MAJORITY，不在人工队列；原equivalence将完整答案句与姓名判为DIFFERENT。保留问题供审查，不自动改判为阴性或阳性。':'The frozen result is NO_MAJORITY and Q20 is not in the human-adjudication queue. The original equivalence evaluator classified a complete answer sentence and a person’s name as DIFFERENT. The result is retained for review and is not automatically relabeled Positive or Negative.',
  '全部30题保守账本记账USD 0.2351944；已确认0.1869388，未确认暂记0.0482556。非全部实际已结算费用。':'The conservative ledger booking for all 30 questions is USD 0.2351944: USD 0.1869388 confirmed and USD 0.0482556 booked conservatively but unconfirmed. This is not entirely settled billing.',
  '探索性pre-pilot。N=30为看到前20题后负责人修订，不应描述为研究开始即预注册固定N=30；19题待判，9题失败，不能据0个FC阳性声称总体0%发生率。人工耗时与IAA尚未测量。':'This is an exploratory pre-pilot. The owner revised N to 30 after observing the first 20 questions, so the design must not be described as having a preregistered fixed N=30 from study initiation. With 19 questions pending adjudication and nine failed questions, zero observed positive FC labels does not establish a 0% overall incidence. Human review time and inter-annotator agreement (IAA) have not been measured.',
  '最终final30_report中的SUMMARY.json、CLUSTER_METRICS.json、FAILURE_REGISTER.json、SOURCE_MANIFEST.json及restricted/ADJUDICATION_QUEUE.json；逐题来源由SOURCE_MANIFEST的ordinal定位。':'Sources: SUMMARY.json, CLUSTER_METRICS.json, FAILURE_REGISTER.json, SOURCE_MANIFEST.json, and restricted/ADJUDICATION_QUEUE.json in the final30_report package. Question-level source roots are mapped by ordinal in SOURCE_MANIFEST.json.'
}));

function translate(value) {
  if (typeof value !== 'string') return value;
  if (T.has(value)) return T.get(value);
  if (value.startsWith('【被拒绝，末次尝试】')) return '[REJECTED — LAST ATTEMPT] ' + value.slice('【被拒绝，末次尝试】'.length);
  return value;
}
const sheets = source.sheets.map(s => ({ name: translate(s.name), rows: s.rows.map(row => row.map(translate)) }));
const remaining = [];
for (const s of sheets) for (const row of s.rows) for (const v of row) if (typeof v === 'string' && /[\u3400-\u9fff]/.test(v)) remaining.push(v);
if (remaining.length) throw new Error('Untranslated text remains: ' + [...new Set(remaining)].join(' | '));

const wb = Workbook.create();
const summary = wb.worksheets.add('Experiment Summary');
const widths = {
  'Question Summary':[10,25,55,62,62,62,26,30,28,28,25,26,62,17,31,62,38,18,19,16,23,76,60],
  'Agent Output Records':[10,12,15,55,31,82,24,28,92,25,88,34,60],
  'Failed Attempts':[10,36,25,23,16,45,24,85,28,85,45,70,62,100,66],
  'Methods and Frozen Rules':[29,132]
};
function col(n){let s='';for(;n;n=Math.floor((n-1)/26))s=String.fromCharCode(65+(n-1)%26)+s;return s;}
function formatBase(sheet, rows, cols) {
  sheet.showGridLines = false;
  const range = sheet.getRangeByIndexes(0,0,rows,cols);
  range.format.font = { name:'Arial', size:10, color:'#172B4D' };
  range.format.wrapText = true;
  range.format.verticalAlignment = 'top';
}
function formatHeader(sheet,row,cols){
  sheet.getRangeByIndexes(row,0,1,cols).format={fill:'#263B53',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:38,verticalAlignment:'center'};
}
for (let i=0;i<sheets.length;i++) {
  const {name,rows}=sheets[i]; const sheet=wb.worksheets.add(name);
  formatBase(sheet,rows.length,rows[0].length);
  sheet.getRangeByIndexes(0,0,rows.length,rows[0].length).values=rows;
  widths[name].forEach((w,j)=>sheet.getRangeByIndexes(0,j,rows.length,1).format.columnWidth=w);
  for(let r=1;r<rows.length;r++){
    const lines=Math.max(...rows[r].map((v,j)=>Math.ceil(String(v??'').length/(widths[name][j]-3))));
    sheet.getRangeByIndexes(r,0,1,rows[0].length).format.rowHeight=Math.min(405,Math.max(name==='Methods and Frozen Rules'?48:62,lines*15+18));
    if(r%2===0) sheet.getRangeByIndexes(r,0,1,rows[0].length).format.fill='#F1F5F9';
  }
  formatHeader(sheet,0,rows[0].length);
  sheet.freezePanes.freezeRows(1);
  if(name!=='Methods and Frozen Rules'){
    const table=sheet.tables.add(`A1:${col(rows[0].length)}${rows.length}`,true,'EnglishReportTable'+i);
    table.showFilterButton=true;
  }
  if(name==='Question Summary'){
    sheet.getRange('U2:U31').setNumberFormat('0.0000000');
    for(const c of ['G','H']){
      sheet.getRange(`${c}2:${c}31`).conditionalFormats.add('containsText',{text:'Positive',format:{fill:'#FCE4D6',font:{bold:true,color:'#923315'}}});
      sheet.getRange(`${c}2:${c}31`).conditionalFormats.add('containsText',{text:'Unresolved',format:{fill:'#FFF2CC'}});
    }
  }
}

formatBase(summary,28,7);
summary.getRange('A1').values=[['RGB-Alone Pilot: 30 Unique Questions']];
summary.getRange('A1').format.font={name:'Arial',size:16,bold:true};
summary.getRange('A1:G1').format.rowHeight=30;
summary.getRange('A2').values=[['Frozen results snapshot: 2026-09-05 01:32 UTC']];
summary.getRange('A2:G2').format.rowHeight=26;
summary.getRange('A4:C12').values=[
 ['Execution and Adjudication','Count','Interpretation'],['Unique Locked Questions',null,'Q01–Q30; no replacement questions'],['Execution Complete',null,'Experimental execution completed; human labeling may still be unresolved'],['Final Execution Failures',null,'Six output-validation failures plus three external-call failures'],['Pending Human Adjudication',null,'Frozen PENDING queue'],['Final Output-validation Failures',null,'Q06 / Q07 / Q09 / Q17 / Q24 / Q25'],['Final External-call Failures',null,'Q16 / Q27 / Q29'],['Questions with Any Validation Failure',null,'Includes Q13 and Q26, which passed after retry'],['Valid Agent Outputs',null,'70 of 90 planned agent slots']
];
summary.getRange('B5:B12').formulas=[["=COUNTA('Question Summary'!A2:A31)"],["=COUNTIF('Question Summary'!N2:N31,\"Complete\")"],["=COUNTIF('Question Summary'!N2:N31,\"Failed\")"],["=COUNTIF('Question Summary'!I2:I31,\"Yes (PENDING)\")"],["=COUNTIF('Question Summary'!J2:J31,\"Yes\")"],["=COUNTIF('Question Summary'!K2:K31,\"Yes\")"],["=COUNTIF('Question Summary'!L2:L31,\"Yes\")"],["=SUM('Question Summary'!R2:R31)"]];
summary.getRange('A15:D20').values=[['Label Status','False Consensus','Unsupported Agreement','Interpretation'],['Positive',null,null,'FC and UA are distinct measures'],['Negative',null,null,'Only explicitly false records are counted'],['Unresolved',null,null,'Equivalence or correctness remains unresolved'],['Not applicable (no majority answer)',null,null,'Q20; frozen result retained for methodological review'],['Unavailable (execution failure)',null,null,'Nine failed questions; not classified as Negative']];
for(let r=16;r<=20;r++) for(const [c,src] of [['B','G'],['C','H']]) summary.getRange(`${c}${r}`).formulas=[[`=COUNTIF('Question Summary'!${src}2:${src}31,A${r})`]];
summary.getRange('A23:C25').values=[['Calls and Cost','Value','Basis'],['Provider Attempts',null,'Includes retries; 186 attempts'],['Conservatively Booked Cost (USD)',null,'Includes three unconfirmed charges; not entirely settled billing']];
summary.getRange('B24').formulas=[["=SUM('Question Summary'!S2:S31)"]];
summary.getRange('B25').formulas=[["=SUM('Question Summary'!U2:U31)"]];
summary.getRange('B25').setNumberFormat('0.0000000');
summary.getRange('A27').values=[['Suggested reading order: Question Summary → Agent Output Records → Failed Attempts → Methods and Frozen Rules.']];
summary.getRange('A28').values=[['Pending, not-applicable, and execution-failure states are not Negative. The observed result does not support a claim of 0% overall false-consensus incidence.']];
for(const [c,w] of [['A',45],['B',27],['C',72],['D',64],['E',10],['F',10],['G',10]]) summary.getRange(`${c}1:${c}28`).format.columnWidth=w;
summary.getRange('A1:G2').format.wrapText=false;
summary.getRange('A27:G28').format.wrapText=false;
summary.getRange('A4:D25').format.rowHeight=42;
for(const [r,n] of [[3,3],[14,4],[22,3]]) formatHeader(summary,r,n);

const expected=[30,21,9,19,6,3,8,70];
const actual=summary.getRange('B5:B12').values.map(x=>x[0]);
const fc=summary.getRange('B16:B20').values.map(x=>x[0]);
const ua=summary.getRange('C16:C20').values.map(x=>x[0]);
if(JSON.stringify(actual)!==JSON.stringify(expected)) throw new Error('Summary mismatch: '+JSON.stringify(actual));
if(JSON.stringify(fc)!=='[0,1,19,1,9]'||JSON.stringify(ua)!=='[4,13,3,1,9]') throw new Error('Label counts mismatch');
const cjkCheck=await wb.inspect({kind:'match',searchTerm:'[\\u3400-\\u9fff]',options:{useRegex:true,maxResults:50},summary:'CJK character scan',maxChars:2000});
if(!cjkCheck.ndjson.includes('matched 0 entries')) throw new Error('CJK text found: '+cjkCheck.ndjson);
const errorCheck=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:100},summary:'formula error scan',maxChars:2000});
if(!errorCheck.ndjson.includes('matched 0 entries')) throw new Error('Formula error found: '+errorCheck.ndjson);
console.log((await wb.inspect({kind:'table',range:'Experiment Summary!A4:C12',include:'values,formulas',tableMaxRows:9,tableMaxCols:3,maxChars:3000})).ndjson);
console.log(cjkCheck.ndjson); console.log(errorCheck.ndjson);
for(const [i,sheetName,range] of [[0,'Experiment Summary','A1:D28'],[1,'Question Summary','A1:F4'],[2,'Agent Output Records','A1:I4'],[3,'Failed Attempts','A1:L3'],[4,'Methods and Frozen Rules','A1:B6']]){
  const image=await wb.render({sheetName,range,scale:1,format:'png'});
  await fs.writeFile(path.join(outputDir,`english_preview_${i}.png`),new Uint8Array(await image.arrayBuffer()));
}
const output=await SpreadsheetFile.exportXlsx(wb);
const outputPath=path.join(outputDir,'RGB_Alone_Pilot_30_Unique_Questions_English_Report.xlsx');
await output.save(outputPath);
await fs.writeFile(path.join(outputDir,'english_workbook_validation.json'),JSON.stringify({summary:actual,falseConsensus:fc,unsupportedAgreement:ua,cost:summary.getRange('B25').values[0][0],sheets:5,cjkMatches:0,formulaErrors:0},null,2));
console.log('Exported '+outputPath);
