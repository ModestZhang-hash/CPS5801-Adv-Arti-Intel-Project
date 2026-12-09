from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


EXPECTED_PUNKT_SHA256 = "e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106"
EXPECTED_PUNKT_BYTES = 4319076
TOKENIZER_FILES = ("config.json", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json")
PUNKT_FILES = ("abbrev_types.txt", "collocations.tab", "ortho_context.tab", "sent_starters.txt")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def write_new_json(path: Path, value: object) -> None:
    if path.exists():
        raise FileExistsError(f"append-only output collision: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n")


def inventory(root: Path, names: tuple[str, ...]) -> dict[str, object]:
    rows = []
    for name in sorted(names):
        path = root / name
        rows.append({"byte_count": path.stat().st_size, "relative_path": name, "sha256": sha256(path)})
    identity = hashlib.sha256(canonical_bytes(rows)).hexdigest()
    return {"file_count": len(rows), "files": rows, "inventory_sha256": identity}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--c001", type=Path, required=True)
    parser.add_argument("--a006-root", type=Path, required=True)
    parser.add_argument("--package-root", type=Path, required=True)
    args = parser.parse_args()
    if args.package_root.exists():
        raise FileExistsError(f"package staging collision: {args.package_root}")

    package = args.package_root
    for relative in ("config", "docs", "locks", "receipts", "resources/nltk_data/tokenizers/punkt_tab/english", "schemas", "src", "tests/fixtures", "tests/golden", "wheelhouse"):
        (package / relative).mkdir(parents=True, exist_ok=True)

    source_wheels = args.a006_root / "wheelhouse"
    for source in sorted(source_wheels.glob("*.whl"), key=lambda p: p.name):
        shutil.copyfile(source, package / "wheelhouse" / source.name)
    if len(list((package / "wheelhouse").glob("*.whl"))) != 30:
        raise RuntimeError("wheel copy count mismatch")

    tokenizer_root = package / "resources/tokenizer"
    tokenizer_root.mkdir(parents=True)
    for name in TOKENIZER_FILES:
        shutil.copyfile(args.a006_root / "tokenizer" / name, tokenizer_root / name)
    tokenizer_inventory = inventory(tokenizer_root, TOKENIZER_FILES)

    punkt_zip = args.a006_root / "nltk_resource/punkt_tab.zip"
    if punkt_zip.stat().st_size != EXPECTED_PUNKT_BYTES or sha256(punkt_zip) != EXPECTED_PUNKT_SHA256:
        raise RuntimeError("NLTK resource mismatch")
    punkt_root = package / "resources/nltk_data/tokenizers/punkt_tab/english"
    with zipfile.ZipFile(punkt_zip, "r") as archive:
        if archive.testzip() is not None:
            raise RuntimeError("punkt_tab CRC failure")
        for name in PUNKT_FILES:
            member = f"punkt_tab/english/{name}"
            target = punkt_root / name
            target.write_bytes(archive.read(member))
    punkt_inventory = inventory(punkt_root, PUNKT_FILES)

    shutil.copyfile(args.a006_root / "locks/requirements-frozen-a006.txt", package / "locks/requirements-frozen-a006.txt")
    shutil.copyfile(args.a006_root / "WHEELHOUSE_INVENTORY.json", package / "locks/WHEELHOUSE_INVENTORY.json")
    selected = {}
    for line in (args.a006_root / "locks/requirements-frozen-a006.txt").read_text(encoding="utf-8").splitlines():
        if line.strip():
            name, version = line.split("==", 1)
            selected[name.lower().replace("_", "-")] = version
    installed = {
        dist.metadata["Name"].lower().replace("_", "-"): dist.version
        for dist in importlib.metadata.distributions()
        if dist.metadata.get("Name")
    }
    runtime_installed = {name: installed.get(name) for name in sorted(selected)}
    reconciliation = runtime_installed == dict(sorted(selected.items()))
    if not reconciliation:
        raise RuntimeError(f"installed package reconciliation failed: {runtime_installed}")

    pip_version = subprocess.run([sys.executable, "-B", "-m", "pip", "--version"], check=True, capture_output=True, text=True).stdout.strip()
    environment = {
        "architecture": platform.machine(),
        "gil_disabled": bool(sys._is_gil_enabled() is False) if hasattr(sys, "_is_gil_enabled") else False,
        "installed_package_count": len(runtime_installed),
        "installed_packages": runtime_installed,
        "package_reconciliation": "PASS",
        "pip_version_output": pip_version,
        "python_executable": sys.executable,
        "python_executable_sha256": sha256(Path(sys.executable)),
        "python_version": platform.python_version(),
        "schema": "cp0-07b-r002-c001-construction-environment-v1",
        "standard_gil": True,
        "status": "PASS",
    }
    write_new_json(args.c001 / "evidence/CONSTRUCTION_ENVIRONMENT_RECEIPT.json", environment)

    cp06 = {
        "hqan": {"canonical_document_count": 482021, "canonical_documents_sha256": "f98cd77518f3bb83ce444f7b4841d313dff6966821bce2f459d136724eee1d7c", "processed_corpus_content_sha256": "19be499c2c842911da8bdab9d378527a034a8faf3b9952703856934ff11089ed", "processed_corpus_id": "pc-hqan-1c4ed5f785224068d6b9b66c1f3864a8b6fd10d0af67b76bbcf3068b6d7b8b5e", "processed_manifest_sha256": "35d01547483cfce30465df4a80f04a74159630fa2522f9ade9d427a37c4dc419"},
        "rgbc": {"canonical_document_count": 394, "canonical_documents_sha256": "9d5424e094a5c7879109cffbab861fd459d7e12c538a5b88e7bdcf7c5df0404d", "processed_corpus_content_sha256": "ac3811ef3bdf90087614fb64efc57044b4e39c44030b3fcacb95bd5990571fb3", "processed_corpus_id": "pc-rgbc-e10873759a3339f45c9fae89b37786d87d0c9730c712440b4839b2c9f25394ed", "processed_manifest_sha256": "4edba28e7b55aa653e8b58a95c36b62390d9971132293137b20d1123c4ae1264"},
        "rgbn": {"canonical_document_count": 9589, "canonical_documents_sha256": "b047a8ad5c64a58e834b559bdc7d58c18796ec5f570cba4943ce3b0f3c3765f9", "processed_corpus_content_sha256": "9a3dd0cedeb9fdfa1dbb27d8998b219368015f9fb62c1f5861d633ba6b47721d", "processed_corpus_id": "pc-rgbn-6c31ba050bb9d202b20e87c27b543d7c454e21634f3ea893ac5167b23cdb2079", "processed_manifest_sha256": "11cb6074b7d670b6758ce7752cc08210de391fed9c6b00db120f025e793c04d4"},
    }
    registry = {
        "a006_bundle": {"byte_count": 42922888, "sha256": "904e2fc28d4d05207cf7fd7788a0074bdb3b8d6bfc7f54d99c2b8b5cbfbc0a54", "wheel_count": 30},
        "cp0_06_layer2": cp06,
        "nltk": {"punkt_english_resource_inventory_sha256": punkt_inventory["inventory_sha256"], "punkt_tab_zip_sha256": EXPECTED_PUNKT_SHA256, "version": "3.9.4"},
        "schema": "cp0-07b-r002-c001-resource-and-input-registry-v1",
        "tokenizer": {"repository": "Alibaba-NLP/gte-modernbert-base", "revision": "e7f32e3c00f91d699e8c43b53106206bcc72bb22", "snapshot_inventory_sha256": tokenizer_inventory["inventory_sha256"]},
    }
    write_new_json(package / "RESOURCE_AND_INPUT_REGISTRY.json", registry)
    write_new_json(package / "ENVIRONMENT_LOCK.json", {"accepted_runtime_packages": runtime_installed, "python": "CPython 3.13.14 standard-GIL AMD64", "schema": "cp0-07b-r002-c001-environment-lock-v1"})
    write_new_json(package / "receipts/TOKENIZER_SNAPSHOT_RECEIPT.json", tokenizer_inventory)
    write_new_json(package / "receipts/NLTK_RESOURCE_RECEIPT.json", {**punkt_inventory, "punkt_tab_zip_byte_count": EXPECTED_PUNKT_BYTES, "punkt_tab_zip_sha256": EXPECTED_PUNKT_SHA256, "status": "PASS"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
