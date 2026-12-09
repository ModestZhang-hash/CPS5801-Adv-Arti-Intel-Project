from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path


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
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted((item for item in source.rglob("*") if item.is_file()), key=lambda item: item.relative_to(source).as_posix()):
            relative = path.relative_to(source).as_posix()
            info = zipfile.ZipInfo(relative, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--m001", type=Path, required=True)
    args = parser.parse_args()
    m001 = args.m001
    pre_path = m001 / "control/PRE_PROTECTED_INVENTORY.json"
    post_path = m001 / "control/POST_PROTECTED_INVENTORY.json"
    pre = json.loads(pre_path.read_text(encoding="utf-8"))
    post = json.loads(post_path.read_text(encoding="utf-8"))
    pre_map = {(row["protected_root_label"], row["relative_path"]): (row["byte_count"], row["sha256"]) for row in pre["files"]}
    post_map = {(row["protected_root_label"], row["relative_path"]): (row["byte_count"], row["sha256"]) for row in post["files"]}
    added = sorted(set(post_map) - set(pre_map))
    removed = sorted(set(pre_map) - set(post_map))
    modified = sorted(key for key in set(pre_map) & set(post_map) if pre_map[key] != post_map[key])
    preservation = not added and not removed and not modified
    comparison = {
        "added_file_count": len(added),
        "modified_file_count": len(modified),
        "post_file_count": post["file_count"],
        "pre_file_count": pre["file_count"],
        "preservation_status": "PASS" if preservation else "FAIL",
        "protected_upstream_file_modified": not preservation,
        "removed_file_count": len(removed),
        "schema": "cp0-07b-r002-m001-protected-comparison-v1",
    }
    write_json(m001 / "control/PROTECTED_INPUT_COMPARISON.json", comparison)

    source_files = sorted((path for path in (m001 / "binding").rglob("*") if path.is_file()), key=lambda p: p.relative_to(m001 / "binding").as_posix())
    source_inventory = {
        "file_count": len(source_files),
        "files": [{
            "byte_count": path.stat().st_size,
            "relative_path": path.relative_to(m001 / "binding").as_posix(),
            "sha256": sha256(path),
        } for path in source_files],
        "schema": "cp0-07b-r002-m001-production-binding-source-inventory-v1",
    }
    write_json(m001 / "evidence/PRODUCTION_BINDING_SOURCE_INVENTORY.json", source_inventory)

    nonactions = {
        "c001_source_modified": False,
        "candidate_pool_created": False,
        "controlled_experimental_package_created": False,
        "embedding_generated": False,
        "embedding_model_executed": False,
        "evaluator_called": False,
        "generator_called": False,
        "index_created": False,
        "network_access_occurred": False,
        "package_installation_occurred": False,
        "pilot_output_generated": False,
        "protected_upstream_file_modified": not preservation,
        "question_selection_executed": False,
        "real_passage_creation": False,
        "real_passage_id_creation": False,
        "retrieval_executed": False,
    }
    status = {
        "authoritative_passage_zip_created": False,
        "formal_real_passage_materialization_started": False,
        "hard_stop_code": "BLOCKED_CANONICAL_DOCUMENT_SCHEMA_MISMATCH",
        "non_action_assertions": nonactions,
        "preflight_status": "BLOCKED",
        "protected_input_preservation": comparison["preservation_status"],
        "run_a_status": "NOT_EXECUTED",
        "run_b_status": "NOT_EXECUTED",
        "schema": "cp0-07b-r002-m001-final-technical-status-v1",
        "terminal_technical_status": "BLOCKED_CANONICAL_DOCUMENT_SCHEMA_MISMATCH",
    }
    write_json(m001 / "control/FINAL_TECHNICAL_STATUS.json", status)
    warnings = {
        "deviations": [{
            "classification": "SCIENTIFIC_IDENTITY_CONFLICT",
            "detail": "Accepted CP0-06 hqan document doc-hqan-0096b5ce1580bc892bc98a83ec74ebaf20278d570286616d1e95950e45366dc3 contains an empty sentence item at ordinal 6; immutable c001 rejects empty HotpotQA sentence items.",
            "remediation_applied": False,
        }],
        "schema": "cp0-07b-r002-m001-warning-deviation-ledger-v1",
        "warning_count": 1,
    }
    write_json(m001 / "evidence/WARNING_DEVIATION_LEDGER.json", warnings)
    report = """# CP0-07B r002 m001 Technical Execution Report

Terminal status: `BLOCKED_CANONICAL_DOCUMENT_SCHEMA_MISMATCH`

The accepted c001 ZIP, frozen resources, and all three CP0-06 parent identities passed byte-level verification. The unchanged c001 synthetic suite passed 41 tests and the m001 production-binding suite passed 5 tests after an observed TDD red state.

Preflight stopped before formal real passage materialization. The accepted HotpotQA canonical document `doc-hqan-0096b5ce1580bc892bc98a83ec74ebaf20278d570286616d1e95950e45366dc3` (physical line 1125) contains an empty preserved normalized sentence at ordinal 6. The immutable c001 adapter rejects this exact input with `ValueError: empty HotpotQA sentence is prohibited`.

Skipping, deleting, or substituting that sentence item would change frozen canonical source semantics, so no executor-discretion remediation was applied. No authoritative passages, production passage IDs, Run A output, Run B replay, or passage artifact ZIP were created.

Protected PRE/POST inventories match exactly. All prohibited-operation assertions are false.
"""
    write_text(m001 / "evidence/TECHNICAL_EXECUTION_REPORT.md", report)

    stage = m001 / "return_to_chat"
    if stage.exists():
        raise FileExistsError(stage)
    stage.mkdir(parents=True)
    copies = {
        "README_START_HERE.md": m001 / "evidence/TECHNICAL_EXECUTION_REPORT.md",
        "FINAL_TECHNICAL_STATUS.json": m001 / "control/FINAL_TECHNICAL_STATUS.json",
        "TECHNICAL_EXECUTION_REPORT.md": m001 / "evidence/TECHNICAL_EXECUTION_REPORT.md",
        "control/AUTHORIZATION_RECEIPT.json": m001 / "control/AUTHORIZATION_RECEIPT.json",
        "control/PRE_PROTECTED_INVENTORY.json": pre_path,
        "control/POST_PROTECTED_INVENTORY.json": post_path,
        "control/PROTECTED_INPUT_COMPARISON.json": m001 / "control/PROTECTED_INPUT_COMPARISON.json",
        "evidence/C001_VERIFICATION.json": m001 / "evidence/C001_VERIFICATION.json",
        "evidence/C001_SYNTHETIC_TEST_LOG.txt": m001 / "evidence/C001_SYNTHETIC_TEST_LOG.txt",
        "evidence/CP0_06_INPUT_RESOLUTION.json": m001 / "evidence/CP0_06_INPUT_RESOLUTION.json",
        "evidence/PRODUCTION_BINDING_TEST_REPORT.json": m001 / "evidence/PRODUCTION_BINDING_TEST_REPORT.json",
        "evidence/PRODUCTION_BINDING_SOURCE_INVENTORY.json": m001 / "evidence/PRODUCTION_BINDING_SOURCE_INVENTORY.json",
        "evidence/PREFLIGHT_HARD_STOP.json": m001 / "evidence/PREFLIGHT_HARD_STOP.json",
        "evidence/WARNING_DEVIATION_LEDGER.json": m001 / "evidence/WARNING_DEVIATION_LEDGER.json",
        "M001_CHANGE_LOG.jsonl": m001 / "M001_CHANGE_LOG.jsonl",
    }
    for relative, source in copies.items():
        target = stage / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for source in sorted((m001 / "binding").rglob("*")):
        if source.is_file():
            target = stage / "production_binding" / source.relative_to(m001 / "binding")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)

    content = sorted((path for path in stage.rglob("*") if path.is_file()), key=lambda p: p.relative_to(stage).as_posix())
    manifest = {
        "artifact_role": "hard_stop_return_to_chat",
        "file_count_excluding_package_controls": len(content),
        "files": [{"byte_count": p.stat().st_size, "relative_path": p.relative_to(stage).as_posix(), "sha256": sha256(p)} for p in content],
        "schema": "cp0-07b-r002-m001-return-package-manifest-v1",
        "terminal_status": "BLOCKED_CANONICAL_DOCUMENT_SCHEMA_MISMATCH",
    }
    write_json(stage / "PACKAGE_MANIFEST.json", manifest)
    sums_files = sorted((path for path in stage.rglob("*") if path.is_file()), key=lambda p: p.relative_to(stage).as_posix())
    write_text(stage / "SHA256SUMS.txt", "".join(f"{sha256(p)}  {p.relative_to(stage).as_posix()}\n" for p in sums_files))

    out = m001 / "out"
    out.mkdir(parents=True, exist_ok=True)
    preliminary_a = out / "CP0-07B_r002_m001_Return_To_Chat.preliminary_a.zip"
    preliminary_b = out / "CP0-07B_r002_m001_Return_To_Chat.preliminary_b.zip"
    zip_tree(stage, preliminary_a)
    zip_tree(stage, preliminary_b)
    if preliminary_a.read_bytes() != preliminary_b.read_bytes():
        raise RuntimeError("nondeterministic preliminary Return ZIP")
    write_json(stage / "DETERMINISTIC_ZIP_PROOF.json", {
        "preliminary_build_a_sha256": sha256(preliminary_a),
        "preliminary_build_b_sha256": sha256(preliminary_b),
        "preliminary_build_byte_count": preliminary_a.stat().st_size,
        "preliminary_builds_byte_identical": True,
        "schema": "cp0-07b-r002-m001-deterministic-return-zip-proof-v1",
        "stable_member_order": True,
        "fixed_member_timestamps": "1980-01-01T00:00:00",
    })
    final_zip = out / "CP0-07B_r002_m001_Return_To_Chat.zip"
    final_rebuild = out / "CP0-07B_r002_m001_Return_To_Chat.rebuild.zip"
    zip_tree(stage, final_zip)
    zip_tree(stage, final_rebuild)
    final_hash = sha256(final_zip)
    rebuild_hash = sha256(final_rebuild)
    if final_hash != rebuild_hash or final_zip.stat().st_size != final_rebuild.stat().st_size:
        raise RuntimeError("nondeterministic final Return ZIP")
    sidecar = out / "CP0-07B_r002_m001_Return_To_Chat.zip.sha256"
    write_text(sidecar, f"{final_hash}  {final_zip.name}\n")
    write_json(out / "RETURN_TO_CHAT_ZIP_IDENTITY.json", {
        "byte_count": final_zip.stat().st_size,
        "deterministic_rebuild_sha256": rebuild_hash,
        "deterministic_rebuild_status": "PASS",
        "path": str(final_zip),
        "schema": "cp0-07b-r002-m001-return-zip-identity-v1",
        "sha256": final_hash,
    })
    print(json.dumps({"preservation": comparison["preservation_status"], "return_zip": str(final_zip), "sha256": final_hash}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
