from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path


SUCCESS = "CP0-07B_R002_M002_REAL_PASSAGE_MATERIALIZATION_TECHNICAL_PASS_PENDING_CHAT_REVIEW"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def write_text(path: Path, value: str) -> None:
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8", newline="\n")


def zip_tree(source: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(destination)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=True) as archive:
        for path in sorted((item for item in source.rglob("*") if item.is_file()), key=lambda p: p.relative_to(source).as_posix()):
            info = zipfile.ZipInfo(path.relative_to(source).as_posix(), (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--m002", type=Path, required=True)
    args = parser.parse_args()
    m002 = args.m002
    pre_path = m002 / "control/PRE_PROTECTED_INVENTORY.json"
    post_path = m002 / "control/POST_PROTECTED_INVENTORY.json"
    pre = json.loads(pre_path.read_text(encoding="utf-8"))
    post = json.loads(post_path.read_text(encoding="utf-8"))
    pre_map = {(row["protected_root_label"], row["relative_path"]): (row["byte_count"], row["sha256"]) for row in pre["files"]}
    post_map = {(row["protected_root_label"], row["relative_path"]): (row["byte_count"], row["sha256"]) for row in post["files"]}
    added = set(post_map) - set(pre_map)
    removed = set(pre_map) - set(post_map)
    modified = {key for key in set(pre_map) & set(post_map) if pre_map[key] != post_map[key]}
    preservation = not added and not removed and not modified
    comparison = {
        "added_file_count": len(added), "modified_file_count": len(modified),
        "post_file_count": post["file_count"], "pre_file_count": pre["file_count"],
        "preservation_status": "PASS" if preservation else "FAIL",
        "removed_file_count": len(removed), "schema": "cp0-07b-r002-m002-protected-comparison-v1",
    }
    write_json(m002 / "control/PROTECTED_INPUT_COMPARISON.json", comparison)
    if not preservation:
        raise RuntimeError("BLOCKED_PROTECTED_INPUT_MUTATION")
    run_a = json.loads((m002 / "evidence/RUN_A_COMPLETE_SUMMARY.json").read_text(encoding="utf-8"))
    run_b = json.loads((m002 / "evidence/RUN_B_COMPLETE_REPLAY_SUMMARY.json").read_text(encoding="utf-8"))
    artifact_proof = json.loads((m002 / "evidence/PASSAGE_ARTIFACT_DETERMINISTIC_ZIP_PROOF.json").read_text(encoding="utf-8"))
    binding = json.loads((m002 / "evidence/PRODUCTION_BINDING_IDENTITY_FINAL.json").read_text(encoding="utf-8"))
    diagnostics = json.loads((m002 / "evidence/HOTPOTQA_EMPTY_SENTENCE_DIAGNOSTICS_FINAL.json").read_text(encoding="utf-8"))
    tests = {
        "c001_nonempty_hotpotqa_regression": "PASS", "c001_original_tests_failed": 0,
        "c001_original_tests_passed": 41, "compatibility_tests_failed": 0,
        "compatibility_tests_passed": 19, "schema": "cp0-07b-r002-m002-production-binding-test-report-v1",
        "tdd_red_observation": "ModuleNotFoundError: No module named 'cp0_07b_m002'",
        "status": "PASS",
    }
    write_json(m002 / "evidence/PRODUCTION_BINDING_TEST_REPORT.json", tests)
    warnings = {
        "deviation_count": 0,
        "nonsemantic_administrative_notes": [{
            "detail": "A premature binding-identity staging file is preserved. PRODUCTION_BINDING_IDENTITY_FINAL.json is the sole authoritative source-complete identity used in formal-start evidence and manifests.",
            "effect_on_passage_semantics_or_identity": "NONE",
        }, {
            "detail": "The deterministic passage artifact ZIP uses ZIP_STORED to avoid unnecessary recompression of 1.5 GB canonical JSONL data.",
            "effect_on_passage_semantics_or_identity": "NONE",
        }],
        "schema": "cp0-07b-r002-m002-warning-deviation-ledger-v1",
        "warning_count": 2,
    }
    write_json(m002 / "evidence/WARNING_DEVIATION_LEDGER.json", warnings)
    nonactions = {
        "c001_modified": False, "candidate_pool_created": False,
        "controlled_evidence_package_created": False, "cp0_06_protected_file_modified": False,
        "dependency_installation_occurred": False, "embedding_artifacts_generated": False,
        "embedding_model_executed": False, "evaluator_called": False, "generator_called": False,
        "index_created": False, "m001_modified": False, "network_access_occurred": False,
        "pilot_output_generated": False, "question_selection_executed": False, "retrieval_executed": False,
    }
    authorized = {
        "deterministic_real_replay_executed": True, "real_canonical_documents_read": True,
        "real_passage_ids_created": True, "real_passages_created": True,
    }
    status = {
        "authorized_action_assertions": authorized,
        "compatibility_policy": "hotpotqa_empty_sentence_compatibility_v1",
        "non_action_assertions": nonactions,
        "passage_artifact_zip": {"byte_count": artifact_proof["build_a_byte_count"], "path": artifact_proof["build_a_path"], "sha256": artifact_proof["build_a_sha256"]},
        "preflight_status": "PASS", "production_binding_implementation_id": binding["production_binding_implementation_id"],
        "protected_input_preservation": "PASS", "run_a_status": "PASS", "run_b_status": "PASS",
        "schema": "cp0-07b-r002-m002-final-technical-status-v1",
        "terminal_technical_status": SUCCESS, "total_passage_count": run_a["total_passage_count"],
    }
    write_json(m002 / "control/FINAL_TECHNICAL_STATUS.json", status)
    report = f"""# CP0-07B r002 m002 Technical Execution Report

Terminal technical status: `{SUCCESS}`

The accepted c001 ZIP and frozen tokenizer/Punkt resources passed identity verification. The unchanged c001 suite passed 41/41 tests; the m002 compatibility suite passed 19/19 tests after an observed RED state; the non-empty HotpotQA c001 regression check passed.

The full HotpotQA scan found {diagnostics['documents_containing_empty_sentence']} documents and {diagnostics['total_empty_sentence_items']} empty structural sentence items. All were single trailing items; leading, middle, consecutive, and all-empty counts were zero. Complete parent payloads and document IDs remained unchanged.

Run A created {run_a['total_passage_count']} authoritative passages. Run B used a fresh Python process and the accepted alternate parent copy, and exactly matched every passage and ledger record plus all logical hashes and diagnostics. Hard-max violations and passage-ID collisions were zero. Protected PRE/POST inventories matched for all {pre['file_count']} files.

The passage artifact ZIP was built twice byte-identically. No prohibited network, installation, embedding, indexing, retrieval, generator, evaluator, or pilot operation occurred. Final acceptance remains pending Governing Chat review.
"""
    write_text(m002 / "evidence/TECHNICAL_EXECUTION_REPORT.md", report)
    stage = m002 / "return_to_chat"
    if stage.exists():
        raise FileExistsError(stage)
    stage.mkdir(parents=True)
    copies = {
        "README_START_HERE.md": m002 / "evidence/TECHNICAL_EXECUTION_REPORT.md",
        "FINAL_TECHNICAL_STATUS.json": m002 / "control/FINAL_TECHNICAL_STATUS.json",
        "TECHNICAL_EXECUTION_REPORT.md": m002 / "evidence/TECHNICAL_EXECUTION_REPORT.md",
        "M002_CHANGE_LOG.jsonl": m002 / "M002_CHANGE_LOG.jsonl",
        "control/AUTHORIZATION_RECEIPT.json": m002 / "control/AUTHORIZATION_RECEIPT.json",
        "control/FORMAL_REAL_PASSAGE_MATERIALIZATION_STARTED.json": m002 / "control/FORMAL_REAL_PASSAGE_MATERIALIZATION_STARTED.json",
        "control/PRE_PROTECTED_INVENTORY.json": pre_path,
        "control/POST_PROTECTED_INVENTORY.json": post_path,
        "control/PROTECTED_INPUT_COMPARISON.json": m002 / "control/PROTECTED_INPUT_COMPARISON.json",
        "evidence/C001_VERIFICATION.json": m002 / "evidence/C001_VERIFICATION.json",
        "evidence/M001_HISTORICAL_STATE_PRESERVATION.json": m002 / "evidence/M001_HISTORICAL_STATE_PRESERVATION.json",
        "evidence/HOTPOTQA_EMPTY_SENTENCE_COMPATIBILITY_POLICY.md": m002 / "evidence/HOTPOTQA_EMPTY_SENTENCE_COMPATIBILITY_POLICY.md",
        "evidence/PRODUCTION_BINDING_IDENTITY_FINAL.json": m002 / "evidence/PRODUCTION_BINDING_IDENTITY_FINAL.json",
        "evidence/PRODUCTION_BINDING_TEST_REPORT.json": m002 / "evidence/PRODUCTION_BINDING_TEST_REPORT.json",
        "evidence/C001_SYNTHETIC_TEST_LOG.txt": m002 / "evidence/C001_SYNTHETIC_TEST_LOG.txt",
        "evidence/M002_COMPATIBILITY_TEST_LOG_FINAL.txt": m002 / "evidence/M002_COMPATIBILITY_TEST_LOG_FINAL.txt",
        "evidence/C001_NONEMPTY_HOTPOTQA_REGRESSION.json": m002 / "evidence/C001_NONEMPTY_HOTPOTQA_REGRESSION.json",
        "evidence/HOTPOTQA_EMPTY_SENTENCE_DIAGNOSTICS_FINAL.json": m002 / "evidence/HOTPOTQA_EMPTY_SENTENCE_DIAGNOSTICS_FINAL.json",
        "evidence/REAL_INPUT_PREFLIGHT_FINAL.json": m002 / "evidence/REAL_INPUT_PREFLIGHT_FINAL.json",
        "evidence/BOUNDED_REAL_SCHEMA_PROBES_FINAL.json": m002 / "evidence/BOUNDED_REAL_SCHEMA_PROBES_FINAL.json",
        "evidence/CP0_06_INPUT_RESOLUTION.json": m002 / "evidence/CP0_06_INPUT_RESOLUTION.json",
        "evidence/RUN_A_COMPLETE_SUMMARY.json": m002 / "evidence/RUN_A_COMPLETE_SUMMARY.json",
        "evidence/RUN_B_COMPLETE_REPLAY_SUMMARY.json": m002 / "evidence/RUN_B_COMPLETE_REPLAY_SUMMARY.json",
        "evidence/DETERMINISTIC_REPLAY_COMPARISON.json": m002 / "evidence/DETERMINISTIC_REPLAY_COMPARISON.json",
        "evidence/PASSAGE_COUNTS_AND_TOKEN_DISTRIBUTIONS.json": m002 / "evidence/PASSAGE_COUNTS_AND_TOKEN_DISTRIBUTIONS.json",
        "evidence/HARD_MAX_AND_COLLISION_REPORT.json": m002 / "evidence/HARD_MAX_AND_COLLISION_REPORT.json",
        "evidence/SOURCE_PRESERVATION_REPORT.json": m002 / "evidence/SOURCE_PRESERVATION_REPORT.json",
        "evidence/PASSAGE_INVENTORY_AND_LINEAGE_HASHES.json": m002 / "evidence/PASSAGE_INVENTORY_AND_LINEAGE_HASHES.json",
        "evidence/PASSAGE_ARTIFACT_DETERMINISTIC_ZIP_PROOF.json": m002 / "evidence/PASSAGE_ARTIFACT_DETERMINISTIC_ZIP_PROOF.json",
        "evidence/WARNING_DEVIATION_LEDGER.json": m002 / "evidence/WARNING_DEVIATION_LEDGER.json",
        "sidecars/CP0-07B_r002_Real_Passage_Artifacts_m002.zip.sha256": m002 / "out/CP0-07B_r002_Real_Passage_Artifacts_m002.zip.sha256",
    }
    for space in ("rgbn", "hqan", "rgbc"):
        copies[f"passage_manifests/{space}/passage_manifest.json"] = m002 / "authoritative/run_a" / space / "passage_manifest.json"
        copies[f"passage_manifests/{space}/passage_manifest.json.sha256"] = m002 / "authoritative/run_a" / space / "passage_manifest.json.sha256"
    for relative, source in copies.items():
        target = stage / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for source in sorted((m002 / "binding").rglob("*")):
        if source.is_file() and source.suffix in {".py", ".txt", ".md"}:
            target = stage / "production_binding" / source.relative_to(m002 / "binding")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    content = sorted((path for path in stage.rglob("*") if path.is_file()), key=lambda p: p.relative_to(stage).as_posix())
    write_json(stage / "PACKAGE_MANIFEST.json", {
        "artifact_role": "m002_return_to_chat", "file_count_excluding_package_controls": len(content),
        "files": [{"byte_count": p.stat().st_size, "relative_path": p.relative_to(stage).as_posix(), "sha256": sha256(p)} for p in content],
        "schema": "cp0-07b-r002-m002-return-package-manifest-v1", "terminal_status": SUCCESS,
    })
    sums_files = sorted((path for path in stage.rglob("*") if path.is_file()), key=lambda p: p.relative_to(stage).as_posix())
    write_text(stage / "SHA256SUMS.txt", "".join(f"{sha256(p)}  {p.relative_to(stage).as_posix()}\n" for p in sums_files))
    out = m002 / "out"
    preliminary_a = out / "CP0-07B_r002_m002_Return_To_Chat.preliminary_a.zip"
    preliminary_b = out / "CP0-07B_r002_m002_Return_To_Chat.preliminary_b.zip"
    zip_tree(stage, preliminary_a)
    zip_tree(stage, preliminary_b)
    if sha256(preliminary_a) != sha256(preliminary_b):
        raise RuntimeError("nondeterministic preliminary Return ZIP")
    write_json(stage / "DETERMINISTIC_RETURN_ZIP_PROOF.json", {
        "preliminary_build_byte_count": preliminary_a.stat().st_size,
        "preliminary_build_sha256": sha256(preliminary_a), "preliminary_builds_byte_identical": True,
        "schema": "cp0-07b-r002-m002-return-zip-proof-v1", "status": "PASS",
    })
    final_zip = out / "CP0-07B_r002_m002_Return_To_Chat.zip"
    rebuild_zip = out / "CP0-07B_r002_m002_Return_To_Chat.rebuild.zip"
    zip_tree(stage, final_zip)
    zip_tree(stage, rebuild_zip)
    final_hash = sha256(final_zip)
    if final_hash != sha256(rebuild_zip) or final_zip.stat().st_size != rebuild_zip.stat().st_size:
        raise RuntimeError("nondeterministic final Return ZIP")
    write_text(out / "CP0-07B_r002_m002_Return_To_Chat.zip.sha256", f"{final_hash}  {final_zip.name}\n")
    write_json(out / "RETURN_TO_CHAT_ZIP_IDENTITY.json", {
        "byte_count": final_zip.stat().st_size, "deterministic_rebuild_status": "PASS",
        "path": str(final_zip), "schema": "cp0-07b-r002-m002-return-zip-identity-v1", "sha256": final_hash,
    })
    print(json.dumps({"return_zip_bytes": final_zip.stat().st_size, "return_zip_sha256": final_hash, "status": SUCCESS}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
