"""Append source recheck for record305; preserve all earlier human receipts."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
FOLLOWUP = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001/review_followups/pending13_20261022_r001"
OUT = FOLLOWUP / "source_rechecks/record305_20261023_r001"
FORM = FOLLOWUP / "CP1_pending13_re_review.md"
UID = "rgb:en_refine:162#c001"
PRIOR = FOLLOWUP / "human_review_receipts/record305_20261023_r001/HUMAN_REVIEW_RECEIPT.json"
ARCHIVE_URL = "https://web.archive.org/web/20220925075434/https://www.313presents.com/events/detail/motorcity-cage-night-xii"
RESULT_URL = "https://www.michigan.gov/lara/bureau-list/ucc/unarmed-combat-commission-events/2022/11/18/-/media/ABA50A3DCC474D9998580352E82DF4E2.ashx"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, data):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")

def main():
    now = datetime.now(timezone.utc)
    before = FORM.read_bytes()
    prior = json.loads(PRIOR.read_text(encoding="utf-8-sig"))
    assert sha(before) == prior["form_sha256_after"], "Preserve any intervening human edits."
    preservation = json.loads((OUT / "PRESERVATION_BEFORE_RECHECK.json").read_text(encoding="utf-8"))
    baseline = {entry["path"]: entry["sha256"] for entry in preservation["files"]}
    assert all(sha((ROOT / path).read_bytes()) == digest for path, digest in baseline.items()), "Historical drift: stop without updating form."
    regulator = json.loads((OUT / "regulator/FINDINGS.json").read_text(encoding="utf-8"))
    ticketing = json.loads((OUT / "ticketing/FINDINGS.json").read_text(encoding="utf-8"))
    archive = json.loads((OUT / "ticketing/HTTP_ARCHIVE_SUMMARY.json").read_text(encoding="utf-8"))
    assert len(archive) == 2
    for entry in archive:
        body = OUT / "ticketing" / entry["body_path"]
        text_path = OUT / "ticketing" / entry["text_path"]
        assert entry["http_status"] == 200
        assert sha(body.read_bytes()) == entry["response_sha256"]
        assert sha(text_path.read_bytes()) == entry["text_sha256"]
        extracted = text_path.read_text(encoding="utf-8-sig")
        assert "MotorCity Cage Night XII" in extracted
        assert "Friday, November 18, 2022" in extracted
        assert "Sound Board at MotorCity Casino Hotel" in extracted
    result_source = regulator["sources"][0]
    result_pdf = OUT / "regulator/LARA_RESULT_20221118.pdf"
    assert sha(result_pdf.read_bytes()) == result_source["source_response_sha256"]
    assert result_source["http_status"] == 200
    assert regulator["verified_regulator_event"]["actual_date"] == "2022-11-18"
    note = (
        "用户先前申报可采纳，给定日期November 18, 2022（2022-11-18）；审核人：Xiaoqian Zhang (Joe)，"
        "先前申报的实际审核日期：2026-10-23。用户随后澄清无法提供具体参考链接，要求助手进一步核实。"
        "助手已新增313官方历史活动页及密歇根州监管赛果，联合支持该日期；Night XII与Fights 12"
        "的对应依据为同届次、同日和同场馆。上述新来源尚待用户实际查阅并确认，不把先前回复视为已审阅新证据，未建立正式PASS。"
    )
    block_pattern = r"(<!-- cp1-review-unit: " + re.escape(UID) + r" -->\s*)(.*?)(<!-- /cp1-review-unit -->)"
    decoded = before.decode("utf-8-sig")
    found = list(re.finditer(block_pattern, decoded, re.S))
    assert len(found) == 1
    old_fields = found[0].group(2)
    assert "| 审核结论 | 可采纳 |" in old_fields
    new_fields, count = re.subn(r"^\| 问题或修改 \|[^\r\n]*", "| 问题或修改 | " + note + " |", old_fields, count=1, flags=re.M)
    assert count == 1
    report_path = (OUT / "RECHECK_REPORT.md").as_posix()
    insertion = (
        "**2026-10-23新增来源核验（待再次人工查阅）**\n\n"
        "以上补充核验及助手建议为初次调查历史。用户随后说明无法提供具体链接，日期需助手独立核实。"
        "本次已取得313 Presents官方活动页的2022年历史捕获，明确原题完整名称、2022-11-18及Sound Board；"
        "另取得密歇根州正式赛果，载明同日、MotorCity casino及MotorCity Cage Fights 12，含13场比赛结果。"
        "两来源根据届次、日期和场馆对应，支持参考日期2022-11-18；名称对应为跨来源推断，非监管文件列出的官方别名。\n\n"
        "助手现建议可采纳，参考答案仍为待人审建议，尚未封存；用户此前的可采纳意见保留。"
        "请直接查阅新增来源，确认日期和名称对应后再记录本次人工结论及实际审核日期。"
        "详见[本项新增核验报告](<" + report_path + ">)。\n\n"
    )
    old_fields_bytes = old_fields.encode("utf-8")
    marker = ("<!-- cp1-review-unit: " + UID + " -->").encode("utf-8")
    assert before.count(marker) == 1
    marker_start = before.index(marker)
    field_start = len(decoded[:found[0].start(2)].encode("utf-8")) + (3 if before.startswith(b"\xef\xbb\xbf") else 0)
    field_end = field_start + len(old_fields_bytes)
    assert before[field_start:field_end] == old_fields_bytes
    newline = "\r\n" if b"\r\n" in before else "\n"
    insertion_bytes = insertion.replace("\n", newline).encode("utf-8")
    after = before[:marker_start] + insertion_bytes + before[marker_start:field_start] + new_fields.encode("utf-8") + before[field_end:]
    # Removing the one inserted source annotation and restoring this one note
    # reproduces the exact original byte stream.
    restored = after.replace(insertion_bytes, b"", 1).replace(new_fields.encode("utf-8"), old_fields_bytes, 1)
    assert restored == before
    unit_pattern = r"<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->"
    old_units = dict(re.findall(unit_pattern, decoded, re.S))
    new_units = dict(re.findall(unit_pattern, after.decode("utf-8-sig"), re.S))
    assert len(old_units) == len(new_units) == 13
    assert [unit for unit in old_units if old_units[unit] != new_units[unit]] == [UID]

    report = f"""# 总序305：第XII届赛事日期新增核验

