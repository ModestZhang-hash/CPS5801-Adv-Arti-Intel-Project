"""Deterministic sealed-byte ZIP construction and payload checking."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_payload(root: Path, required: list[str]) -> dict[str, object]:
    missing = [name for name in required if not (root / name).is_file()]
    return {"pass": not missing, "missing": missing}


def build_deterministic_zip(root: Path, output: Path) -> dict[str, object]:
    files = sorted((path for path in root.rglob("*") if path.is_file()), key=lambda path: path.relative_to(root).as_posix())
    members = [path.relative_to(root).as_posix() for path in files]
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path, member in zip(files, members, strict=True):
            info = zipfile.ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return {"path": str(output), "size": output.stat().st_size, "sha256": _sha256(output), "members": members}
