"""Wheel METADATA parsing and official PyPI release verification."""

from __future__ import annotations

import email
import zipfile
from pathlib import Path
from typing import Any

from common import normalize_name, sha256_file


def parse_wheel(path: Path) -> dict[str, Any]:
    path = Path(path)
    if path.suffix.casefold() != ".whl":
        raise ValueError(f"non-wheel prohibited: {path.name}")
    with zipfile.ZipFile(path) as archive:
        metadata_names = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        if len(metadata_names) != 1:
            raise ValueError(f"wheel must contain exactly one METADATA: {path.name}")
        raw = archive.read(metadata_names[0]).decode("utf-8")
    message = email.message_from_string(raw)
    name = message["Name"]
    version = message["Version"]
    if not name or not version:
        raise ValueError(f"wheel METADATA identity missing: {path.name}")
    return {
        "canonical_project_name": name,
        "normalized_name": normalize_name(name),
        "version": version,
        "wheel_filename": path.name,
        "wheel_sha256": sha256_file(path),
        "wheel_byte_count": path.stat().st_size,
        "requires_python": message.get("Requires-Python"),
        "requires_dist": message.get_all("Requires-Dist", []),
    }


def verify_pypi_release(wheel: Path, release_json: dict[str, Any]) -> dict[str, Any]:
    wheel = Path(wheel)
    matches = [item for item in release_json.get("urls", []) if item.get("filename") == wheel.name]
    if len(matches) != 1:
        raise ValueError(f"exact filename absent or ambiguous in PyPI release: {wheel.name}")
    record = matches[0]
    actual_hash = sha256_file(wheel)
    actual_size = wheel.stat().st_size
    if record.get("digests", {}).get("sha256") != actual_hash:
        raise ValueError(f"official PyPI hash mismatch: {wheel.name}")
    if record.get("size") != actual_size:
        raise ValueError(f"official PyPI size mismatch: {wheel.name}")
    if record.get("yanked"):
        raise ValueError(f"yanked wheel prohibited: {wheel.name}")
    url = record.get("url", "")
    if not url.startswith("https://files.pythonhosted.org/"):
        raise ValueError(f"non-official wheel URL: {wheel.name}")
    return {
        "pass": True,
        "filename": wheel.name,
        "local_sha256": actual_hash,
        "official_sha256": record["digests"]["sha256"],
        "byte_count": actual_size,
        "requires_python": record.get("requires_python"),
        "official_file_url": url,
        "upload_time": record.get("upload_time_iso_8601"),
        "yanked": False,
    }