原始问题：When is MotorCity Cage Night XII?  
组件：`{UID}`。本轮仅复核这一组件，沿用CP1 v2.5与原T0。

**核验结论：两份一手来源联合支持2022年11月18日（2022-11-18），助手建议可采纳；新证据待人工查阅确认，未建立正式PASS。**

## 请查阅的两份主要证据

1. [313 Presents官方活动页的历史捕获]({ARCHIVE_URL})。标题与Event Details明确指向MotorCity Cage Night XII，日期为2022-11-18，场馆为Sound Board at MotorCity Casino Hotel。请核对标题、Date、Venue以及Event Details第一段；本地提取正文第150行。该资料独立证明公开安排。
2. [密歇根州监管机构正式赛果PDF]({RESULT_URL})。请看第1页右上方：DATE为11/18/2022，EVENT NAME为MotorCity Cage Fights 12，VENUE为MotorCity casino，城市为Detroit。第1—3页记录13场实际比赛结果，补充支持当日已实际举办。

**名称对应的依据与限度：** XII等于12，两份材料的届次、日期和场馆对应；Sound Board是活动页所列的MotorCity Casino Hotel内场馆。将Night XII与Fights 12视为同场赛事属于跨来源身份推断。监管文件没有直接写出Night XII，也没有列出这两个名称互为官方别名。313页面未列推广人及具体对阵，不能声称已双边核对推广人或对阵。

## 历史网页及查阅限制

