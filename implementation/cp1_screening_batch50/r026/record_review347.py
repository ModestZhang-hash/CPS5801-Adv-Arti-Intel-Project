"""Append the user's rejection of347c002 only; preserve all prior records."""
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
OUT = FOLLOWUP / "human_review_receipts/record347_20261023_r001"
UID = "rgb:en_int:73#c002"
MESSAGE = "经过我对参考链接的查阅和人工审核，最终的审核结论为：不采纳。总序347中Stability AI的完整创办人名单及对应公司实体范围无法明确核实。实际审核日期：2026-10-23。"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, value):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")

def main():
    assert not OUT.exists(), "Receipt exists; do not overwrite."
    now = datetime.now(timezone.utc)
    before = FORM.read_bytes()
    original = before.decode("utf-8-sig")
    baseline = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in BASE.rglob("*") if p.is_file()}
    pattern = r"(<!-- cp1-review-unit: " + re.escape(UID) + r" -->\s*)(.*?)(<!-- /cp1-review-unit -->)"
    matches = list(re.finditer(pattern, original, re.S))
    assert len(matches) == 1
    fields = matches[0].group(2)
    assert "| 审核结论 |  |" in fields and "| 问题或修改 |  |" in fields
    note = ("用户查阅参考链接并完成人工审核后决定不采纳：Stability AI的完整创办人名单及对应公司实体范围无法明确核实。"
            "审核人：Xiaoqian Zhang (Joe)；本次实际审核日期：2026-10-23。"
            "本结论仅适用于本Stability AI组件，不扩展至同一原始记录的Midjourney组件。")
    new_fields = fields.replace("| 审核结论 |  |", "| 审核结论 | 不采纳 |", 1).replace("| 问题或修改 |  |", "| 问题或修改 | " + note + " |", 1)
    offset = len(original[:matches[0].start(2)].encode("utf-8")) + (3 if before.startswith(b"\xef\xbb\xbf") else 0)
    end = offset + len(fields.encode("utf-8"))
    assert before[offset:end] == fields.encode("utf-8")
    after = before[:offset] + new_fields.encode("utf-8") + before[end:]
    assert after.replace(new_fields.encode("utf-8"), fields.encode("utf-8"), 1) == before
    units_pattern = r"<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->"
    old_units = dict(re.findall(units_pattern, original, re.S))
    new_units = dict(re.findall(units_pattern, after.decode("utf-8-sig"), re.S))
    assert len(old_units) == len(new_units) == 13
    assert [unit for unit in old_units if old_units[unit] != new_units[unit]] == [UID]
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "FORM_BEFORE_THIS_REVIEW.md").open("xb").write(before)
    save("PRESERVATION_BEFORE_THIS_REVIEW.json", {"created_utc": now.isoformat(), "files": baseline})
    save("HUMAN_REVIEW_RECEIPT.json", {
        "version": "cp1-chat-human-re-review347-r026",
        "recorded_utc": now.isoformat(),
        "recorded_date_shanghai": now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        "global_rank": 347, "unit_id": UID,
        "original_query": "Who founded midjourney and Stability AI?",
        "component_query": "Who founded Stability AI?",
        "user_decision_message_verbatim": MESSAGE,
        "human_decision": "不采纳",
        "human_exclusion_reason": "Stability AI的完整创办人名单及对应公司实体范围无法明确核实。",
        "reviewer": "Xiaoqian Zhang (Joe)",
        "reviewer_identity_source": "Earlier explicit identity supplied by same user in this chat.",
        "actual_human_review_date": "2026-10-23",
        "date_precision": "day", "actual_human_review_clock_time": None,
        "human_review_of_reference_links_attested": True,
        "individually_attested_source_urls": None,
        "source_attestation_limit": "Collective review of reference links reported; do not invent per-URL examination or clock times.",
        "controller_proposed_exclusion_code_mapping": {
            "reason_codes": ["AMBIGUOUS_SCOPE", "NO_AUTHORITATIVE_TRUTH"],
            "formal_primary_reason_assigned": False,
            "priority_note": "If later formally classified, protocol scope/atomicity checks precede truth/source checks.",
            "basis": "Unable to establish complete founder set and corresponding legal-entity scope.",
            "formal_selection_or_frame_closeout_applied": False},
        "reference_answer_frozen": False, "accepted_complete_founder_list": None,
        "formal_PASS_created": False, "formal_closeout_performed": False,
        "other_parent_component_decisions_changed": False,
        "Midjourney_component_unchanged": True, "stratum_suggestion_preserved": "H",
        "T0_utc": "2026-10-03T07:18:08.027012Z",
        "protocol_sha256": "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1",
        "new_source_lookup_or_screening": False,
        "action_type": "Transcription of explicit human rejection only.",
        "fresh_full_preflight_not_claimed": True,
        "fast_gate_passed_before_transcription": True,
        "prior_same_chat_actual_AppContainer_preflight_evidence": "outputs/cp1_isolation/r001/checks/20261022T162003767418Z/ISOLATION_PREFLIGHT.json",
        "selection_or_dispatch_performed": False,
        "form_sha256_before": sha(before), "form_sha256_after": sha(after),
        "only_unit_human_fields_changed": UID, "shared_form_header_unchanged": True})
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    (OUT / "FORM_AFTER_THIS_REVIEW.md").open("xb").write(after)
    ledger = json.loads((FOLLOWUP / "COMPONENT_FOLLOWUP_LEDGER.json").read_text(encoding="utf-8"))["components"]
    pending = [u["unit_id"] for u in ledger if u["assistant_suggested_decision"] == "待核实"]
    human = {}
    for unit in pending:
        values = re.findall(r"^\| 审核结论 \|([^|\r\n]*)\|", new_units[unit], re.M)
        assert len(values) == 1
        human[unit] = values[0].strip() or None
    unreviewed = [unit for unit in pending if human[unit] is None]
    assert len(pending) == 8 and len(unreviewed) == 3
    save("REVIEW_PROGRESS_AFTER_THIS_RECEIPT.json", {
        "created_utc": now.isoformat(), "initial_pending_component_count": 8,
        "human_dispositions_received": human,
        "original_pending_components_without_human_disposition": unreviewed,
        "original_pending_components_without_human_disposition_count": 3,
        "separate_source_followup_status_preserved": {
            "rgb:en_refine:162#c001": "Prior acceptance preserved; new313/LARA sources await direct human review.",
            "rgb:en_refine:112#c001": "Human acceptance preserved; exact examined source and T0 role coverage await documentation."},
        "human_disposition_not_automatically_formal_PASS": True,
        "formal_PASS_created": 0, "formal_closeout_performed": False})
    changed = []
    for path, digest in baseline.items():
        current = sha((ROOT / path).read_bytes())
        if current != digest:
            changed.append({"path": path, "sha256_before": digest, "sha256_after": current})
    assert len(changed) == 1 and (ROOT / changed[0]["path"]).resolve() == FORM.resolve()
    save("VALIDATION.json", {
        "passed": True, "prior_files_checked": len(baseline), "only_prior_file_changed": changed,
        "other12_human_blocks_unchanged": True, "all_other_form_content_byte_identical": True,
        "historical_batch_form_and_sealed_ledger_unchanged": True,
        "all_prior_receipts_unchanged": True, "Midjourney_component_unchanged": True,
        "record305_and345_followup_status_unchanged": True,
        "new_source_lookup_performed": False, "formal_selection_or_closeout_performed": False})
    save("ARTIFACT_HASH_MANIFEST.json", {
        "created_utc": now.isoformat(),
        "files": {p.name: sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file()},
        "script_sha256": sha(Path(__file__).read_bytes())})
    print(json.dumps({"registered": UID, "rank": 347, "decision": "不采纳", "actual_review_date": "2026-10-23",
                      "remaining_original_without_human_disposition": 3, "receipt": str(OUT)}, ensure_ascii=False))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

