"""Transcribe only the user's review345; do not verify or freeze truth."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "outputs/01a1009e-37b2-77a0-ae7b-b06efb8e3eff/cp1_batch50/next250_20261018_r001"
FOLLOWUP = BASE / "review_followups/pending13_20261022_r001"
FORM = FOLLOWUP / "CP1_pending13_re_review.md"
OUT = FOLLOWUP / "human_review_receipts/record345_20261023_r001"
UID = "rgb:en_refine:112#c001"
MESSAGE = "经过我对参考链接的查阅和人工审核，最终的审核结论为：可采纳。现有来源明确核实John Fuller为chief meteorologist for KPLR-TV。实际审核日期：2026-10-23。"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, data):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")

def main():
    assert not OUT.exists(), "Append-only receipt already exists; inspect rather than overwrite."
    now = datetime.now(timezone.utc)
    before = FORM.read_bytes()
    decoded = before.decode("utf-8-sig")
    baseline = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in BASE.rglob("*") if p.is_file()}
    unit_pattern = r"<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->"
    old_units = dict(re.findall(unit_pattern, decoded, re.S))
    assert len(old_units) == 13
    fields = old_units[UID]
    assert re.findall(r"^\| 审核结论 \|([^|\r\n]*)\|", fields, re.M) == ["  "]
    assert re.findall(r"^\| 问题或修改 \|([^|\r\n]*)\|", fields, re.M) == ["  "]
    note = ("用户报告已查阅参考链接并完成人工审核，结论为可采纳，确认John Fuller为KPLR-TV的chief meteorologist。"
            "审核人：Xiaoqian Zhang (Joe)；本次实际审核日期：2026-10-23。"
            "具体已查阅页面URL、定位及覆盖T0任职的证据尚未逐项登记；"
            "本次仅转录人工意见，不代表助手已独立完成来源核验，不自动建立正式PASS。")
    new_fields = fields.replace("| 审核结论 |  |", "| 审核结论 | 可采纳 |", 1).replace("| 问题或修改 |  |", "| 问题或修改 | " + note + " |", 1)
    pattern = r"(<!-- cp1-review-unit: " + re.escape(UID) + r" -->\s*)(.*?)(<!-- /cp1-review-unit -->)"
    found = list(re.finditer(pattern, decoded, re.S))
    assert len(found) == 1
    offset = 3 if before.startswith(b"\xef\xbb\xbf") else 0
    start = len(decoded[:found[0].start(2)].encode("utf-8")) + offset
    end = start + len(fields.encode("utf-8"))
    assert before[start:end] == fields.encode("utf-8")
    after = before[:start] + new_fields.encode("utf-8") + before[end:]
    assert after.replace(new_fields.encode("utf-8"), fields.encode("utf-8"), 1) == before
    new_units = dict(re.findall(unit_pattern, after.decode("utf-8-sig"), re.S))
    assert [unit for unit in old_units if old_units[unit] != new_units[unit]] == [UID]
    recheck305 = FOLLOWUP / "source_rechecks/record305_20261023_r001/USER_CLARIFICATION_AND_RECHECK_RECEIPT.json"
    status305 = json.loads(recheck305.read_text(encoding="utf-8"))
    assert status305["human_review_of_new_sources_status"] == "AWAITING_DIRECT_EXAMINATION_AND_CONFIRMATION"
    OUT.mkdir(parents=True, exist_ok=False)
    with (OUT / "FORM_BEFORE_THIS_REVIEW.md").open("xb") as stream:
        stream.write(before)
    save("PRESERVATION_BEFORE_THIS_REVIEW.json", {"created_utc": now.isoformat(), "files": baseline})
    save("HUMAN_REVIEW_RECEIPT.json", {
        "version": "cp1-chat-human-re-review345-r025",
        "recorded_utc": now.isoformat(),
        "recorded_date_shanghai": now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        "unit_id": UID, "global_rank": 345,
        "original_query": "Who is the chief meteorologist for KPLR-TV?",
        "user_decision_message_verbatim": MESSAGE,
        "reviewer": "Xiaoqian Zhang (Joe)",
        "reviewer_identity_source": "Earlier explicit identity from the same user continuing this chat",
        "human_decision": "可采纳", "human_confirmed_answer": "John Fuller",
        "human_confirmed_role_and_station": "chief meteorologist for KPLR-TV",
        "actual_human_review_date": "2026-10-23",
        "date_precision": "day", "actual_human_review_clock_time": None,
        "human_review_of_reference_links_attested": True,
        "individually_attested_source_urls": None,
        "specific_source_locator": None,
        "source_details_status": "AWAITING_EXACT_SOURCE_URL_LOCATOR_AND_T0_ROLE_COVERAGE",
        "T0_utc": "2026-10-03T07:18:08.027012Z",
        "user_explicitly_attested_T0_role_coverage_in_this_message": False,
        "T0_role_coverage_independently_verified_by_assistant": False,
        "scope_limit": "User confirms KPLR-TV role; no substitution of KTVI/FOX2 role or invented tenure dates.",
        "source_attestation_limit": "User reports examining reference links collectively; do not invent a per-URL primary-source examination or T0 snapshot.",
        "prior_source_research_retained": True, "stratum_suggestion_preserved": "U",
        "reference_answer_frozen": False, "wording_frozen": False,
        "formal_PASS_created": False, "formal_closeout_performed": False,
        "new_source_lookup_or_screening": False,
        "action_type": "Transcription of explicit human disposition only",
        "fresh_full_preflight_not_claimed": True,
        "prior_same_chat_actual_AppContainer_preflight_evidence": "outputs/cp1_isolation/r001/checks/20261022T162003767418Z/ISOLATION_PREFLIGHT.json",
        "fast_gate_passed_before_transcription": True,
        "selection_or_dispatch_performed": False,
        "form_sha256_before": sha(before), "form_sha256_after": sha(after),
        "only_unit_human_fields_changed": UID,
        "shared_form_header_unchanged": True,
        "record305_human_disposition_and_new_source_pending_status_unchanged": True
    })
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    with (OUT / "FORM_AFTER_THIS_REVIEW.md").open("xb") as stream:
        stream.write(after)
    pending_ledger = json.loads((FOLLOWUP / "COMPONENT_FOLLOWUP_LEDGER.json").read_text(encoding="utf-8"))["components"]
    pending_original = [u["unit_id"] for u in pending_ledger if u["assistant_suggested_decision"] == "待核实"]
    human_status = {}
    for unit in pending_original:
        value = re.findall(r"^\| 审核结论 \|([^|\r\n]*)\|", new_units[unit], re.M)
        assert len(value) == 1
        human_status[unit] = value[0].strip() or None
    unreviewed = [unit for unit, decision in human_status.items() if decision is None]
    assert len(pending_original) == 8 and len(unreviewed) == 4
    save("REVIEW_PROGRESS_AFTER_THIS_RECEIPT.json", {
        "created_utc": now.isoformat(), "initial_pending_component_count": 8,
        "human_dispositions_received": human_status,
        "original_pending_components_without_human_disposition": unreviewed,
        "original_pending_components_without_human_disposition_count": 4,
        "source_followup_separate_from_human_disposition": {
            "rgb:en_refine:162#c001": "Prior acceptance preserved; newly found313/LARA sources await direct human review.",
            UID: "User acceptance received; exact examined source and T0 role coverage await documentation."},
        "human_disposition_is_not_automatically_formal_PASS": True,
        "formal_PASS_created": 0, "formal_closeout_performed": False
    })
    changes = []
    for path, digest in baseline.items():
        current = sha((ROOT / path).read_bytes())
        if current != digest:
            changes.append({"path": path, "sha256_before": digest, "sha256_after": current})
    assert len(changes) == 1 and (ROOT / changes[0]["path"]).resolve() == FORM.resolve()
    save("VALIDATION.json", {
        "passed": True, "created_utc": now.isoformat(),
        "prior_files_checked": len(baseline), "only_prior_file_changed": changes,
        "changed_human_blocks": [UID], "other12_human_blocks_unchanged": True,
        "all_other_form_content_byte_identical": True,
        "historical_batch_form_and_sealed_ledger_unchanged": True,
        "all_prior_receipts_and_record305_recheck_unchanged": True,
        "no_new_source_review_or_formal_PASS": True,
        "independent_read_only_advice": "Trusted unblinded /root/review_completeness: preserveKPLR role/T0/U/source restrictions and305 pending; no new lookup."})
    save("ARTIFACT_HASH_MANIFEST.json", {
        "created_utc": now.isoformat(),
        "files": {p.name: sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file()},
        "script_sha256": sha(Path(__file__).read_bytes())
    })
    print(json.dumps({"registered": UID, "rank": 345, "decision": "可采纳", "reported_answer": "John Fuller",
                      "actual_review_date": "2026-10-23", "remaining_original_without_human_disposition": 4,
                      "formal_PASS_created": False, "receipt": str(OUT)}, ensure_ascii=False))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

