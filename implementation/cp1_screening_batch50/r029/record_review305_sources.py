"""Append the user's actual review of both newly found primary sources for305."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001"
FOLLOWUP = BASE / "review_followups/pending13_20261022_r001"
FORM = FOLLOWUP / "CP1_pending13_re_review.md"
OUT = FOLLOWUP / "human_review_receipts/record305_20261023_r002"
RECHECK = FOLLOWUP / "source_rechecks/record305_20261023_r001"
UID = "rgb:en_refine:162#c001"
MESSAGE = "经过我对上述两份新增材料的直接查阅和人工复审，最终结论为：可采纳。根据届次、日期和场馆的对应关系，我确认MotorCity Cage Night XII与MotorCity Cage Fights 12为同一赛事，实际举办日期为2022-11-18。实际复审日期：2026-10-23。"
ARCHIVE_URL = "https://web.archive.org/web/20220925075434/https://www.313presents.com/events/detail/motorcity-cage-night-xii"
RESULT_URL = "https://www.michigan.gov/lara/bureau-list/ucc/unarmed-combat-commission-events/2022/11/18/-/media/ABA50A3DCC474D9998580352E82DF4E2.ashx"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, value):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")

def main():
    assert not OUT.exists(), "Append-only receipt exists; do not overwrite."
    now = datetime.now(timezone.utc)
    before = FORM.read_bytes()
    original = before.decode("utf-8-sig")
    baseline = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in BASE.rglob("*") if p.is_file()}
    prior = FOLLOWUP / "human_review_receipts/record305_20261023_r001/HUMAN_REVIEW_RECEIPT.json"
    reopened = RECHECK / "USER_CLARIFICATION_AND_RECHECK_RECEIPT.json"
    source_catalog = json.loads((RECHECK / "SOURCE_CATALOG.json").read_text(encoding="utf-8"))
    archive = source_catalog["primary_sources"][0]["archive_captures"][0]
    result = source_catalog["primary_sources"][1]
    assert archive["url"] == ARCHIVE_URL and result["url"] == RESULT_URL
    assert sha((RECHECK / "ticketing" / archive["body_path"]).read_bytes()) == archive["response_sha256"]
    assert sha((RECHECK / "regulator/LARA_RESULT_20221118.pdf").read_bytes()) == result["source_response_sha256"]
    pattern = r"(<!-- cp1-review-unit: " + re.escape(UID) + r" -->\s*)(.*?)(<!-- /cp1-review-unit -->)"
    matches = list(re.finditer(pattern, original, re.S))
    assert len(matches) == 1
    match = matches[0]
    fields = match.group(2)
    assert "| 审核结论 | 可采纳 |" in fields
    assert "上述新来源尚待用户实际查阅并确认" in fields
    note = ("用户已直接查阅313 Presents官方活动页历史存档及密歇根州监管机构正式赛果，复审结论为可采纳；"
            "根据届次、日期和场馆对应，确认MotorCity Cage Night XII与MotorCity Cage Fights 12为同一赛事，"
            "实际举办日期为2022-11-18。审核人：Xiaoqian Zhang (Joe)；本次实际复审日期：2026-10-23。"
            "本次已补齐两份新增来源的人工查阅及名称对应确认，具体URL、定位和来源哈希见record305_20261023_r002回执；未自动建立正式PASS。")
    changed_fields, count = re.subn(r"^\| 问题或修改 \|[^\r\n]*", "| 问题或修改 | " + note + " |", fields, count=1, flags=re.M)
    assert count == 1
    insertion = ("**2026-10-23新增来源人工复审已完成（本项最新状态）**\n\n"
                 "用户已直接查阅上述两份新增材料，并基于届次、日期和场馆确认两种赛事名称对应同一赛事，"
                 "维持可采纳，实际举办日期为2022-11-18。本次实际复审日期为2026-10-23；"
                 "新增来源待人工复审事项已补齐。前述待复审描述保留为历史，正式PASS及全框冻结未在本次执行。\n\n")
    newline = "\r\n" if b"\r\n" in before else "\n"
    insertion_bytes = insertion.replace("\n", newline).encode("utf-8")
    marker = ("<!-- cp1-review-unit: " + UID + " -->").encode("utf-8")
    marker_start = before.index(marker)
    start = len(original[:match.start(2)].encode("utf-8")) + (3 if before.startswith(b"\xef\xbb\xbf") else 0)
    end = start + len(fields.encode("utf-8"))
    assert before[start:end] == fields.encode("utf-8")
    after = before[:marker_start] + insertion_bytes + before[marker_start:start] + changed_fields.encode("utf-8") + before[end:]
    assert after.replace(insertion_bytes, b"", 1).replace(changed_fields.encode("utf-8"), fields.encode("utf-8"), 1) == before
    unit_pattern = r"<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->"
    old_units = dict(re.findall(unit_pattern, original, re.S))
    new_units = dict(re.findall(unit_pattern, after.decode("utf-8-sig"), re.S))
    assert len(old_units) == len(new_units) == 13
    assert [unit for unit in old_units if old_units[unit] != new_units[unit]] == [UID]
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "FORM_BEFORE_THIS_REVIEW.md").open("xb").write(before)
    save("PRESERVATION_BEFORE_THIS_REVIEW.json", {"created_utc": now.isoformat(), "files": baseline})
    reviewed_sources = [
        {"publisher": "313 Presents", "title": "MotorCity Cage Night XII — Live Mixed Martial Arts Fights",
         "original_url": archive["original_url"], "source_reference_url": ARCHIVE_URL,
         "locator": "Title, Date, Venue, Event Details first paragraph; saved extracted text line150.",
         "archive_capture_utc": "2022-09-25T07:54:34Z",
         "snapshot_response_sha256": archive["response_sha256"],
         "snapshot_text_sha256": archive["text_sha256"],
         "human_direct_examination_attested": True, "actual_human_review_date": "2026-10-23",
         "human_actual_access_route_not_specified": True,
         "limitation": "Archived official primary content; capture is not publication or T0 snapshot; published schedule alone does not prove occurrence."},
        {"publisher": result["publisher"], "title": result["title"], "source_reference_url": RESULT_URL,
         "locator": "PDFp1 top-right DATE/EVENT NAME/VENUE/CITY; pp1–3 completed bout results.",
         "snapshot_pdf_sha256": result["source_response_sha256"],
         "human_direct_examination_attested": True, "actual_human_review_date": "2026-10-23",
         "human_actual_access_route_not_specified": True,
         "limitation": "Regulator title is MotorCity Cage Fights12, not an explicit official alias declaration for NightXII."}
    ]
    save("HUMAN_REVIEW_RECEIPT.json", {
        "version": "cp1-chat-human-re-review305-new-sources-r029", "recorded_utc": now.isoformat(),
        "recorded_date_shanghai": now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        "unit_id": UID, "global_rank": 305, "original_query": "When is MotorCity Cage Night XII?",
        "user_decision_message_verbatim": MESSAGE, "human_decision": "可采纳",
        "reviewer": "Xiaoqian Zhang (Joe)", "reviewer_identity_source": "Earlier explicit identity from same user continuing this chat.",
        "actual_human_review_date": "2026-10-23", "date_precision": "day", "actual_human_review_clock_time": None,
        "human_confirmed_actual_event_date": "2022-11-18",
        "human_confirmed_event_identity_linkage": {
            "names": ["MotorCity Cage Night XII", "MotorCity Cage Fights 12"],
            "basis": ["editionXII/12", "same date", "corresponding venue"],
            "kind": "User-confirmed cross-source identity inference",
            "not_claimed": "Regulator explicitly declares both names official aliases."},
        "individually_attested_sources": reviewed_sources,
        "source_attestation_limit": "User explicitly attests direct examination of both presented source identities; whether original links or saved copies were used is not specified. Locators are supplied for traceability, not invented per-locator viewing timestamps.",
        "human_review_of_new_sources_status": "COMPLETED_DIRECT_EXAMINATION_AND_CONFIRMATION",
        "supersedes_only": "Prior pending-human-review status for these two new sources; earlier records remain historical and unmodified.",
        "prior_human_receipt": str(prior.relative_to(ROOT)), "prior_human_receipt_sha256": sha(prior.read_bytes()),
        "prior_reopened_source_receipt": str(reopened.relative_to(ROOT)), "prior_reopened_source_receipt_sha256": sha(reopened.read_bytes()),
        "reference_answer_frozen": False, "wording_frozen": False,
        "formal_PASS_created": False, "formal_closeout_performed": False,
        "stratum_suggestion_preserved": "H", "benchmark_comparison_unchanged": True,
        "T0_utc": "2026-10-03T07:18:08.027012Z",
        "protocol_sha256": "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1",
        "new_source_lookup_or_screening": False,
        "action_type": "Transcription of explicit human re-review of already acquired primary records.",
        "fresh_full_preflight_not_claimed": True, "fast_gate_passed_before_transcription": True,
        "selection_or_dispatch_performed": False,
        "form_sha256_before": sha(before), "form_sha256_after": sha(after),
        "form_changes": ["Latest-source-review annotation for305", "305 human note only; acceptance preserved"]})
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    (OUT / "FORM_AFTER_THIS_REVIEW.md").open("xb").write(after)
    ledger = json.loads((FOLLOWUP / "COMPONENT_FOLLOWUP_LEDGER.json").read_text(encoding="utf-8"))["components"]
    initial_pending = [u["unit_id"] for u in ledger if u["assistant_suggested_decision"] == "待核实"]
    human = {}
    for uid in initial_pending:
        values = re.findall(r"^\| 审核结论 \|([^|\r\n]*)\|", new_units[uid], re.M)
        assert len(values) == 1
        human[uid] = values[0].strip() or None
    assert len(human) == 8 and all(human.values())
    counts = {label: list(human.values()).count(label) for label in ["可采纳", "不采纳", "待核实"]}
    assert counts == {"可采纳": 3, "不采纳": 5, "待核实": 0}
    save("REVIEW_PROGRESS_AFTER_THIS_RECEIPT.json", {
        "created_utc": now.isoformat(), "initial_pending_component_count": 8,
        "human_dispositions_received": human, "human_disposition_counts": counts,
        "original_pending_components_without_human_disposition_count": 0,
        "record305_new_primary_source_human_review": "COMPLETED",
        "record305_prior_pending_status_is_historical": True,
        "remaining_source_followup": {
            "rgb:en_refine:112#c001": "User acceptance preserved; exact examined source, locator and T0 role coverage await documentation."},
        "remaining_source_followup_component_count": 1,
        "initial_other5_assistant_suggestions_not_recast_as_new_human_attestations": True,
        "all_formal_screening_complete": False, "formal_PASS_created": 0,
        "formal_closeout_performed": False})
    changed = []
    for path, digest in baseline.items():
        current = sha((ROOT / path).read_bytes())
        if current != digest:
            changed.append({"path": path, "sha256_before": digest, "sha256_after": current})
    assert len(changed) == 1 and (ROOT / changed[0]["path"]).resolve() == FORM.resolve()
    save("VALIDATION.json", {
        "passed": True, "prior_files_checked": len(baseline), "only_prior_file_changed": changed,
        "other12_human_blocks_unchanged": True,
        "all_other_form_content_byte_identical_after_removing_this_annotation_and_restoring_one_note": True,
        "all_prior_receipts_and_historical_source_recheck_files_unchanged": True,
        "historical_batch_form_and_sealed_ledger_unchanged": True, "source_snapshot_hashes_verified": True,
        "exact_two_sources_attested_by_user": True, "record345_status_unchanged": True,
        "formal_PASS_created": False})
    save("ARTIFACT_HASH_MANIFEST.json", {
        "created_utc": now.isoformat(),
        "files": {p.name: sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file()},
        "script_sha256": sha(Path(__file__).read_bytes())})
    print(json.dumps({"registered": UID, "decision": "可采纳",
                      "new_sources_human_review": "complete", "actual_event_date": "2022-11-18",
                      "actual_review_date": "2026-10-23", "remaining_source_followup": ["rgb:en_refine:112#c001"],
                      "receipt": str(OUT)}, ensure_ascii=False))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

