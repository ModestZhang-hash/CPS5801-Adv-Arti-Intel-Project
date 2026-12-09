from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    root = Path(sys.argv[1])
    archive_path = root / "out/CP0-07B_r002_m001_Return_To_Chat.zip"
    sidecar_path = root / "out/CP0-07B_r002_m001_Return_To_Chat.zip.sha256"
    archive_hash = digest(archive_path.read_bytes())
    sidecar = sidecar_path.read_text(encoding="ascii").strip()
    assert sidecar == f"{archive_hash}  {archive_path.name}"
    status = json.loads((root / "control/FINAL_TECHNICAL_STATUS.json").read_text(encoding="utf-8"))
    assert status["terminal_technical_status"] == "BLOCKED_CANONICAL_DOCUMENT_SCHEMA_MISMATCH"
    assert status["formal_real_passage_materialization_started"] is False
    assert status["protected_input_preservation"] == "PASS"
    assert all(value is False for key, value in status["non_action_assertions"].items() if key not in {"real_passage_creation", "real_passage_id_creation"})
    assert status["non_action_assertions"]["real_passage_creation"] is False
    assert status["non_action_assertions"]["real_passage_id_creation"] is False
    assert not (root / "control/FORMAL_REAL_PASSAGE_MATERIALIZATION_STARTED.json").exists()
    assert not (root / "authoritative/run_a").exists()
    assert not (root / "out/CP0-07B_r002_Real_Passage_Artifacts_m001.zip").exists()
    comparison = json.loads((root / "control/PROTECTED_INPUT_COMPARISON.json").read_text(encoding="utf-8"))
    assert comparison["preservation_status"] == "PASS"
    assert comparison["added_file_count"] == comparison["removed_file_count"] == comparison["modified_file_count"] == 0
    with zipfile.ZipFile(archive_path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        assert names == sorted(names) and len(names) == len(set(names))
        assert all(not name.startswith(("/", "\\")) and ".." not in PurePosixPath(name).parts and not re.match(r"^[A-Za-z]:", name) for name in names)
        assert all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in infos)
        assert archive.testzip() is None
        required = {
            "README_START_HERE.md", "FINAL_TECHNICAL_STATUS.json", "TECHNICAL_EXECUTION_REPORT.md",
            "PACKAGE_MANIFEST.json", "SHA256SUMS.txt", "DETERMINISTIC_ZIP_PROOF.json",
            "evidence/PREFLIGHT_HARD_STOP.json", "control/PRE_PROTECTED_INVENTORY.json",
            "control/POST_PROTECTED_INVENTORY.json", "control/PROTECTED_INPUT_COMPARISON.json",
        }
        assert required.issubset(names)
        sums = archive.read("SHA256SUMS.txt").decode("utf-8").splitlines()
        for row in sums:
            expected, name = row.split("  ", 1)
            assert digest(archive.read(name)) == expected
        manifest = json.loads(archive.read("PACKAGE_MANIFEST.json"))
        for row in manifest["files"]:
            data = archive.read(row["relative_path"])
            assert len(data) == row["byte_count"] and digest(data) == row["sha256"]
    print(json.dumps({
        "archive_byte_count": archive_path.stat().st_size,
        "archive_sha256": archive_hash,
        "member_count": len(names),
        "package_hash_checks": "PASS",
        "protected_preservation": "PASS",
        "safe_zip": "PASS",
        "terminal_status": status["terminal_technical_status"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
