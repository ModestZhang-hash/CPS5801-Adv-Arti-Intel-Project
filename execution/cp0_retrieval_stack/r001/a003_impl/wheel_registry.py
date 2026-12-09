from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from email.parser import BytesParser
from pathlib import Path


ALLOWED = {
    "torch": ("https://download.pytorch.org/whl/cu128", "direct_target"),
    "setuptools": ("https://pypi.org/simple", "direct_torch_dependency"),
    "sympy": ("https://pypi.org/simple", "direct_torch_dependency"),
    "networkx": ("https://pypi.org/simple", "direct_torch_dependency"),
    "jinja2": ("https://pypi.org/simple", "direct_torch_dependency"),
    "mpmath": ("https://pypi.org/simple", "transitive_sympy_dependency"),
    "markupsafe": ("https://pypi.org/simple", "transitive_jinja2_dependency"),
}


def canonical_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_top_level_dist_info(names: list[str]) -> tuple[str, str]:
    metadata = [name for name in names if re.fullmatch(r"[^/]+\.dist-info/METADATA", name)]
    wheel = [name for name in names if re.fullmatch(r"[^/]+\.dist-info/WHEEL", name)]
    if len(metadata) != 1 or len(wheel) != 1:
        raise ValueError(f"top-level dist-info cardinality metadata={metadata} wheel={wheel}")
    return metadata[0], wheel[0]


def tag_is_compatible(tag: str) -> bool:
    python_tag, abi_tag, platform_tag = tag.split("-", 2)
    if "cp313t" in tag or platform_tag not in {"win_amd64", "any"}:
        return False
    if python_tag in {"py3", "py2.py3"}:
        return abi_tag in {"none", "abi3"}
    if python_tag == "cp313":
        return abi_tag in {"cp313", "abi3", "none"}
    match = re.fullmatch(r"cp3(\d{1,2})", python_tag)
    return bool(match and abi_tag == "abi3" and int(match.group(1)) <= 13)


def inspect_wheel(path: Path) -> dict[str, object]:
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(f"CRC failure {path.name}:{bad}")
        metadata_name, wheel_name = find_top_level_dist_info(archive.namelist())
        metadata = BytesParser().parsebytes(archive.read(metadata_name))
        wheel_metadata = BytesParser().parsebytes(archive.read(wheel_name))
    name = metadata.get("Name")
    version = metadata.get("Version")
    if not name or not version:
        raise ValueError(f"missing metadata identity {path.name}")
    normalized = canonical_name(name)
    if normalized not in ALLOWED:
        raise ValueError(f"unauthorized package {normalized}")
    tags = sorted(wheel_metadata.get_all("Tag", []))
    if not tags or not any(tag_is_compatible(tag) for tag in tags):
        raise ValueError(f"incompatible wheel tags {path.name}:{tags}")
    source, role = ALLOWED[normalized]
    return {
        "filename": path.name,
        "byte_count": path.stat().st_size,
        "sha256": file_sha256(path),
        "name": name,
        "normalized_package_name": normalized,
        "version": version,
        "requires_python": metadata.get("Requires-Python"),
        "requires_dist": metadata.get_all("Requires-Dist", []),
        "wheel_tags": tags,
        "target_platform_compatible": True,
        "generator": wheel_metadata.get("Generator"),
        "root_is_purelib": wheel_metadata.get("Root-Is-Purelib"),
        "metadata_member": metadata_name,
        "wheel_member": wheel_name,
        "crc_status": "PASS",
        "source": source,
        "dependency_role": role,
    }


def build_registry(wheelhouse: Path) -> dict[str, object]:
    files = sorted(wheelhouse.iterdir(), key=lambda path: path.name.casefold())
    if not files or any(path.suffix.lower() != ".whl" for path in files):
        raise ValueError("source distribution or non-wheel artifact present")
    records = [inspect_wheel(path) for path in files]
    if {record["normalized_package_name"] for record in records} != set(ALLOWED):
        raise ValueError("acquired closure package set mismatch")
    torch = next(record for record in records if record["normalized_package_name"] == "torch")
    if torch["version"] != "2.11.0+cu128" or torch["wheel_tags"] != ["cp313-cp313-win_amd64"]:
        raise ValueError("frozen torch identity mismatch")
    return {
        "schema": "cp0-08-11-r001-a003-pytorch-acquisition-registry-v1",
        "authorization_token": "CP0-08-11-R001-A003-TARGETED-CUDA-RUNTIME-ACQUISITION-AND-RESUME-AUTHORIZED",
        "requested_torch": "torch==2.11.0",
        "wheel_family": "cu128",
        "python_abi": "cp313",
        "platform": "win_amd64",
        "binary_wheels_only": True,
        "source_distributions_present": False,
        "torchvision_present": False,
        "torchaudio_present": False,
        "wheel_count": len(records),
        "total_bytes": sum(int(record["byte_count"]) for record in records),
        "records": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    registry = build_registry(args.wheelhouse)
    if args.output.exists():
        raise SystemExit(f"APPEND_ONLY_OUTPUT_COLLISION:{args.output}")
    args.output.write_text(json.dumps(registry, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: registry[key] for key in ("wheel_count", "total_bytes", "binary_wheels_only")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

