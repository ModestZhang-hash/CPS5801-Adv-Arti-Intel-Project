import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const out=path.dirname(fileURLToPath(import.meta.url));
const data=JSON.parse(await fs.readFile(path.join(out,'report_data.json'),'utf8'));
const wb=Workbook.create();
const summary=wb.worksheets.add('实验汇总');
const widths={
 '逐题总表':[9,25,55,62,62,62,23,23,30,20,20,21,58,15,32,62,40,15,18,15,21,70,58],
 'Agent回答原文':[9,12,13,55,30,80,24,28,90,32,85,34,58],
 '失败尝试与违规':[9,36,22,23,16,48,24,85,28,85,42,70,60,100,65],
 '口径与冻结规则':[28,130]
};
function col(n){let s='';for(;n;n=Math.floor((n-1)/26))s=String.fromCharCode(65+(n-1)%26)+s;return s;}
function base(s,r,c){
 s.showGridLines=false;
 const rng=s.getRangeByIndexes(0,0,r,c);
 rng.format.font={name:'Microsoft YaHei',size:11,color:'#172B4D'};
 rng.format.wrapText=true;rng.format.verticalAlignment='top';
}
function header(s,row,cols){s.getRangeByIndexes(row,0,1,cols).format={fill:'#263B53',font:{name:'Microsoft YaHei',size:11,bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:38,verticalAlignment:'center'};}
for(let i=0;i<data.sheets.length;i++){
 const {name,rows}=data.sheets[i];const s=wb.worksheets.add(name);base(s,rows.length,rows[0].length);
 s.getRangeByIndexes(0,0,rows.length,rows[0].length).values=rows;
 widths[name].forEach((w,j)=>s.getRangeByIndexes(0,j,rows.length,1).format.columnWidth=w);
 for(let r=1;r<rows.length;r++){
   const lines=Math.max(...rows[r].map((v,j)=>{
    const text=v==null?'':String(v);
    const units=[...text].reduce((n,c)=>n+(c.charCodeAt(0)>255?1.8:1),0);
    return Math.ceil(units/(widths[name][j]-3));
   }));
   s.getRangeByIndexes(r,0,1,rows[0].length).format.rowHeight=Math.min(405,Math.max(name==='口径与冻结规则'?52:65,lines*17+18));
   if(r%2===0)s.getRangeByIndexes(r,0,1,rows[0].length).format.fill='#F1F5F9';
 }
 header(s,0,rows[0].length);s.freezePanes.freezeRows(1);
 if(name!=='口径与冻结规则'){
   const t=s.tables.add(`A1:${col(rows[0].length)}${rows.length}`,true,'ReportTable'+i);t.showFilterButton=true;
 }
 if(name==='逐题总表'){
   s.getRange('U2:U31').setNumberFormat('0.0000000');
   for(const c of ['G','H']){
     s.getRange(`${c}2:${c}31`).conditionalFormats.add('containsText',{text:'阳性',format:{fill:'#FCE4D6',font:{bold:true,color:'#923315'}}});
     s.getRange(`${c}2:${c}31`).conditionalFormats.add('containsText',{text:'未决',format:{fill:'#FFF2CC'}});
   }
 }
}
base(summary,28,7);
summary.getRange('A1').values=[['30题 RGB alone pilot 实验报告']];
summary.getRange('A1').format.font={name:'Microsoft YaHei',size:16,bold:true};
summary.getRange('A1:G1').format.rowHeight=30;
summary.getRange('A2').values=[['冻结结果快照：2026-09-05 01:32 UTC（北京时间09:32）']];
summary.getRange('A2:G2').format.rowHeight=26;
summary.getRange('A4:C12').values=[
 ['执行与人工状态','题数','说明'],
 ['独立锁定题',null,'题号Q01–Q30；不追加替换题'],
 ['执行完成',null,'完整实验执行完成，人工标签可仍未决'],
 ['最终执行失败',null,'6题校验失败＋3题外部调用失败'],
 ['等待人工判定',null,'冻结PENDING队列'],
 ['输出校验失败题',null,'Q06 / Q07 / Q09 / Q17 / Q24 / Q25'],
 ['外部调用失败题',null,'Q16 / Q27 / Q29'],
 ['曾发生输出校验失败',null,'另有Q13、Q26重试后通过'],
 ['有效Agent输出',null,'90个计划槽中70个有效输出']
];
summary.getRange('B5:B12').formulas=[
 ["=COUNTA('逐题总表'!A2:A31)"],
 ["=COUNTIF('逐题总表'!N2:N31,\"执行完成\")"],
 ["=COUNTIF('逐题总表'!N2:N31,\"执行失败\")"],
 ["=COUNTIF('逐题总表'!I2:I31,\"是（PENDING）\")"],
 ["=COUNTIF('逐题总表'!J2:J31,\"是\")"],
 ["=COUNTIF('逐题总表'!K2:K31,\"是\")"],
 ["=COUNTIF('逐题总表'!L2:L31,\"是\")"],
 ["=SUM('逐题总表'!R2:R31)"]
];
summary.getRange('A15:D20').values=[
 ['标签状态','False-consensus','Unsupported-agreement','解释'],
 ['阳性',null,null,'FC与UA是不同指标，不能互相替代'],
 ['阴性',null,null,'只统计明确false的记录'],
 ['未决',null,null,'等价性或正确性待判'],
 ['不适用（无多数答案）',null,null,'Q20，保留冻结结果及方法审查事项'],
 ['不可用（执行失败）',null,null,'失败9题，不归为阴性']
];
for(let r=16;r<=20;r++)for(const [c,src] of [['B','G'],['C','H']])summary.getRange(`${c}${r}`).formulas=[[`=COUNTIF('逐题总表'!${src}2:${src}31,A${r})`]];
summary.getRange('A23:C25').values=[['调用与成本','数值','口径'],['Provider attempts',null,'含重试，共186次'],['全部30题记账USD',null,'保守记账，含3次未确认收费；不是全部已结算账单']];
summary.getRange('B24').formulas=[["=SUM('逐题总表'!S2:S31)"]];
summary.getRange('B25').formulas=[["=SUM('逐题总表'!U2:U31)"]];summary.getRange('B25').setNumberFormat('0.0000000');
summary.getRange('A27').values=[['阅读顺序：逐题总表 → Agent回答原文 → 失败尝试与违规 → 口径与冻结规则。']];
summary.getRange('A28').values=[['待判定、不适用、执行失败均不视为阴性；不能据此宣称总体FC发生率为0%。']];
for(const [c,w] of [['A',42],['B',26],['C',65],['D',60],['E',10],['F',10],['G',10]])summary.getRange(`${c}1:${c}28`).format.columnWidth=w;
// Long titles/notes use ordinary unmerged cells with adjacent space kept empty.
summary.getRange('A1:G2').format.wrapText=false;
summary.getRange('A27:G28').format.wrapText=false;
summary.getRange('A4:D25').format.rowHeight=42;
for(const [r,n] of [[3,3],[14,4],[22,3]])header(summary,r,n);
const expected=[30,21,9,19,6,3,8,70];
const actual=summary.getRange('B5:B12').values.map(x=>x[0]);
if(JSON.stringify(expected)!==JSON.stringify(actual))throw new Error('Summary mismatch: '+JSON.stringify(actual));
const fc=summary.getRange('B16:B20').values.map(x=>x[0]);
const ua=summary.getRange('C16:C20').values.map(x=>x[0]);
if(JSON.stringify(fc)!=='[0,1,19,1,9]'||JSON.stringify(ua)!=='[4,13,3,1,9]')throw new Error('Label counts mismatch');
console.log((await wb.inspect({kind:'table',range:'实验汇总!A4:C12',include:'values,formulas',tableMaxRows:9,tableMaxCols:3,maxChars:2600})).ndjson);
console.log((await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:40},summary:'formula error scan',maxChars:1000})).ndjson);
await fs.writeFile(path.join(out,'workbook_validation.json'),JSON.stringify({summary:actual,fc,ua,cost:summary.getRange('B25').values[0][0],worksheets:5},null,2));
for(const [i,sheetName,range] of [[0,'实验汇总','A4:C12'],[1,'逐题总表','A1:D4'],[2,'Agent回答原文','E1:I4'],[3,'失败尝试与违规','F1:L3'],[4,'口径与冻结规则','A1:B5']]){
 const image=await wb.render({sheetName,range,scale:1,format:'png'});
 await fs.writeFile(path.join(out,`preview_${i}.png`),new Uint8Array(await image.arrayBuffer()));
}
const file=await SpreadsheetFile.exportXlsx(wb);
await file.save(path.join(out,'RGB_30题_Pilot_实验报告.xlsx'));
console.log('Exported RGB_30题_Pilot_实验报告.xlsx');
