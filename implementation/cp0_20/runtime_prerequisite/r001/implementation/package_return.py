"""Deterministic Return-to-Chat ZIP builder."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path


def build_deterministic_zip(source_root: Path, output: Path) -> str:
    source_root = Path(source_root)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(output)
    paths = sorted((p for p in source_root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(source_root).as_posix())
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in paths:
            info = zipfile.ZipInfo(path.relative_to(source_root).as_posix(), (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.flag_bits = 0x800
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return hashlib.sha256(output.read_bytes()).hexdigest()
