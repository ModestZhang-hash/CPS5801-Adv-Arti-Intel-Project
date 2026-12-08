from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath


SUCCESS = "CP0-07B_R002_M002_REAL_PASSAGE_MATERIALIZATION_TECHNICAL_PASS_PENDING_CHAT_REVIEW"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_zip(path: Path, fixed_time: bool = True) -> tuple[list[str], zipfile.ZipFile]:
    archive = zipfile.ZipFile(path)
    infos = archive.infolist()
    names = [info.filename for info in infos]
    assert names == sorted(names) and len(names) == len(set(names))
    assert all(not name.startswith(("/", "\\")) and ".." not in PurePosixPath(name).parts and not re.match(r"^[A-Za-z]:", name) for name in names)
    if fixed_time:
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in infos)
    assert archive.testzip() is None
    return names, archive


def main() -> int:
    root = Path(sys.argv[1])
    out = root / "out"
    artifact = out / "CP0-07B_r002_Real_Passage_Artifacts_m002.zip"
    artifact_rebuild = out / "CP0-07B_r002_Real_Passage_Artifacts_m002.rebuild.zip"
    artifact_hash = sha256(artifact)
    assert artifact_hash == sha256(artifact_rebuild)
    assert (out / "CP0-07B_r002_Real_Passage_Artifacts_m002.zip.sha256").read_text(encoding="ascii").strip() == f"{artifact_hash}  {artifact.name}"
    artifact_names, artifact_archive = safe_zip(artifact)
    prefix = "CP0-07B_r002_Real_Passage_Artifacts_m002"
    line_counts = {}
    for space, expected_docs, expected_passages in (("rgbn", 9589, 15424), ("hqan", 482021, 544849), ("rgbc", 394, 394)):
        base = root / "authoritative/run_a" / space
        passages = base / "passages.jsonl"
        ledger = base / "document_passage_ledger.jsonl"
        passage_lines = sum(1 for _ in passages.open("rb"))
        ledger_lines = sum(1 for _ in ledger.open("rb"))
        assert passage_lines == expected_passages and ledger_lines == expected_docs
        line_counts[space] = {"documents": ledger_lines, "passages": passage_lines}
        manifest = json.loads((base / "passage_manifest.json").read_text(encoding="utf-8"))
        assert manifest["passage_count"] == expected_passages and manifest["canonical_document_count"] == expected_docs
        assert manifest["deterministic_replay_status"] == manifest["source_preservation_status"] == "PASS"
        for filename in ("passages.jsonl", "document_passage_ledger.jsonl", "passage_manifest.json"):
            member = f"{prefix}/{space}/{filename}"
            sidecar_member = member + ".sha256"
            assert member in artifact_names and sidecar_member in artifact_names
            expected_hash = sha256(base / filename)
            sidecar = artifact_archive.read(sidecar_member).decode("ascii").strip()
            assert sidecar == f"{expected_hash}  {filename}"
    artifact_archive.close()

    return_zip = out / "CP0-07B_r002_m002_Return_To_Chat.zip"
    return_rebuild = out / "CP0-07B_r002_m002_Return_To_Chat.rebuild.zip"
    return_hash = sha256(return_zip)
    assert return_hash == sha256(return_rebuild)
    assert (out / "CP0-07B_r002_m002_Return_To_Chat.zip.sha256").read_text(encoding="ascii").strip() == f"{return_hash}  {return_zip.name}"
    return_names, return_archive = safe_zip(return_zip)
    required = {
        "README_START_HERE.md", "FINAL_TECHNICAL_STATUS.json", "TECHNICAL_EXECUTION_REPORT.md",
        "PACKAGE_MANIFEST.json", "SHA256SUMS.txt", "DETERMINISTIC_RETURN_ZIP_PROOF.json",
        "evidence/HOTPOTQA_EMPTY_SENTENCE_DIAGNOSTICS_FINAL.json",
        "evidence/DETERMINISTIC_REPLAY_COMPARISON.json", "control/PROTECTED_INPUT_COMPARISON.json",
    }
    assert required.issubset(return_names)
    assert not any(name.endswith("passages.jsonl") or name.endswith("document_passage_ledger.jsonl") for name in return_names)
    for row in return_archive.read("SHA256SUMS.txt").decode("utf-8").splitlines():
        expected, name = row.split("  ", 1)
        assert hashlib.sha256(return_archive.read(name)).hexdigest() == expected
    package_manifest = json.loads(return_archive.read("PACKAGE_MANIFEST.json"))
    for row in package_manifest["files"]:
        data = return_archive.read(row["relative_path"])
        assert len(data) == row["byte_count"] and hashlib.sha256(data).hexdigest() == row["sha256"]
    return_archive.close()

    status = json.loads((root / "control/FINAL_TECHNICAL_STATUS.json").read_text(encoding="utf-8"))
    assert status["terminal_technical_status"] == SUCCESS
    assert status["total_passage_count"] == 560667
    assert all(value is False for value in status["non_action_assertions"].values())
    assert all(value is True for value in status["authorized_action_assertions"].values())
    comparison = json.loads((root / "control/PROTECTED_INPUT_COMPARISON.json").read_text(encoding="utf-8"))
    assert comparison["preservation_status"] == "PASS"
    assert comparison["added_file_count"] == comparison["removed_file_count"] == comparison["modified_file_count"] == 0
    binding = json.loads((root / "evidence/PRODUCTION_BINDING_IDENTITY_FINAL.json").read_text(encoding="utf-8"))
    for row in binding["source_code_inventory"]:
        path = root / "binding/src" / row["relative_path"]
        assert path.stat().st_size == row["byte_count"] and sha256(path) == row["sha256"]
    print(json.dumps({
        "artifact_member_count": len(artifact_names), "artifact_sha256": artifact_hash,
        "binding_implementation_id": binding["production_binding_implementation_id"],
        "line_counts": line_counts, "protected_input_preservation": "PASS",
        "return_member_count": len(return_names), "return_sha256": return_hash,
        "terminal_status": SUCCESS, "verification": "PASS",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
