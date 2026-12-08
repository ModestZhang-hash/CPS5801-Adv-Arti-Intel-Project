from pathlib import Path

# Current Markdown workflow supersedes this historical writer.
if (Path(__file__).resolve().parents[3] / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/REVIEW_WORKFLOW.json').exists():
    raise SystemExit('Historical writer disabled; preserve human Markdown and use r003/review_workflow.py.')

p = Path('implementation/cp1_screening_batch50/r001/build_workbook.mjs')
s = p.read_text(encoding='utf-8')
anchor = 'const hn=humanRows.length+5;'
assert anchor in s and 'const extraHeaders=' not in s
s = s.replace(anchor, "const extraHeaders=['答案类型','必需命题','benchmark组件映射','benchmark比较说明','快照许可状态','本人直接查阅原始来源','冲突处理说明','全部排除理由','执行文本不泄露答案'];\nfor(const row of humanRows)row.push(...Array(extraHeaders.length).fill(null));\n" + anchor)
s = s.replace("'补充说明','记录完整性'],humanRows,", "'补充说明','记录完整性',...extraHeaders],humanRows,")
s = s.replace('26,48,26]);', '26,48,26,23,58,58,58,28,26,58,42,26]);', 1)
s = s.replace("h.getRange(`E6:AE${hn}`).format.fill='#FFF4D5';", "h.getRange(`E6:AE${hn}`).format.fill='#FFF4D5';h.getRange(`AG6:AO${hn}`).format.fill='#FFF4D5';\nh.getRange(`AK6:AK${hn}`).dataValidation={rule:{type:'list',values:['PERMITTED_CAPTURE','COPY_NOT_PERMITTED']}};\nfor(const cc of ['AL','AO'])h.getRange(`${cc}6:${cc}${hn}`).dataValidation={rule:{type:'list',values:['YES','NO']}};\nfor(const cc of ['F','G','R'])h.getRange(`${cc}6:${cc}${hn}`).setNumberFormat('yyyy-mm-dd hh:mm:ss\" UTC\"');")
s = s.replace('AD${r}<>"",E${r}<>""', 'AD${r}<>"",AN${r}<>"",E${r}<>""')
s = s.replace('OR(LEN(U${r})=64,AND(LEFT(T${r},11)="LIMITATION:",LEN(T${r})>20))', 'OR(AND(AK${r}="PERMITTED_CAPTURE",LEN(U${r})=64),AND(AK${r}="COPY_NOT_PERMITTED",U${r}="",LEFT(T${r},11)="LIMITATION:",LEN(T${r})>20))')
s = s.replace('OR(AC${r}="U",AC${r}="H")),"已完成"', 'OR(AC${r}="U",AC${r}="H"),AG${r}<>"",AH${r}<>"",AI${r}<>"",AJ${r}<>"",AL${r}="YES",AM${r}<>"",AO${r}="YES",RIGHT(A${r},13)<>"#NO_COMPONENT",COUNTIFS(\'首批50条\'!$B$6:$B$55,B${r},\'首批50条\'!$F$6:$F$55,"EXCLUDED_PRE_RUN")=0),"已完成"')
s = s.replace('黄色字段供实际审阅填写。无法保存快照时，T列以 LIMITATION: 开头说明实际限制；否则必须填写64位快照哈希。', '本人查阅来源后填写黄色字段；共用时间只记一次。快照须有许可和哈希，禁止复制时注明 LIMITATION:。右侧AG–AO补齐协议字段。')
s = s.replace("['版本与人工筛查状态','待确认/待审阅','尚无选题、实验或IAA完成记录']", "['版本与人工筛查状态','内容等价/待人工审阅','历史与当前版本仅有段落换行差异']")
s = s.replace("['v2.5版本绑定','当前 1606d900…；历史 f3e94237…','负责人确认获批附件，保留差异记录']", "['v2.5版本复核','当前 1606d900…；历史 f3e94237…','已重建历史哈希：仅4个换行差异']")
s = s.replace('本批参考时间已记录，版本绑定待确认', '本批参考时间已记录，v2.5内容等价已核验')
s = s.replace("const savedHumanRow=h.getRange('A6:AF6').values;", "const savedHumanRow=h.getRange('A6:AO6').values;")
s = s.replace("h.getRange('AD6').values=[['AMBIGUOUS_SCOPE']];wb.recalculate();", "h.getRange('AD6').values=[['AMBIGUOUS_SCOPE']];h.getRange('AN6').values=[['AMBIGUOUS_SCOPE']];wb.recalculate();")
s = s.replace("h.getRange('AD6').clear({applyTo:'contents'});wb.recalculate();", "h.getRange('AD6').clear({applyTo:'contents'});h.getRange('AN6').clear({applyTo:'contents'});wb.recalculate();")
s = s.replace("h.getRange('U6').values=[['a'.repeat(64)]];wb.recalculate();", "h.getRange('AG6:AO6').values=[['Synthetic entity','Synthetic required proposition','Synthetic direct benchmark mapping','Synthetic match rationale','PERMITTED_CAPTURE','YES','Synthetic no conflict',null,'YES']];\nh.getRange('U6').values=[['a'.repeat(64)]];wb.recalculate();")
s = s.replace("h.getRange('U6').clear({applyTo:'contents'});h.getRange('T6').values=", "h.getRange('U6').clear({applyTo:'contents'});h.getRange('AK6').values=[['COPY_NOT_PERMITTED']];h.getRange('T6').values=")
s = s.replace("h.getRange('A6:AE6').values=[savedHumanRow[0].slice(0,31)];wb.recalculate();", "for(const cc of ['AG','AH','AI','AJ','AL','AM','AO']){\n const saved=h.getRange(cc+'6').values;h.getRange(cc+'6').clear({applyTo:'contents'});wb.recalculate();\n if(h.getRange('AF6').values[0][0]!=='PASS记录不完整')throw new Error('Required protocol field missing: '+cc);\n h.getRange(cc+'6').values=saved;\n}\nh.getRange('A6:AE6').values=[savedHumanRow[0].slice(0,31)];h.getRange('AG6:AO6').values=[savedHumanRow[0].slice(32)];wb.recalculate();")
s = s.replace('complete_PASS_recalculation:true,synthetic_edits_restored:true', 'complete_PASS_recalculation:true,required_protocol_fields_guard:true,synthetic_edits_restored:true')
s = s.replace("['人工审阅','A1:I9']", "['人工审阅','A1:I9']")
anchor = 'const xlsx=await SpreadsheetFile.exportXlsx(wb);'
s = s.replace(anchor, "const extraPreview=await wb.render({sheetName:'人工审阅',range:'AF5:AO9',scale:1,format:'png'});\nawait fs.writeFile(path.join(out,'preview_human_required_fields.png'),new Uint8Array(await extraPreview.arrayBuffer()));\n" + anchor)
p.write_text(s, encoding='utf-8')
print('Extended nine required fields and matching workflow checks.')
