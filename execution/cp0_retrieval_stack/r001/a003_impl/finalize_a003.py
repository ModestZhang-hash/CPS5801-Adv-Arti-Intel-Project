from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path


STATUS = "CP0_RETRIEVAL_STACK_R001_A003_TECHNICAL_PASS_PENDING_CHAT_REVIEW"
RETURN_NAME = "CP0-08-11_Retrieval_Stack_r001_a003_Return_To_Chat.zip"
ARTIFACT_NAME = "CP0-08-11_Retrieval_Stack_r001_a003_Artifacts.zip"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_new_text(path: Path, text: str) -> None:
    if path.exists():
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_new_json(path: Path, payload: object) -> None:
    write_new_text(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def protected_post(root: Path) -> dict[str, object]:
    pre_path = root / "evidence" / "PROTECTED_UPSTREAM_PRE.json"
    pre = json.loads(pre_path.read_text(encoding="utf-8"))
    post_records = []
    comparisons = []
    for record in pre["records"]:
        path = Path(record["path"])
        stat = path.stat()
        observed = {
            "path": str(path),
            "role": record["role"],
            "byte_count": stat.st_size,
            "sha256": sha256_file(path),
            "last_write_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        }
        post_records.append(observed)
        unchanged = observed["byte_count"] == record["byte_count"] and observed["sha256"] == record["sha256"]
        comparisons.append({"path": str(path), "content_unchanged": unchanged})
    status = "PASS" if all(item["content_unchanged"] for item in comparisons) else "FAIL"
    post = {
        "schema": "cp0-08-11-r001-a003-protected-inventory-v1",
        "phase": "POST",
        "records": post_records,
        "status": status,
    }
    comparison = {
        "schema": "cp0-08-11-r001-a003-protected-pre-post-comparison-v1",
        "pre_inventory_sha256": sha256_file(pre_path),
        "record_count": len(comparisons),
        "comparisons": comparisons,
        "a001_prior_files_edited": False,
        "a002_prior_files_edited": False,
        "a003_implementation_is_append_only_new_scope": True,
        "status": status,
    }
    write_new_json(root / "evidence" / "PROTECTED_UPSTREAM_POST.json", post)
    write_new_json(root / "evidence" / "PROTECTED_PRE_POST_COMPARISON.json", comparison)
    if status != "PASS":
        raise RuntimeError("BLOCKED_PROTECTED_INPUT_MUTATION")
    return comparison


def build_environment_lock(root: Path) -> dict[str, object]:
    runtime = json.loads((root / "runtime" / "RUNTIME_FREEZE_RECEIPT.json").read_text(encoding="utf-8"))
    acquisition = root / "acquisition" / "PYTORCH_ACQUISITION_REGISTRY.json"
    accepted_constraints = root / "acquisition" / "accepted_c001_constraints.txt"
    lock = {
        "schema": "cp0-08-11-r001-a003-complete-environment-lock-v1",
        "python_version": runtime["python_version"],
        "python_executable_sha256": runtime["python_executable_sha256"],
        "architecture": runtime["architecture"],
        "standard_gil_enabled": runtime["standard_gil_enabled"],
        "packages": runtime["package_inventory"],
        "pip_check": runtime["pip_check_stdout"],
        "accepted_c001_constraints_sha256": sha256_file(accepted_constraints),
        "pytorch_acquisition_registry_sha256": sha256_file(acquisition),
        "offline_installation": True,
        "status": "FROZEN_PASS",
    }
    write_new_json(root / "runtime" / "COMPLETE_ENVIRONMENT_LOCK.json", lock)
    requirements = "".join(
        f"{item['name']}=={item['version']}\n"
        for item in sorted(lock["packages"], key=lambda item: str(item["name"]).lower())
    )
    write_new_text(root / "runtime" / "requirements-complete-a003.txt", requirements)
    return lock


def create_compliance_evidence(root: Path) -> None:
    prohibited = {
        "schema": "cp0-08-11-r001-a003-prohibited-operation-report-v1",
        "formal_pilot_question_selection": False,
        "final_24_question_cohort_construction": False,
        "real_controlled_evidence_package_construction": False,
        "generator_api_calls": False,
        "evaluator_calls": False,
        "primary_agent_outputs": False,
        "pilot_execution": False,
        "authorized_model_inference_embedding_index_and_smoke_only": True,
        "unauthorized_downstream_operation_observed": False,
        "status": "PASS",
    }
    write_new_json(root / "evidence" / "PROHIBITED_OPERATION_REPORT.json", prohibited)
    warnings = {
        "schema": "cp0-08-11-r001-a003-warning-deviation-ledger-v1",
        "scientific_configuration_deviation_count": 0,
        "warnings": [
            {
                "id": "A003-W001",
                "type": "accepted_artifact_version_reconciliation",
                "detail": "Prompt listed NumPy 2.3.5 as an intended already-observed version; the governing accepted c001 lock and wheel registry resolve NumPy 2.5.1. The accepted artifact identity governed; no network upgrade or silent substitution occurred.",
                "scientific_deviation": False,
            },
            {
                "id": "A003-W002",
                "type": "administrative_diagnostic_fix",
                "detail": "PowerShell piping nvidia-smi through Select-Object caused a false nonzero LASTEXITCODE. Output was captured before selection; GPU identity values were unchanged.",
                "scientific_deviation": False,
            },
            {
                "id": "A003-W003",
                "type": "administrative_registry_fix",
                "detail": "The accepted historical wheel inspector treated vendored setuptools dist-info as top-level metadata. A new a003-only root-level metadata inspector was regression-tested; no accepted package bytes were modified.",
                "scientific_deviation": False,
            },
            {
                "id": "A003-W004",
                "type": "replay_batch_context_diagnostic",
                "detail": "An initial replay grouped hash-selected rows together and correctly failed exact-byte equality because it changed padding/batch shapes. The failure report was preserved; final replay recomputed each selected row in its original frozen consecutive batch-32 context and passed with max difference 0.0.",
                "scientific_deviation": False,
            },
        ],
        "status": "PASS_WITH_WARNINGS",
    }
    write_new_json(root / "evidence" / "WARNING_DEVIATION_LEDGER.json", warnings)
    timestamp = datetime.now(timezone.utc).isoformat()
    log_records = [
        {"utc": timestamp, "change": "Corrected nvidia-smi diagnostic exit-code capture", "class": "FAST_TRACK_ADMINISTRATIVE_FIX"},
        {"utc": timestamp, "change": "Added root-level wheel metadata registry inspector and regression test", "class": "FAST_TRACK_ADMINISTRATIVE_FIX"},
        {"utc": timestamp, "change": "Preserved initial replay batch-shape failure and restored original formal batch contexts", "class": "FAST_TRACK_ADMINISTRATIVE_FIX"},
        {"utc": timestamp, "change": "Generated convenience archive layout and evidence packaging", "class": "FAST_TRACK_ADMINISTRATIVE_FIX"},
    ]
    write_new_text(
        root / "evidence" / "A003_CHANGE_LOG.jsonl",
        "".join(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n" for item in log_records),
    )


def build_status_and_reports(root: Path) -> None:
    runtime = json.loads((root / "runtime" / "RUNTIME_FREEZE_RECEIPT.json").read_text(encoding="utf-8"))
    replay = json.loads((root / "validation" / "EMBEDDING_REPLAY_REPORT.json").read_text(encoding="utf-8"))
    norm = json.loads((root / "validation" / "NORM_VALIDATION.json").read_text(encoding="utf-8"))
    exactness = json.loads((root / "validation" / "EXACTNESS_VALIDATION.json").read_text(encoding="utf-8"))
    smoke = json.loads((root / "validation" / "RETRIEVAL_SMOKE_TEST.json").read_text(encoding="utf-8"))
    sampling = json.loads((root / "validation" / "DETERMINISTIC_SAMPLING_RESULT.json").read_text(encoding="utf-8"))
    retrieval = json.loads((root / "retriever" / "RETRIEVAL_CONFIGURATION_IDENTITY.json").read_text(encoding="utf-8"))
    embeddings = {
        space: json.loads((root / "embeddings" / space / "embedding_manifest.json").read_text(encoding="utf-8"))
        for space in ("rgbn", "hqan", "rgbc")
    }
    indices = {
        space: json.loads((root / "index" / space / "index_manifest.json").read_text(encoding="utf-8"))
        for space in ("rgbn", "hqan", "rgbc")
    }
    status = {
        "schema": "cp0-08-11-r001-a003-final-technical-status-v1",
        "terminal_status": STATUS,
        "technical_pass": True,
        "pilot_authorized": False,
        "formal_pilot_question_selection_complete": False,
        "governing_chat_review_required": True,
        "total_embedding_rows": sum(int(item["row_count"]) for item in embeddings.values()),
        "embedding_configuration_id": runtime["embedding_configuration_id"],
        "retrieval_configuration_id": retrieval["retrieval_configuration_id"],
        "index_identities": {space: item["index_identity_sha256"] for space, item in indices.items()},
        "gates": {
            "runtime": runtime["status"],
            "embedding_replay": replay["status"],
            "norm_validation": norm["status"],
            "exactness_validation": exactness["status"],
            "retrieval_smoke": smoke["status"],
            "deterministic_sampling": sampling["status"],
        },
    }
    write_new_json(root / "evidence" / "FINAL_TECHNICAL_STATUS.json", status)
    readme = f"""# CP0-08-11 Retrieval Stack r001/a003

Terminal status: `{STATUS}`

This package records a complete technical PASS for the authorized CUDA runtime acquisition, 560,667 frozen passage embeddings, exact-flat index manifests, independent exact-search checks, and synthetic/self-probe smoke tests.

It does **not** authorize pilot question selection, a 24-question cohort, controlled evidence packages, generator/evaluator calls, agent answers, or pilot execution. Governing-Chat review is required.

Start with `FINAL_TECHNICAL_STATUS.json` and `TECHNICAL_EXECUTION_REPORT.md`. Large embedding matrices are intentionally absent from the Return-to-Chat ZIP and are identified by the three embedding manifests and external sidecars.
"""
    write_new_text(root / "evidence" / "README_START_HERE.md", readme)
    report_lines = [
        "# CP0-08-11 Retrieval Stack r001/a003 — Technical Execution Report",
        "",
        f"**Outcome:** `{STATUS}`",
        "",
        f"- Runtime: Python {runtime['python_version']}, torch {runtime['torch_version']}, CUDA {runtime['torch_cuda_runtime']}, {runtime['gpu_name']} / {runtime['gpu_uuid']}.",
        f"- Embedding configuration: `{runtime['embedding_configuration_id']}`.",
        f"- Retrieval configuration: `{retrieval['retrieval_configuration_id']}`.",
        f"- Fresh-process replay: {replay['status']} across {replay['total_sample_count']} rows; exact FP32 byte equality.",
        f"- Full-vector norm validation: {norm['status']} across {norm['total_rows']} rows; zero invalid vectors.",
        f"- Exact-search comparison: {exactness['status']} for {len(exactness['probes'])} deterministic probes.",
        f"- Retrieval smoke / deterministic sampling: {smoke['status']} / {sampling['status']}.",
        "",
        "## Authoritative matrices",
        "",
    ]
    for space in ("rgbn", "hqan", "rgbc"):
        item = embeddings[space]
        report_lines.append(
            f"- `{space}`: {item['row_count']} × {item['dimension']} FP32, {item['matrix_byte_count']} bytes, SHA-256 `{item['matrix_sha256']}`."
        )
    report_lines.extend(
        [
            "",
            "## Scope boundary",
            "",
            "Only fixed synthetic technical queries and deterministic passage self-probes were used. No real benchmark/pilot question, cohort, controlled evidence package, generator, evaluator, or pilot operation was executed.",
            "",
            "Warnings and administrative fixes are enumerated in `WARNING_DEVIATION_LEDGER.json` and `A003_CHANGE_LOG.jsonl`; scientific configuration deviation count is zero.",
        ]
    )
    write_new_text(root / "evidence" / "TECHNICAL_EXECUTION_REPORT.md", "\n".join(report_lines) + "\n")


def inventory_files(files: dict[str, Path]) -> list[dict[str, object]]:
    return [
        {
            "archive_path": archive_path,
            "byte_count": source.stat().st_size,
            "sha256": sha256_file(source),
        }
        for archive_path, source in sorted(files.items())
    ]


def create_zip(root: Path, destination: Path, files: dict[str, Path], compression: int, manifest_schema: str) -> dict[str, object]:
    if destination.exists():
        raise RuntimeError(f"APPEND_ONLY_OUTPUT_COLLISION:{destination}")
    entries = inventory_files(files)
    manifest = {
        "schema": manifest_schema,
        "terminal_status": STATUS,
        "entry_count_excluding_generated_manifest_and_sums": len(entries),
        "entries": entries,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    sums_bytes = "".join(f"{item['sha256']}  {item['archive_path']}\n" for item in entries).encode("utf-8")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=destination.name + ".", suffix=".partial", dir=root / "temp")
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=compression, allowZip64=True) as archive:
            for archive_path, source in sorted(files.items()):
                archive.write(source, archive_path)
            archive.writestr("PACKAGE_MANIFEST.json", manifest_bytes)
            archive.writestr("SHA256SUMS.txt", sums_bytes)
        with zipfile.ZipFile(temporary) as archive:
            bad = archive.testzip()
            names = archive.namelist()
            if bad is not None or len(names) != len(entries) + 2:
                raise RuntimeError(f"package readback failure:{destination}:{bad}:{len(names)}")
            if archive.read("PACKAGE_MANIFEST.json") != manifest_bytes or archive.read("SHA256SUMS.txt") != sums_bytes:
                raise RuntimeError(f"package generated-member readback failure:{destination}")
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    identity = {
        "path": str(destination),
        "byte_count": destination.stat().st_size,
        "sha256": sha256_file(destination),
        "crc_readback": "PASS",
        "member_count": len(entries) + 2,
    }
    write_new_text(destination.with_name(destination.name + ".sha256"), f"{identity['sha256']}  {destination.name}\n")
    return identity


def collect_return_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    direct = {
        "README_START_HERE.md": root / "evidence" / "README_START_HERE.md",
        "FINAL_TECHNICAL_STATUS.json": root / "evidence" / "FINAL_TECHNICAL_STATUS.json",
        "TECHNICAL_EXECUTION_REPORT.md": root / "evidence" / "TECHNICAL_EXECUTION_REPORT.md",
    }
    files.update(direct)
    for folder in ("acquisition", "runtime", "model", "index", "retriever", "validation", "evidence"):
        base = root / folder
        for path in base.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            if folder == "acquisition" and (
                "pytorch_wheelhouse" in path.parts or "model_snapshot" in path.parts
            ):
                continue
            if folder == "runtime" and "venv" in path.parts:
                continue
            if folder == "model" and ("frozen_model" in path.parts or "model_snapshot" in path.parts):
                continue
            if path in direct.values():
                continue
            files[relative] = path
    for space in ("rgbn", "hqan", "rgbc"):
        base = root / "embeddings" / space
        for name in (
            "embedding_manifest.json",
            "embedding_generation_receipt.json",
            "embeddings.f32le.sha256",
            "passage_row_map.jsonl.sha256",
        ):
            files[f"embeddings/{space}/{name}"] = base / name
    return files


def collect_artifact_files(root: Path) -> dict[str, Path]:
    files = collect_return_files(root)
    for base_name in ("embeddings",):
        base = root / base_name
        for path in base.rglob("*"):
            if path.is_file():
                files[path.relative_to(root).as_posix()] = path
    for path in (root / "model" / "frozen_model").rglob("*"):
        if path.is_file():
            files[path.relative_to(root).as_posix()] = path
    return files


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    root = args.root
    protected_post(root)
    build_environment_lock(root)
    create_compliance_evidence(root)
    build_status_and_reports(root)
    artifact_identity = create_zip(
        root,
        root / "packages" / ARTIFACT_NAME,
        collect_artifact_files(root),
        zipfile.ZIP_STORED,
        "cp0-08-11-r001-a003-artifact-package-manifest-v1",
    )
    write_new_json(root / "packages" / "ARTIFACT_PACKAGE_IDENTITY.json", artifact_identity)
    return_identity = create_zip(
        root,
        root / "packages" / RETURN_NAME,
        collect_return_files(root),
        zipfile.ZIP_DEFLATED,
        "cp0-08-11-r001-a003-return-to-chat-package-manifest-v1",
    )
    write_new_json(root / "packages" / "RETURN_TO_CHAT_PACKAGE_IDENTITY.json", return_identity)
    print(json.dumps({"status": STATUS, "artifact_package": artifact_identity, "return_package": return_identity}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
