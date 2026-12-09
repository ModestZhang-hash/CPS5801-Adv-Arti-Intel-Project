"""Deterministic ZIP construction for immutable staged bytes."""

from __future__ import annotations

from pathlib import Path
import zipfile


FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def build_deterministic_zip(source_root: str | Path, output_path: str | Path) -> None:
    source_root = Path(source_root)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(path for path in source_root.rglob("*") if path.is_file() and path.resolve() != output_path.resolve())
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            relative = path.relative_to(source_root).as_posix()
            info = zipfile.ZipInfo(relative, FIXED_TIME)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.flag_bits = 0x800
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

