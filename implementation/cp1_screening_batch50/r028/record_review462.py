"""Append both human rejections for462, preserving all earlier review work."""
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
OUT = FOLLOWUP / "human_review_receipts/record462_20261023_r001"
MESSAGE = "经过我对参考链接的查阅和人工审核，最终的审核结论为：总序462的美国组件和全球组件均不采纳。美国组件无法明确核实美国单独口径的首周末最终票房；全球组件现有官方数据为预估值，无法明确核实同口径的最终实绩。实际审核日期：2026-10-23。"
UNITS = {
    "rgb:en_int:64#c001": {
        "component": "美国首周末票房",
        "component_query": "What was the U.S. opening-weekend box office of Avatar: The Way of Water?",
        "reason": "无法明确核实美国单独口径的首周末最终票房。",
        "scope_limit": "Do not substitute domesticUS/Canada/PuertoRico aggregate for U.S.-only."},
    "rgb:en_int:64#c002": {
        "component": "全球首周末票房",
        "component_query": "What was the worldwide opening-weekend box office of Avatar: The Way of Water?",
        "reason": "现有官方数据为预估值，无法明确核实同口径的最终实绩。",
        "scope_limit": "Do not substitute worldwide estimate for final actual receipts."}
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def save(name, value):
    with (OUT / name).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")

def main():
    assert not OUT.exists(), "Append-only receipt exists; inspect rather than overwrite."
    now = datetime.now(timezone.utc)
    before = FORM.read_bytes()
    original = before.decode("utf-8-sig")
    baseline = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in BASE.rglob("*") if p.is_file()}
    after = before
    replacements = []
    component_receipts = []
    for uid, component in UNITS.items():
        pattern = r"(<!-- cp1-review-unit: " + re.escape(uid) + r" -->\s*)(.*?)(<!-- /cp1-review-unit -->)"
        matches = list(re.finditer(pattern, original, re.S))
        assert len(matches) == 1
        match = matches[0]
        fields = match.group(2)
        assert "| 审核结论 |  |" in fields and "| 问题或修改 |  |" in fields
        note = ("用户查阅参考链接并完成人工审核后决定不采纳：" + component["reason"] +
                "审核人：Xiaoqian Zhang (Joe)；本次实际审核日期：2026-10-23。")
        changed_fields = fields.replace("| 审核结论 |  |", "| 审核结论 | 不采纳 |", 1).replace("| 问题或修改 |  |", "| 问题或修改 | " + note + " |", 1)
        old_block = match.group(0).encode("utf-8")
        new_block = (match.group(1) + changed_fields + match.group(3)).encode("utf-8")
        assert after.count(old_block) == 1
        after = after.replace(old_block, new_block, 1)
        replacements.append((old_block, new_block))
        component_receipts.append({
            "unit_id": uid, "component": component["component"],
            "component_query": component["component_query"], "human_decision": "不采纳",
            "human_exclusion_reason": component["reason"],
            "reviewer": "Xiaoqian Zhang (Joe)", "actual_human_review_date": "2026-10-23",
            "date_precision": "day", "actual_human_review_clock_time": None,
            "human_review_of_reference_links_attested": True,
            "individually_attested_source_urls": None,
            "controller_proposed_exclusion_codes": ["NO_AUTHORITATIVE_TRUTH"],
            "formal_primary_reason_assigned": False,
            "scope_limit": component["scope_limit"], "stratum_suggestion_preserved": "H",
            "accepted_final_reference_answer": None, "reference_answer_frozen": False,
            "wording_frozen": False, "formal_PASS_created": False})
    restored = after
    for old_block, new_block in replacements:
        assert restored.count(new_block) == 1
        restored = restored.replace(new_block, old_block, 1)
    assert restored == before
    unit_pattern = r"<!-- cp1-review-unit: ([^\r\n]+) -->\s*(.*?)<!-- /cp1-review-unit -->"
    old_units = dict(re.findall(unit_pattern, original, re.S))
    new_units = dict(re.findall(unit_pattern, after.decode("utf-8-sig"), re.S))
    assert len(old_units) == len(new_units) == 13
    changed_ids = [unit for unit in old_units if old_units[unit] != new_units[unit]]
    assert changed_ids == list(UNITS)
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "FORM_BEFORE_THIS_REVIEW.md").open("xb").write(before)
    save("PRESERVATION_BEFORE_THIS_REVIEW.json", {"created_utc": now.isoformat(), "files": baseline})
    save("HUMAN_REVIEW_RECEIPT.json", {
        "version": "cp1-chat-human-re-review462-r028",
        "recorded_utc": now.isoformat(),
        "recorded_date_shanghai": now.astimezone(timezone(timedelta(hours=8))).date().isoformat(),
        "global_rank": 462,
        "original_query": "How much did Avatar: The Way of Water earn in its debut weekend at U.S. and worldwide?",
        "user_decision_message_verbatim": MESSAGE,
        "reviewer_identity_source": "Earlier explicit identity supplied by same user in this chat.",
        "actual_human_review_date": "2026-10-23", "components": component_receipts,
        "source_attestation_limit": "Collective examination of presented reference links reported; no per-URL examination or clock time invented.",
        "formal_PASS_created": False, "formal_closeout_performed": False,
        "benchmark_comparison_unchanged": True,
        "T0_utc": "2026-10-03T07:18:08.027012Z",
        "protocol_sha256": "1606d900490ae65785aff3307a90c52fd36820691e54eda2d16a1e099c10c9d1",
        "new_source_lookup_or_screening": False,
        "action_type": "Transcription of explicit human rejections for two components of one raw record.",
        "fresh_full_preflight_not_claimed": True, "fast_gate_passed_before_transcription": True,
        "prior_same_chat_actual_AppContainer_preflight_evidence": "outputs/cp1_isolation/r001/checks/20261022T162003767418Z/ISOLATION_PREFLIGHT.json",
        "selection_or_dispatch_performed": False,
        "form_sha256_before": sha(before), "form_sha256_after": sha(after),
        "only_unit_human_fields_changed": list(UNITS), "shared_form_header_unchanged": True})
    assert FORM.read_bytes() == before
    FORM.write_bytes(after)
    (OUT / "FORM_AFTER_THIS_REVIEW.md").open("xb").write(after)
    ledger = json.loads((FOLLOWUP / "COMPONENT_FOLLOWUP_LEDGER.json").read_text(encoding="utf-8"))["components"]
    pending = [u["unit_id"] for u in ledger if u["assistant_suggested_decision"] == "待核实"]
    human = {}
    for uid in pending:
        values = re.findall(r"^\| 审核结论 \|([^|\r\n]*)\|", new_units[uid], re.M)
        assert len(values) == 1
        human[uid] = values[0].strip() or None
    unreviewed = [uid for uid in pending if human[uid] is None]
    counts = {label: list(human.values()).count(label) for label in ["可采纳", "不采纳", "待核实"]}
    assert len(pending) == 8 and len(unreviewed) == 0
    assert counts == {"可采纳": 3, "不采纳": 5, "待核实": 0}
    save("REVIEW_PROGRESS_AFTER_THIS_RECEIPT.json", {
        "created_utc": now.isoformat(), "initial_pending_component_count": 8,
        "human_dispositions_received": human, "human_disposition_counts": counts,
        "original_pending_components_without_human_disposition": unreviewed,
        "original_pending_components_without_human_disposition_count": 0,
        "all_initial8_have_human_dispositions": True,
        "separate_source_followup_status_preserved": {
            "rgb:en_refine:162#c001": "Prior acceptance preserved; new313/LARA sources await direct human review.",
            "rgb:en_refine:112#c001": "Human acceptance preserved; exact examined source and T0 role coverage await documentation."},
        "initial_other5_assistant_suggestions_not_recast_as_new_human_attestations": True,
        "all_formal_screening_complete": False,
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
        "changed_human_blocks": changed_ids, "other11_human_blocks_unchanged": True,
        "all_other_form_content_byte_identical": True,
        "historical_batch_form_and_sealed_ledger_unchanged": True, "all_prior_receipts_unchanged": True,
        "benchmark_comparison_unchanged": True, "record305_and345_followup_status_unchanged": True,
        "new_source_lookup_performed": False, "formal_selection_or_closeout_performed": False})
    save("ARTIFACT_HASH_MANIFEST.json", {
        "created_utc": now.isoformat(),
        "files": {p.name: sha(p.read_bytes()) for p in sorted(OUT.iterdir()) if p.is_file()},
        "script_sha256": sha(Path(__file__).read_bytes())})
    print(json.dumps({"registered": list(UNITS), "rank": 462, "decisions": ["不采纳", "不采纳"],
                      "actual_review_date": "2026-10-23", "remaining_original_without_human_disposition": 0,
                      "source_followup305_and345_remains_open": True, "receipt": str(OUT)}, ensure_ascii=False))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

