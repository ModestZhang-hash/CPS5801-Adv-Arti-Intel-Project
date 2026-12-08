from __future__ import annotations

import argparse
import hashlib
import json
import re
import zipfile
from email.parser import BytesParser
from pathlib import Path


def canonical_name(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def target_compatible(tag: dict[str, str], raw_tag: str) -> bool:
    if "cp313t" in raw_tag or tag["platform_tag"] not in {"win_amd64", "any"}:
        return False
    python_tag, abi_tag = tag["python_tag"], tag["abi_tag"]
    if python_tag in {"py3", "py2.py3"}:
        return abi_tag in {"none", "abi3"}
    if python_tag == "cp313":
        return abi_tag in {"cp313", "abi3", "none"}
    match = re.fullmatch(r"cp3(\d{1,2})", python_tag)
    return bool(match and abi_tag == "abi3" and int(match.group(1)) <= 13)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheelhouse", required=True)
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--requests", required=True)
    args = parser.parse_args()
    wheelhouse = Path(args.wheelhouse)
    files = sorted(wheelhouse.iterdir(), key=lambda p: p.name)
    if not files or any(p.suffix.lower() != ".whl" for p in files):
        raise SystemExit("BLOCKED_SOURCE_DISTRIBUTION_OR_INVALID_ARTIFACT_PRESENT")
    if len({p.name.casefold() for p in files}) != len(files):
        raise SystemExit("BLOCKED_DUPLICATE_WHEEL_FILENAME")
    records = []
    for path in files:
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
            if bad:
                raise SystemExit(f"BLOCKED_WHEEL_CRC_FAILURE:{path.name}:{bad}")
            names = archive.namelist()
            metadata_names = [n for n in names if n.endswith(".dist-info/METADATA")]
            wheel_names = [n for n in names if n.endswith(".dist-info/WHEEL")]
            if len(metadata_names) != 1 or len(wheel_names) != 1:
                raise SystemExit(f"BLOCKED_INVALID_WHEEL_METADATA_CARDINALITY:{path.name}")
            metadata = BytesParser().parsebytes(archive.read(metadata_names[0]))
            wheel_meta = BytesParser().parsebytes(archive.read(wheel_names[0]))
            name = metadata.get("Name")
            version = metadata.get("Version")
            if not name or not version:
                raise SystemExit(f"BLOCKED_WHEEL_METADATA_IDENTITY_MISSING:{path.name}")
            tags = sorted(wheel_meta.get_all("Tag", []))
            split_tags = []
            for tag in tags:
                parts = tag.split("-")
                if len(parts) != 3:
                    raise SystemExit(f"BLOCKED_INVALID_WHEEL_TAG:{path.name}:{tag}")
                split_tags.append({"python_tag": parts[0], "abi_tag": parts[1], "platform_tag": parts[2]})
            is_target_compatible = any(target_compatible(t, tags[index]) for index, t in enumerate(split_tags))
            if not is_target_compatible:
                raise SystemExit(f"BLOCKED_INCOMPATIBLE_WHEEL_TARGET:{path.name}:{tags}")
            records.append({
                "filename": path.name,
                "byte_count": path.stat().st_size,
                "sha256": sha256(path),
                "name": name,
                "normalized_package_name": canonical_name(name),
                "version": version,
                "requires_python": metadata.get("Requires-Python"),
                "requires_dist": metadata.get_all("Requires-Dist", []),
                "wheel_tags": tags,
                "parsed_wheel_tags": split_tags,
                "target_platform_compatible": True,
                "generator": wheel_meta.get("Generator"),
                "root_is_purelib": wheel_meta.get("Root-Is-Purelib"),
                "metadata_member": metadata_names[0],
                "wheel_member": wheel_names[0],
                "crc_status": "PASS",
            })
    records.sort(key=lambda r: (r["normalized_package_name"], r["version"], r["filename"]))
    Path(args.inventory).write_text(json.dumps({"schema": "cp0-07b-wheelhouse-inventory-v1", "records": records}, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    requests = sorted({(r["normalized_package_name"], r["version"]) for r in records})
    Path(args.requests).write_text(json.dumps([{"normalized_package_name": n, "version": v} for n, v in requests], indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"wheel_count": len(records), "wheel_total_bytes": sum(r["byte_count"] for r in records)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
