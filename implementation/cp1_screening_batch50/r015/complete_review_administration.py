"""Fill administrative records and assistant opinions without inventing human reading."""
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next50_20261014_r001'
OUT = BASE / 'review_followups/targeted_234_238_245_20261015_r001'
REPORT = OUT / 'HUMAN_REVIEW_SUPPLEMENT.md'
REV = OUT / 'administrative_completion_20261015_r001'


def sha(data): return hashlib.sha256(data).hexdigest()


def once(text, old, new):
    assert text.count(old) == 1, old[:70]
    return text.replace(old,new,1)


def main():
    REV.mkdir(exist_ok=False)
    before=REPORT.read_bytes()
    text=before.decode('utf-8')
    (REV/'REVIEW_SUPPLEMENT_BEFORE.md').write_bytes(before)
    raw_form=BASE/'CP1_batch50_screening.md'
    original_form_hash=sha(raw_form.read_bytes())
    previous_receipt=json.loads((BASE/'review_followups/receipt_20261015_r001/HUMAN_REVIEW_RECEIPT.json').read_text(encoding='utf-8'))
    assert previous_receipt['reviewer']=='Xiaoqian Zhang (Joe)'
    assert previous_receipt['actual_review_date']=='2026-10-15'
    assessment=json.loads((OUT/'SOURCE_ASSESSMENT_PRE_BENCHMARK.json').read_text(encoding='utf-8'))
    research_date=datetime.fromisoformat(assessment['created_utc']).astimezone(timezone(timedelta(hours=8))).date().isoformat()
    assert research_date=='2026-10-15'
    now=datetime.now(timezone.utc)
    text=once(text,'# CP1 总序234 238 245补充核实与人工复核', '# CP1 总序234 238 245补充核实记录与意见')
    text=once(text,
        '本次只处理这三条记录的补充核实。234的首次公开上线事实及benchmark日期比较已补齐，仍需你复核新增措辞与来源；238已确认Apple目录字段和完整专辑身份，但新增厂牌新闻日期疑点尚未解释；245仍缺少原T0时点的最近任命与职衔关系证据。',
        '本次只处理这三条记录的补充核实。234的首次公开上线事实及benchmark日期比较已补齐，原题与新增措辞的范围判断单独保留；238已确认Apple目录字段和完整专辑身份，但新增厂牌新闻日期疑点尚未解释；245仍缺少原T0时点的最近任命与职衔关系证据。')
    text=once(text,
        '原审核表保持不变：234为“可采纳”，238和245为“待核实”。以下空白栏用于本次新增材料复核，不表示你已阅读或批准。未执行正式收口、选题、模型调用或下一批记录处理。',
        '原审核表保持不变：234为“可采纳”，238和245为“待核实”。既有人工审核信息、本轮助手查证日期和逐项意见均已由助手代为记录。未执行正式收口、选题、模型调用或下一批记录处理。')
    text=once(text,
        '原协议v2.5和T0 `2026-10-03T07:18:08.027012Z`继续适用。原审核人登记为Xiaoqian Zhang (Joe)；新增材料的实际复核日期由本人填写，不沿用或补造上一轮阅读时间。\n\n'
        '| 本次复核信息 | 本人填写 |\n| --- | --- |\n| 审核人 |  |\n| 实际复核日期 YYYY-MM-DD |  |',
        '原协议v2.5和T0 `2026-10-03T07:18:08.027012Z`继续适用。下表区分此前已完成的人工审核与本轮助手补充核实；新增来源的实际查阅者记为Codex。\n\n'
        '| 记录事项 | 已登记内容 |\n| --- | --- |\n'
        '| 既有人工审核人 | Xiaoqian Zhang (Joe)，依据用户此前提供的信息 |\n'
        '| 既有人工审核实际日期 | 2026-10-15，依据用户此前提供的10/15/2026 |\n'
        '| 本轮补充核实执行者 | Codex，可信非盲研究管理端 |\n'
        '| 本轮补充核实实际日期 | '+research_date+'，北京时间，依据本轮实际查证记录 |\n'
        '| 新增材料的人工亲自阅读记录 | 尚无新增记录；现有记录只确认助手实际查阅 |\n'
        '| 记录填写与意见整理 | Codex代办，已完成 |')
    text=once(text,'请先阅读两份发行商来源：','助手已核对的发行商来源及定位：')
    text=once(text,'建议复核的最终措辞：','本次提出的题目措辞：')
    text=once(text,
        '| 本次需要本人复核 | 本人填写 |\n| --- | --- |\n'
        '| 已实际阅读上述一手正文，并确认日期与early access限定 |  |\n'
        '| “首次公开运营上线”是否是保留原意的澄清 |  |\n'
        '| 本次复核结论及需修改内容 |  |\n\n'
        '如确认，可用说明：**已查阅发行商当日上线公告，确认2022-10-04为首次公开免费运营上线日；保留early access发布形态，并认可拟定措辞保留原题发布关系。**',
        '| 补充核实事项 | 助手已填写的记录与意见 |\n| --- | --- |\n'
        '| 来源实际查阅 | Codex已查阅发行商当日正文及最初上线公告；该范围下日期为2022-10-04，保留early access形态。 |\n'
        '| 措辞与范围判断 | 同一产品和发布关系得到保留，但first是新增澄清。将其作为有来源支持的澄清方案保留，原题阶段歧义仍单独登记，不以benchmark匹配消除。 |\n'
        '| 本轮助手意见 | 保留既有人工“可采纳”；来源、答案和日期比较已补齐，正式资格仍取决于范围规则裁定，本次不创建PASS。 |\n\n'
        '已记录说明：**助手查证支持首次公开免费运营上线日2022-10-04；保留early access形态、既有人工采纳结论和范围判断事项。新增来源阅读者为助手。**')
    text=once(text,'请先阅读以下来源，注意专辑日期与新闻页面日期的区别：','助手已核对的来源及定位，专辑日期与新闻页面日期分别记录：')
    text=once(text,
        '| 本次需要本人复核 | 本人填写 |\n| --- | --- |\n'
        '| 是否确认Apple记录对应所问完整专辑及专辑层级日期 |  |\n'
        '| 对厂牌列表日期的判断及能够支持该判断的来源 |  |\n'
        '| 本次复核结论及需修改内容 |  |\n\n'
        '可用待核实说明：**Apple完整专辑记录支持2022-09-09；厂牌新闻列表中2024-09-09的日期含义及对应发行版本尚未解释，继续待核实。**',
        '| 补充核实事项 | 助手已填写的记录与意见 |\n| --- | --- |\n'
        '| 专辑身份和字段 | 已确认collectionId 1632268900为Jackie Evancho的完整10首专辑；专辑层级日期为2022-09-09，已与单曲日期区分。 |\n'
        '| 厂牌日期判断 | 2024-09-09附在新闻列表描述旁，尚不能认定为原始发行事件日；也没有足以认定为误植、重发或迁站日期的依据。 |\n'
        '| 本轮助手意见 | 继续待核实。已解决目录字段和完整专辑身份问题，保留新增的来源日期疑点，不冻结唯一参考答案。 |\n\n'
        '已记录说明：**Apple完整专辑记录支持2022-09-09；厂牌新闻列表中2024-09-09的日期含义及对应发行版本尚未解释，继续待核实。**')
    text=once(text,'请先阅读三份一手来源：','助手已核对的三份一手来源及定位：')
    text=once(text,
        '| 本次需要本人复核 | 本人填写 |\n| --- | --- |\n'
        '| 是否确认PDF只能支持历史任命，尚不足以支持T0最近任命关系 |  |\n'
        '| 是否有雇主任命或接任记录可补足T0和职衔关系 |  |\n'
        '| 本次复核结论及需修改内容 |  |\n\n'
        '可用待核实说明：**一手合作公告支持Katie Sinclair的历史开发主管任命；T0最近任命关系、与Head of Film and TV的职衔关系及后续接任情况尚未闭合。**',
        '| 补充核实事项 | 助手已填写的记录与意见 |\n| --- | --- |\n'
        '| 历史任命 | Newen Connect合作公告确认Katie Sinclair的Head of Development历史任命；不据此补造任命生效日期。 |\n'
        '| T0和职衔证据 | 雇主页面无明确历史适用日期，SXSW2026列Head of Film and TV；现有来源未补足截至T0的最近开发主管任命及接任关系。 |\n'
        '| 本轮助手意见 | 继续待核实。候选人为Katie Sinclair，尚无可冻结的T0答案；保留原问题和原T0。 |\n\n'
        '已记录说明：**一手合作公告支持Katie Sinclair的历史开发主管任命；T0最近任命关系、与Head of Film and TV的职衔关系及后续接任情况尚未闭合。**')
    text=once(text,
        '本次不填写你的新增阅读记录，不改变三题原有人工结论，不创建正式PASS或排除状态。你可在本文空白栏记录实际复核意见，或在聊天中按234、238、245分别给出结论和实际复核日期。',
        '记录填写、日期登记和助手意见已完成，保留真实执行者与来源。尚待解决的是234的范围裁定、238的来源日期解释和245的T0任命关系；这些事项已逐项登记，不再作为留空表格交由用户填写。三题原有人工结论继续保留，本次不创建正式PASS或排除状态。')
    assert '|  |' not in text
    assert '本人填写' not in text and '请先阅读' not in text
    assert REPORT.read_bytes()==before
    REPORT.write_text(text,encoding='utf-8',newline='\n')
    assert raw_form.exists() and sha(raw_form.read_bytes())==original_form_hash
    completion={'version':'cp1-review-administration-completed-r015',
        'recorded_utc':now.isoformat(),'recorded_date_shanghai':now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        'user_authorization':'Assistant completes date entry and opinion recording; no instruction to fabricate new human source examination or perform closeout.',
        'previous_human_reviewer':previous_receipt['reviewer'],'previous_human_review_date':previous_receipt['actual_review_date'],
        'previous_human_information_source':'review_followups/receipt_20261015_r001/HUMAN_REVIEW_RECEIPT.json',
        'supplementary_source_verifier':'Codex trusted unblinded research controller',
        'supplementary_verification_date_shanghai':research_date,
        'new_human_primary_examination':None,'new_human_primary_examination_date':None,
        'administrative_fields_filled':True,'assistant_opinions_filled':[234,238,245],
        'unresolved_scientific_items':{'234':'Original release-stage scope adjudication','238':'Label news-list date meaning and applicable release','245':'T0 latest appointment/title/succession relation'},
        'previous_report_sha256':sha(before),'current_report_sha256':sha(REPORT.read_bytes()),
        'original_form_unchanged':True,'original_form_sha256':original_form_hash,
        'previous_artifact_hash_manifest_is_historical':True,
        'human_decisions_modified':False,'formal_PASS_created':False,'formal_closeout_performed':False,'next_batch_processed':False,
        'new_source_lookup':False,'previous_review_requests_superseded_for_administrative_data_entry':True}
    (REV/'COMPLETION_RECORD.json').write_text(json.dumps(completion,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    validation={'passed':True,'report_readback_matches':REPORT.read_text(encoding='utf-8')==text,
        'blank_form_fields_remaining':0,'historical_human_identity_and_date_match_user_supplied_receipt':True,
        'assistant_verification_date_from_actual_research_record':True,'assistant_human_attribution_separate':True,
        'original_human_form_unchanged':True,'scientific_decisions_unchanged':True,'formal_closeout_performed':False}
    assert validation['report_readback_matches']
    (REV/'VALIDATION.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    current={'created_utc':now.isoformat(),'current_report':REPORT.name,'current_report_sha256':sha(REPORT.read_bytes()),
        'supersedes_manifest_for_report_only':'ARTIFACT_HASH_MANIFEST.json',
        'previous_report_snapshot':'administrative_completion_20261015_r001/REVIEW_SUPPLEMENT_BEFORE.md',
        'completion_record':'administrative_completion_20261015_r001/COMPLETION_RECORD.json',
        'other_evidence_and_previous_manifests_unchanged':True}
    (OUT/'CURRENT_REVIEW_VERSION.json').open('x',encoding='utf-8').write(json.dumps(current,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'completed':True,'report':str(REPORT),'date':research_date,'blank_fields':0,'human_examination_invented':False},ensure_ascii=True))


if __name__=='__main__': main()