313内容来自Internet Archive保存的官方原页，其[原始网址](https://www.313presents.com/events/detail/motorcity-cage-night-xii)当前不能替代历史页。2022-09-25 07:54:34 UTC与[2022-11-18 15:20:47 UTC的历史捕获](https://web.archive.org/web/20221118152047/https://www.313presents.com/events/detail/motorcity-cage-night-xii)均实际HTTP 200取得正文，完整原始响应、提取正文、访问记录及SHA-256已留存。捕获时刻不是发表日期，也不是T0快照；本轮实际获取日期为北京时间2026-10-23。活动页本身是排期材料，实际举办由监管赛果补充支持。

如果历史网页打不开，可查看[已保存的官方页提取正文](<{(OUT / 'ticketing/313_archive_20220925075434.extracted.txt').as_posix()}>)及[已保存的监管原始PDF](<{result_pdf.as_posix()}>).

## 本次需要再次人工审核的内容

- 直接查阅以上两份材料，确认原题的第XII届与监管第12届可依据同日、同届次、同场馆对应。
- 确认参考日期为2022-11-18，日期精度为日；不把售票时间、开门时间或另一届赛事当作答案。
- 完成后给出可采纳／不采纳／待核实及实际审核日期。此前申报的可采纳意见与2026-10-23审核日期保留为历史，不回填为已查阅本次新增来源。

## 记录状态

用户最新澄清为：“我无法提供具体的参考链接，我给出的参考日期需要你来进行进一步的核实”。本轮将该日期作为已知搜索假设，再取得上述来源；不声称研究者对日期盲态。新增来源未进入冻结检索语料或隔离执行区，未改协议、T0、分层、题目措辞、benchmark比较或实验选择，未执行模型调用或真实实验。参考答案与别名尚未封存。

生成时间：{now.isoformat()}。逐项来源元数据见SOURCE_CATALOG.json；原始人工回执未覆盖。
"""
    with (OUT / "FORM_BEFORE_THIS_RECHECK.md").open("xb") as stream:
        stream.write(before)
    with (OUT / "RECHECK_REPORT.md").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(report)
    save("SOURCE_CATALOG.json", {
        "created_utc": now.isoformat(),
        "primary_sources": [
            {"publisher": "313 Presents", "source_role": "Exact-title announced event date and venue",
             "original_url": archive[0]["original_url"], "original_publication_date": None,
             "archive_captures": archive,
             "locator": "Event title; Date; Venue; Event Details first paragraph; extracted text line150 (Sep capture) or149 (Nov capture)",
             "event_date": "2022-11-18", "human_examination_of_these_new_sources": False,
             "limit": "Archived official primary content, archive replay not current publisher response; not actual-results proof, not a T0 snapshot."},
            result_source
        ],
        "same_event_linkage": {
            "kind": "Cross-source identity inference",
            "basis": ["edition XII/12", "same full date2022-11-18", "Sound Board at MotorCity Casino Hotel / MotorCity casino in Detroit"],
            "not_claimed": ["Regulator explicitly lists Night XII as official alias", "Promoter or card matched on both records"]},
        "regulator_subtask_findings_sha256": sha((OUT / "regulator/FINDINGS.json").read_bytes()),
        "ticketing_subtask_findings_sha256": sha((OUT / "ticketing/FINDINGS.json").read_bytes()),
        "source_access_failures_preserved": True
    })
    save("USER_CLARIFICATION_AND_RECHECK_RECEIPT.json", {
        "version": "cp1-record305-source-recheck-r024", "recorded_utc": now.isoformat(),
        "recorded_date_shanghai": now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        "unit_id": UID, "global_rank": 305,
        "user_clarification_verbatim": "我无法提供具体的参考链接，我给出的参考日期需要你来进行进一步的核实",
        "supersedes_only": "The expectation that the user can supply the prior exact source URL; source status re-opened for assistant verification.",
        "prior_receipt": str(PRIOR.relative_to(ROOT)), "prior_receipt_sha256": sha(PRIOR.read_bytes()),
        "prior_human_decision_preserved": "可采纳", "prior_user_reported_actual_review_date_preserved": "2026-10-23",
        "prior_source_examination_attestation_not_extended_to_new_sources": True,
        "assistant_source_verification_status": "COMPLETED_WITH_DISCLOSED_CROSS_SOURCE_IDENTITY_INFERENCE",
        "assistant_suggested_decision": "可采纳",
        "proposed_reference_answer": "2022-11-18",
        "answer_precision": "day", "specific_event_local_date_not_converted_to_other_timezone": True,
        "human_review_of_new_sources_status": "AWAITING_DIRECT_EXAMINATION_AND_CONFIRMATION",
        "new_actual_human_review_date": None, "new_human_source_attestation_created": False,
        "wording_frozen": False, "reference_answer_frozen": False,
        "formal_PASS_created": False, "formal_closeout_performed": False,
        "T0_utc": "2026-10-03T07:18:08.027012Z",
        "protocol_sha256": "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1",
        "new_raw_benchmark_lookup": False, "selection_or_dispatch_performed": False,
        "form_sha256_before": sha(before), "form_sha256_after": sha(after),
        "form_changes": ["This component's source-recheck annotation", "This component's clarification note only; human disposition preserved"]
    })
    pending = ["rgb:en_refine:112#c001", "rgb:en_int:73#c002", "rgb:en_int:97#c001", "rgb:en_int:64#c001", "rgb:en_int:64#c002"]
    save("CURRENT_RE_REVIEW_STATUS.json", {
        "created_utc": now.isoformat(),
        "historical_initial_pending_components": 8,
        "prior_human_dispositions_preserved": {"rgb:en_refine:30#c001": "可采纳", "rgb:en_refine:121#c001": "不采纳", UID: "可采纳"},
        "unreviewed_original_pending_component_ids": pending,
        "unreviewed_original_pending_component_count": 5,
        "additional_component_awaiting_human_review_of_new_sources": [UID],
        "total_component_count_awaiting_next_human_action": 6,
        "source_recheck305_completed_by_assistant": True,
        "previous_count5_was_prior_human_disposition_queue_not_new_source_attestation": True,
        "other_three_acceptance_and_two_exclusion_suggestions_unchanged": True,
        "formal_PASS_created": 0
    })
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    with (OUT / "FORM_AFTER_THIS_RECHECK.md").open("xb") as stream:
        stream.write(after)
    changes = []
    for path, digest in baseline.items():
        current = sha((ROOT / path).read_bytes())
        if current != digest:
            changes.append({"path": path, "before_sha256": digest, "after_sha256": current})
    assert len(changes) == 1 and (ROOT / changes[0]["path"]).resolve() == FORM.resolve()
    save("VALIDATION.json", {
        "passed": True, "created_utc": now.isoformat(), "prior_files_checked": len(baseline),
        "only_prior_file_changed": changes, "prior_human_disposition_preserved": True,
        "other12_human_blocks_unchanged": True,
        "all_original_content_byte_identical_when_new_annotation_and_one_note_are_removed": True,
        "all_prior_receipts_and_historical_batch_form_and_sealed_ledger_unchanged": True,
        "source_response_hash_checks_passed": True,
        "initial_session_full_preflight_passed": True, "formal_PASS_created": False,
        "new_sources_outside_frozen_corpus_and_runtime": True,
        "independent_read_only_audit": {
            "auditor": "Trusted unblinded research controller /root/broadcast_terms",
            "opinion": "Combined sources support2022-11-18 for re-review; identity linkage is disclosed inference, archive capture is not publication/T0 snapshot, new human examination still required."}
    })
    print(json.dumps({"completed_source_recheck": UID, "proposed_date": "2022-11-18",
                      "new_source_human_review": "pending", "formal_PASS": False,
                      "prior_files_preserved_except_one_annotated_form": len(baseline), "report": str(OUT / "RECHECK_REPORT.md")}, ensure_ascii=False))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

