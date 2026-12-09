import hashlib
import json
import shutil
import zipfile
from pathlib import Path


FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_deterministic_zip(staging_root, output_path):
    staging_root = Path(staging_root)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(path for path in staging_root.rglob("*") if path.is_file())
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            relative = path.relative_to(staging_root).as_posix()
            info = zipfile.ZipInfo(relative, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            info.create_system = 3
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return sha256_file(output_path)


def populate_staging(namespace, staging_root):
    namespace = Path(namespace)
    staging_root = Path(staging_root)
    if staging_root.exists():
        shutil.rmtree(staging_root)
    staging_root.mkdir(parents=True)
    for name in ("implementation", "schemas", "registry", "reports", "tests"):
        source = namespace / name
        if source.exists():
            shutil.copytree(source, staging_root / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    control_target = staging_root / "control"
    control_target.mkdir()
    for path in sorted((namespace / "control").glob("*")):
        if path.is_file() and path.name not in {"PACKAGE_MANIFEST.json", "PACKAGE_MANIFEST.json.sha256", "SHA256SUMS.txt"}:
            shutil.copy2(path, control_target / path.name)
    readme = namespace / "README_R002_F1.md"
    if readme.is_file():
        shutil.copy2(readme, staging_root / readme.name)


def write_package_metadata(staging_root):
    staging_root = Path(staging_root)
    control = staging_root / "control"
    control.mkdir(exist_ok=True)
    excluded = {
        "control/PACKAGE_MANIFEST.json",
        "control/PACKAGE_MANIFEST.json.sha256",
        "control/SHA256SUMS.txt",
    }
    members = []
    for path in sorted(item for item in staging_root.rglob("*") if item.is_file()):
        relative = path.relative_to(staging_root).as_posix()
        if relative in excluded:
            continue
        members.append({
            "archive_path": relative,
            "byte_count": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    manifest = {
        "schema": "cp0-20-r002-f1-package-manifest-v1",
        "member_count_excluding_package_metadata": len(members),
        "members": members,
    }
    manifest_path = control / "PACKAGE_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    manifest_hash = sha256_file(manifest_path)
    (control / "PACKAGE_MANIFEST.json.sha256").write_text(
        f"{manifest_hash}  PACKAGE_MANIFEST.json\n", encoding="utf-8"
    )
    sums = []
    for path in sorted(item for item in staging_root.rglob("*") if item.is_file() and item.name != "SHA256SUMS.txt"):
        sums.append(f"{sha256_file(path)}  {path.relative_to(staging_root).as_posix()}")
    (control / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return manifest
