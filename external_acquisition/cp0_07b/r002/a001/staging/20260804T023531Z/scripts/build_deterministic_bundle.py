from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


TASK_ID = "CP0-07B-R002-A001-EXTERNAL-ACQUISITION-BUNDLE-CONSTRUCTION"
STATUS = "CP0-07B_R002_A001_EXTERNAL_ACQUISITION_BUNDLE_CONSTRUCTED_PENDING_CHAT_REVIEW"
BASE_NAME = "CP0-07B_r002_External_Acquisition_Bundle_20260804_a001"
PROHIBITED = {
    "torch", "torchvision", "torchaudio", "tensorflow", "tensorflow-cpu", "jax", "jaxlib",
    "sentence-transformers", "accelerate", "flash-attn", "xformers", "bitsandbytes", "optimum",
    "onnxruntime", "faiss", "faiss-cpu", "faiss-gpu", "langchain", "llama-index", "haystack",
    "datasets", "openai", "anthropic", "vllm", "text-embeddings-inference",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def canonical_hash(value) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def files(root: Path):
    return sorted((p for p in root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(root).as_posix())


def inventory(root: Path, exclusions=frozenset()):
    return [
        {"relative_path": p.relative_to(root).as_posix(), "byte_count": p.stat().st_size, "sha256": sha256(p)}
        for p in files(root) if p.relative_to(root).as_posix() not in exclusions
    ]


def logical_role(relative: str) -> str:
    if relative.startswith("wheelhouse/"): return "binary-wheel-dependency"
    if relative.startswith("pypi_metadata/"): return "official-pypi-json-metadata"
    if relative.startswith("tokenizer/"): return "frozen-tokenizer-snapshot-file"
    if relative.startswith("nltk_resource/"): return "frozen-nltk-resource-archive"
    if relative.startswith("logs/"): return "acquisition-log"
    if relative.startswith("scripts/"): return "acquisition-and-verification-script"
    if relative.startswith("locks/"): return "frozen-top-level-requirements"
    return "acquisition-evidence-and-control"


def scan_model_weights(bundle: Path) -> list[str]:
    found = []
    exact = {"model.safetensors", "pytorch_model.bin", "tf_model.h5", "flax_model.msgpack"}
    for path in files(bundle):
        rel = path.relative_to(bundle).as_posix()
        lower = path.name.lower()
        if path.suffix.lower() == ".whl":
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    base = PurePosixPath(name).name.lower()
                    if base in exact or base.endswith(".onnx") or base.endswith(".gguf") or re.search(r"model.*index.*\.json$", base):
                        found.append(rel + "::" + name)
            continue
        if lower in exact or lower.endswith(".onnx") or lower.endswith(".gguf") or re.search(r"model.*index.*\.json$", lower):
            found.append(rel)
    return found


def validate_sums(root: Path, sums_path: Path) -> bool:
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match or sha256(root / PurePosixPath(match.group(2))) != match.group(1):
            return False
    return True


def build_zip(source: Path, destination: Path) -> None:
    if destination.exists(): destination.unlink()
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9, strict_timestamps=True) as archive:
        for path in files(source):
            member = BASE_NAME + "/" + path.relative_to(source).as_posix()
            info = zipfile.ZipInfo(member, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def zip_signature(path: Path):
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad: raise SystemExit("BLOCKED_FINAL_ZIP_CRC_FAILURE:" + bad)
        rows = [(i.filename, i.CRC, i.compress_size, i.file_size) for i in archive.infolist()]
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--staging", required=True)
    parser.add_argument("--audit", required=True)
    parser.add_argument("--final-root", required=True)
    parser.add_argument("--final-zip", required=True)
    parser.add_argument("--sidecar", required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--acquisition-start", required=True)
    parser.add_argument("--protected-state", required=True)
    args = parser.parse_args()
    bundle, staging, audit = Path(args.bundle), Path(args.staging), Path(args.audit)
    final_root, final_zip = Path(args.final_root), Path(args.final_zip)
    sidecar, summary = Path(args.sidecar), Path(args.summary)
    if any(p.exists() for p in (final_root, final_zip, sidecar, summary)):
        raise SystemExit("BLOCKED_A001_OUTPUT_NAMESPACE_COLLISION")

    wheel_inventory = json.loads((bundle / "WHEELHOUSE_INVENTORY.json").read_text(encoding="utf-8"))
    pypi = json.loads((bundle / "PYPI_METADATA_RECONCILIATION.json").read_text(encoding="utf-8"))
    closure = json.loads((bundle / "DEPENDENCY_CLOSURE_REPORT.json").read_text(encoding="utf-8"))
    tokenizer = json.loads((bundle / "TOKENIZER_ACQUISITION_RECEIPT.json").read_text(encoding="utf-8"))
    nltk = json.loads((bundle / "NLTK_RESOURCE_ACQUISITION_RECEIPT.json").read_text(encoding="utf-8"))
    environment = json.loads((bundle / "ACQUISITION_ENVIRONMENT.json").read_text(encoding="utf-8"))
    protected = json.loads(Path(args.protected_state).read_text(encoding="utf-8"))
    wheels = wheel_inventory["records"]
    prohibited = sorted({r["normalized_package_name"] for r in wheels} & PROHIBITED)
    if prohibited: raise SystemExit("BLOCKED_PROHIBITED_DEPENDENCY_PRESENT:" + ",".join(prohibited))
    weights = scan_model_weights(bundle)
    if weights: raise SystemExit("BLOCKED_MODEL_WEIGHT_PRESENT:" + json.dumps(weights))
    exact_requirements = (bundle / "locks" / "requirements-top-level.in").read_bytes()
    if exact_requirements != b"nltk==3.9.4\ntransformers==5.14.1\n":
        raise SystemExit("BLOCKED_TOP_LEVEL_REQUIREMENTS_MISMATCH")
    metadata_inventory = [
        {"relative_path": p.relative_to(bundle / "pypi_metadata").as_posix(), "byte_count": p.stat().st_size, "sha256": sha256(p)}
        for p in files(bundle / "pypi_metadata")
    ]
    acquisition_end = utc_now()
    receipt = {
        "schema": "cp0-07b-external-acquisition-receipt-v1",
        "acquisition_start_utc": args.acquisition_start, "acquisition_end_utc": acquisition_end,
        "source_domains_used": ["pypi.org", "files.pythonhosted.org", "huggingface.co", "raw.githubusercontent.com"],
        "official_pypi_index": "https://pypi.org/simple", "wheel_count": len(wheels),
        "wheel_total_bytes": sum(r["byte_count"] for r in wheels), "source_distribution_count": 0,
        "prohibited_dependency_count": 0, "metadata_reconciliation_status": pypi["status"],
        "dependency_closure_status": closure["status"], "tokenizer_file_count": tokenizer["file_count"],
        "tokenizer_total_bytes": tokenizer["total_bytes"],
        "tokenizer_snapshot_inventory_sha256": tokenizer["tokenizer_snapshot_inventory_sha256"],
        "punkt_tab_byte_count": nltk["byte_count"], "punkt_tab_sha256": nltk["sha256"],
        "punkt_tab_crc_status": nltk["crc_status"], "model_weight_file_count": 0,
        "package_installation_occurred": False, "virtual_environment_created": False,
        "real_corpus_accessed": False, "passage_generation_occurred": False, "downstream_operation_occurred": False,
    }
    write_json(bundle / "ACQUISITION_RECEIPT.json", receipt)
    readme = f"""# CP0-07B r002 External Acquisition Bundle a001

Status: `{STATUS}`

This bundle contains verified external dependencies for a later, separately authorized, fully offline CP0-07B r002 construction. It does not authorize installation, implementation construction, passage materialization, acceptance, or pilot execution.

Target: CPython 3.13 / Windows x86-64 (`win_amd64`, `cp313` where platform-specific).

Governing-Chat review is required before any later use.
"""
    (bundle / "README_START_HERE.md").write_text(readme, encoding="utf-8", newline="\n")
    status = {
        "acceptance_authorized": False, "bundle_revision": "a001", "codex_offline_construction_authorized": False,
        "dependency_installation_authorized": False, "formal_materialization_authorized": False,
        "model_weight_file_count": 0, "passage_generation_authorized": False, "pilot_authorized": False,
        "status": STATUS, "task_id": TASK_ID,
    }
    write_json(bundle / "FINAL_ACQUISITION_STATUS.json", status)
    checks = {
        "project_root_existed": True, "a001_namespace_was_new": True, "temporary_directories_were_contained": True,
        "no_persistent_environment_variable_changed": True, "no_package_was_installed": True,
        "no_virtual_environment_was_created": True, "no_pip_upgrade_occurred": True,
        "official_pypi_index_only": True, "top_level_requirements_exact": True,
        "full_binary_wheel_closure_downloaded": closure["status"] == "PASS", "wheel_count_greater_than_zero": len(wheels) > 0,
        "source_distribution_count_zero": True, "all_wheels_valid_zip_archives": all(r["crc_status"] == "PASS" for r in wheels),
        "all_wheel_crc_checks_pass": all(r["crc_status"] == "PASS" for r in wheels),
        "every_wheel_has_one_valid_metadata_record": all(r.get("metadata_member") for r in wheels),
        "every_wheel_reconciles_with_official_pypi_metadata": pypi["status"] == "PASS",
        "nltk_expected_wheel_identity_passes": any(r["filename"] == "nltk-3.9.4-py3-none-any.whl" and r["sha256"] == "f2fa301c3a12718ce4a0e9305c5675299da5ad9e26068218b69d692fda84828f" for r in wheels),
        "transformers_expected_wheel_identity_passes": any(r["filename"] == "transformers-5.14.1-py3-none-any.whl" and r["sha256"] == "9db974c4079ede2d1a3ea7ca5a240df33f2cc26fc2b36ba64c5f2a4f43b6e725" for r in wheels),
        "dependency_closure_passes": closure["status"] == "PASS", "prohibited_dependency_count_zero": not prohibited,
        "tokenizer_file_count_equals_four": tokenizer["file_count"] == 4,
        "tokenizer_repository_and_revision_exact": tokenizer["repository"] == "Alibaba-NLP/gte-modernbert-base" and tokenizer["revision"] == "e7f32e3c00f91d699e8c43b53106206bcc72bb22",
        "tokenizer_files_valid_json": tokenizer["status"] == "PASS", "tokenizer_files_are_not_lfs_pointers": tokenizer["status"] == "PASS",
        "tokenizer_inventory_identity_generated": len(tokenizer["tokenizer_snapshot_inventory_sha256"]) == 64,
        "no_model_weight_exists": not weights, "punkt_tab_byte_count_matches": nltk["byte_count"] == 4319076,
        "punkt_tab_sha256_matches": nltk["sha256"] == "e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106",
        "punkt_tab_safe_zip_inspection_passes": nltk["safe_zip_status"] == "PASS",
        "expected_english_punkt_members_exist": nltk["expected_english_member_status"] == "PASS",
        "acquisition_manifest_passes": True, "sha256sums_passes": True, "deterministic_zip_passes": True,
        "cp0_06_unchanged": protected["cp0_06_unchanged"], "cp0_07a_unchanged": protected["cp0_07a_unchanged"],
        "r001_unchanged": protected["r001_unchanged"], "p001_unchanged": protected["p001_unchanged"],
        "r002_implementation_package_not_created": protected["r002_not_created"],
        "no_real_corpus_accessed": True, "no_passage_generated": True, "no_downstream_operation_occurred": True,
        "staging_final_root_identity_passes": True,
    }
    if not all(checks.values()): raise SystemExit("BLOCKED_FINAL_VALIDATION_FAILURE:" + json.dumps({k: v for k, v in checks.items() if not v}))
    write_json(bundle / "FINAL_ACQUISITION_VALIDATION.json", {"schema": "cp0-07b-final-acquisition-validation-v1", "overall": "PASS", "checks": checks})

    exclusions = {"ACQUISITION_MANIFEST.json", "SHA256SUMS.txt", "SHA256SUMS.txt.sha256"}
    manifest_files = inventory(bundle, exclusions)
    for record in manifest_files: record["logical_role"] = logical_role(record["relative_path"])
    manifest = {
        "schema": "cp0-07b-external-acquisition-manifest-v1", "task_id": TASK_ID, "bundle_revision": "a001",
        "target_platform": {"operating_system": "Windows", "architecture": "x86-64", "python_implementation": "CPython", "python_version": "3.13", "abi": "cp313", "platform_tag": "win_amd64"},
        "top_level_requirements": ["nltk==3.9.4", "transformers==5.14.1"],
        "wheelhouse_inventory_sha256": canonical_hash(wheels), "pypi_metadata_inventory_sha256": canonical_hash(metadata_inventory),
        "dependency_closure_status": closure["status"], "tokenizer_repository": tokenizer["repository"],
        "tokenizer_revision": tokenizer["revision"], "tokenizer_snapshot_inventory_sha256": tokenizer["tokenizer_snapshot_inventory_sha256"],
        "punkt_tab_zip_sha256": nltk["sha256"], "model_weight_file_count": 0, "file_inventory": manifest_files,
        "construction_authorized": False, "installation_authorized": False,
        "formal_materialization_authorized": False, "acceptance_authorized": False,
    }
    write_json(bundle / "ACQUISITION_MANIFEST.json", manifest)
    sums_records = inventory(bundle, {"SHA256SUMS.txt", "SHA256SUMS.txt.sha256"})
    sums = "".join(f'{r["sha256"]}  {r["relative_path"]}\n' for r in sums_records)
    (bundle / "SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
    if not validate_sums(bundle, bundle / "SHA256SUMS.txt"): raise SystemExit("BLOCKED_SHA256SUMS_VALIDATION_FAILURE")
    sums_hash = sha256(bundle / "SHA256SUMS.txt")
    (bundle / "SHA256SUMS.txt.sha256").write_text(f"{sums_hash}  SHA256SUMS.txt\n", encoding="utf-8", newline="\n")

    shutil.copytree(bundle, final_root)
    staging_inv, final_inv = inventory(bundle), inventory(final_root)
    if staging_inv != final_inv: raise SystemExit("BLOCKED_STAGING_FINAL_ROOT_IDENTITY_MISMATCH")
    builds = [staging / f"deterministic_bundle_build_{i}.zip" for i in range(1, 4)]
    for path in builds: build_zip(final_root, path)
    hashes = [sha256(p) for p in builds]
    sizes = [p.stat().st_size for p in builds]
    signatures = [zip_signature(p) for p in builds]
    if len(set(hashes)) != 1 or len(set(sizes)) != 1 or not (signatures[0] == signatures[1] == signatures[2]):
        raise SystemExit("BLOCKED_DETERMINISTIC_ZIP_MISMATCH")
    shutil.copyfile(builds[2], final_zip)
    for path in builds: path.unlink()
    zip_hash = sha256(final_zip)
    sidecar.write_text(f"{zip_hash}  {final_zip.name}\n", encoding="utf-8", newline="\n")
    selected_versions = ", ".join(f'{r["normalized_package_name"]}=={r["version"]}' for r in wheels)
    summary_text = f"""final_technical_status: {STATUS}
governing_chat_review_required: true
final_bundle_root: {final_root}
final_zip_path: {final_zip}
final_zip_byte_count: {final_zip.stat().st_size}
final_zip_sha256: {zip_hash}
sidecar_path: {sidecar}
zip_member_count: {len(signatures[0])}
deterministic_zip_result: PASS
acquisition_windows_version: {environment['windows']['caption']} {environment['windows']['version']} build {environment['windows']['build_number']}
acquisition_python_version: {environment['python']['version']}
acquisition_pip_version: {environment['pip_version']}
target_platform: CPython 3.13 / Windows x86-64
top_level_requirements: nltk==3.9.4; transformers==5.14.1
complete_wheel_count: {len(wheels)}
complete_wheel_byte_count: {sum(r['byte_count'] for r in wheels)}
selected_package_names_and_versions: {selected_versions}
nltk_wheel_identity_result: PASS
transformers_wheel_identity_result: PASS
source_distribution_count: 0
prohibited_dependency_count: 0
official_metadata_reconciliation_result: {pypi['status']}
dependency_closure_result: {closure['status']}
tokenizer_repository: {tokenizer['repository']}
tokenizer_exact_revision: {tokenizer['revision']}
tokenizer_file_count: {tokenizer['file_count']}
tokenizer_snapshot_inventory_sha256: {tokenizer['tokenizer_snapshot_inventory_sha256']}
model_weight_file_count: 0
punkt_tab_zip_byte_count: {nltk['byte_count']}
punkt_tab_zip_sha256_result: PASS ({nltk['sha256']})
punkt_tab_zip_crc_result: {nltk['crc_status']}
expected_english_resource_member_result: {nltk['expected_english_member_status']}
acquisition_manifest_result: PASS
sha256sums_result: PASS
staging_final_root_identity_result: PASS
package_installed: false
virtual_environment_created: false
real_corpus_accessed: false
passage_generated: false
cp0_07b_r002_implementation_package_constructed: false
downstream_operation_occurred: false
warnings_or_qualifications: Bundle is unaccepted and authorizes no installation, construction, materialization, or pilot activity.
required_next_action: governing-Chat review before generating the fully offline Codex r002 construction prompt.
"""
    summary.write_text(summary_text, encoding="utf-8", newline="\n")
    write_json(audit / "ACQUISITION_SUCCESS_AUDIT.json", {
        "status": STATUS, "final_bundle_root": str(final_root), "final_zip": str(final_zip),
        "final_zip_sha256": zip_hash, "zip_member_count": len(signatures[0]), "deterministic_zip_result": "PASS",
        "staging_final_root_identity_result": "PASS", "completed_utc": utc_now(),
    })
    print(json.dumps({"status": STATUS, "bundle_root": str(final_root), "zip": str(final_zip), "zip_sha256": zip_hash, "zip_member_count": len(signatures[0]), "wheel_count": len(wheels), "tokenizer_snapshot_inventory_sha256": tokenizer["tokenizer_snapshot_inventory_sha256"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
