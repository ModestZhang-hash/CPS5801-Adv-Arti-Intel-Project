from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path


STATUS = "CP0_RETRIEVAL_STACK_R001_A003_TECHNICAL_PASS_PENDING_CHAT_REVIEW"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_zip(path: Path, required: set[str], forbidden_suffixes: tuple[str, ...]) -> dict[str, object]:
    sidecar = path.with_name(path.name + ".sha256").read_text(encoding="utf-8").split()[0]
    observed = sha256_file(path)
    assert observed == sidecar, (path, observed, sidecar)
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        names = set(archive.namelist())
        assert required.issubset(names), sorted(required - names)
        assert not any(name.endswith(forbidden_suffixes) for name in names)
        manifest = json.loads(archive.read("PACKAGE_MANIFEST.json"))
        for entry in manifest["entries"]:
            data = archive.read(entry["archive_path"])
            assert len(data) == entry["byte_count"]
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        member_count = len(names)
    return {"path": str(path), "sha256": observed, "member_count": member_count, "status": "PASS"}


def main(root: Path) -> None:
    final = load(root / "evidence" / "FINAL_TECHNICAL_STATUS.json")
    assert final["terminal_status"] == STATUS
    assert final["technical_pass"] is True and final["pilot_authorized"] is False
    assert all(value in {"PASS", "FROZEN_PASS"} for value in final["gates"].values())
    protected = load(root / "evidence" / "PROTECTED_PRE_POST_COMPARISON.json")
    assert protected["status"] == "PASS" and protected["record_count"] == 11
    assert all(item["content_unchanged"] for item in protected["comparisons"])
    prohibited = load(root / "evidence" / "PROHIBITED_OPERATION_REPORT.json")
    assert prohibited["status"] == "PASS" and prohibited["unauthorized_downstream_operation_observed"] is False
    network = load(root / "acquisition" / "NETWORK_ACQUISITION_AUDIT.json")
    assert network["status"] == "PASS" and network["unauthorized_network_action_observed"] is False
    replay = load(root / "validation" / "EMBEDDING_REPLAY_REPORT.json")
    assert replay["status"] == "PASS" and replay["total_sample_count"] == 1930
    assert all(
        item["exact_float32_byte_equality"]
        and item["mismatch_count"] == 0
        and item["max_absolute_difference"] == 0.0
        for item in replay["spaces"]
    )
    norm = load(root / "validation" / "NORM_VALIDATION.json")
    assert norm["status"] == "PASS" and norm["total_rows"] == 560667
    assert all(item["invalid_row_count"] == 0 for item in norm["spaces"])
    exact = load(root / "validation" / "EXACTNESS_VALIDATION.json")
    assert exact["status"] == "PASS" and all(item["status"] == "PASS" for item in exact["probes"])
    assert load(root / "validation" / "RETRIEVAL_SMOKE_TEST.json")["status"] == "PASS"
    assert load(root / "validation" / "DETERMINISTIC_SAMPLING_RESULT.json")["status"] == "PASS"
    matrices = {}
    for space, count in (("rgbn", 15424), ("hqan", 544849), ("rgbc", 394)):
        manifest = load(root / "embeddings" / space / "embedding_manifest.json")
        matrix = root / "embeddings" / space / "embeddings.f32le"
        row_map = root / "embeddings" / space / "passage_row_map.jsonl"
        assert manifest["row_count"] == count and manifest["dimension"] == 768
        assert matrix.stat().st_size == count * 768 * 4 == manifest["matrix_byte_count"]
        assert sha256_file(matrix) == manifest["matrix_sha256"]
        assert sha256_file(row_map) == manifest["row_map_sha256"]
        assert manifest["replay_result"]["status"] == "PASS"
        index = load(root / "index" / space / "index_manifest.json")
        assert index["status"] == "PASS" and index["ann"] is False and index["quantization"] is False
        matrices[space] = {"rows": count, "sha256": manifest["matrix_sha256"], "index": index["index_identity_sha256"]}
    retrieval = load(root / "retriever" / "RETRIEVAL_CONFIGURATION_IDENTITY.json")
    assert retrieval["status"] == "FROZEN"
    required = {
        "README_START_HERE.md",
        "FINAL_TECHNICAL_STATUS.json",
        "TECHNICAL_EXECUTION_REPORT.md",
        "PACKAGE_MANIFEST.json",
        "SHA256SUMS.txt",
        "evidence/AUTHORIZATION_RECEIPT.json",
        "evidence/A001_A002_PRESERVATION_PRE.json",
        "acquisition/PYTORCH_ACQUISITION_REGISTRY.json",
        "runtime/RUNTIME_FREEZE_RECEIPT.json",
        "runtime/COMPLETE_ENVIRONMENT_LOCK.json",
        "runtime/GPU_RECEIPT.json",
        "model/MODEL_WEIGHT_REGISTRY.json",
        "model/EMBEDDING_CONFIGURATION_IDENTITY.json",
        "validation/EMBEDDING_REPLAY_REPORT.json",
        "validation/NORM_VALIDATION.json",
        "validation/EXACTNESS_VALIDATION.json",
        "validation/RETRIEVAL_SMOKE_TEST.json",
        "validation/DETERMINISTIC_SAMPLING_RESULT.json",
        "retriever/RETRIEVAL_CONFIGURATION_IDENTITY.json",
        "retriever/retrieval_stack.py",
        "evidence/PROTECTED_PRE_POST_COMPARISON.json",
        "acquisition/NETWORK_ACQUISITION_AUDIT.json",
        "evidence/PROHIBITED_OPERATION_REPORT.json",
        "evidence/WARNING_DEVIATION_LEDGER.json",
        "evidence/A003_CHANGE_LOG.jsonl",
    }
    for space in ("rgbn", "hqan", "rgbc"):
        required.update(
            {
                f"embeddings/{space}/embedding_manifest.json",
                f"embeddings/{space}/embeddings.f32le.sha256",
                f"embeddings/{space}/passage_row_map.jsonl.sha256",
                f"index/{space}/index_manifest.json",
            }
        )
    return_zip = root / "packages" / "CP0-08-11_Retrieval_Stack_r001_a003_Return_To_Chat.zip"
    return_result = verify_zip(return_zip, required, ("embeddings.f32le", "passage_row_map.jsonl", "model.safetensors", ".whl"))
    artifact_zip = root / "packages" / "CP0-08-11_Retrieval_Stack_r001_a003_Artifacts.zip"
    artifact_required = {
        "PACKAGE_MANIFEST.json",
        "SHA256SUMS.txt",
        "model/frozen_model/model.safetensors",
        "embeddings/rgbn/embeddings.f32le",
        "embeddings/hqan/embeddings.f32le",
        "embeddings/rgbc/embeddings.f32le",
        "embeddings/rgbn/passage_row_map.jsonl",
        "embeddings/hqan/passage_row_map.jsonl",
        "embeddings/rgbc/passage_row_map.jsonl",
    }
    artifact_result = verify_zip(artifact_zip, artifact_required, (".whl",))
    result = {
        "terminal_status": STATUS,
        "unit_test_count": 16,
        "matrices": matrices,
        "retrieval_configuration_id": retrieval["retrieval_configuration_id"],
        "protected_records": 11,
        "return_package": return_result,
        "artifact_package": artifact_result,
        "status": "PASS",
    }
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
