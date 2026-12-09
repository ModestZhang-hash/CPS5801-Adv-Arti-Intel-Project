import hashlib
from pathlib import Path


def _is_within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def inventory_files(project_root: Path, excluded_root: Path) -> dict:
    root = project_root.resolve(strict=True)
    excluded = excluded_root.resolve()
    records = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        resolved = path.resolve()
        if not _is_within(resolved, root):
            raise ValueError(f"PROTECTED_PATH_ESCAPE:{resolved}")
        if _is_within(resolved, excluded):
            continue
        relative = resolved.relative_to(root).as_posix()
        digest = hashlib.sha256()
        with resolved.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        records.append({"byte_count": resolved.stat().st_size, "relative_path": relative, "sha256": digest.hexdigest()})
    records.sort(key=lambda item: item["relative_path"])
    aggregate_input = "".join(f"{item['relative_path']}\t{item['byte_count']}\t{item['sha256']}\n" for item in records).encode("utf-8")
    return {
        "aggregate_sha256": hashlib.sha256(aggregate_input).hexdigest(),
        "file_count": len(records),
        "files": records,
        "schema": "cp0_20_r002_protected_file_inventory_v1",
        "scope": "all pre-existing project files excluding the exact implementation/cp0_20/r002 namespace",
    }


def compare_inventories(pre: dict, post: dict) -> dict:
    before = {item["relative_path"]: (item["byte_count"], item["sha256"]) for item in pre["files"]}
    after = {item["relative_path"]: (item["byte_count"], item["sha256"]) for item in post["files"]}
    return {
        "added": sorted(set(after) - set(before)),
        "changed": sorted(path for path in set(before) & set(after) if before[path] != after[path]),
        "equal": before == after and pre["file_count"] == post["file_count"],
        "missing": sorted(set(before) - set(after)),
        "post_aggregate_sha256": post["aggregate_sha256"],
        "post_file_count": post["file_count"],
        "pre_aggregate_sha256": pre["aggregate_sha256"],
        "pre_file_count": pre["file_count"],
        "schema": "cp0_20_r002_protected_file_comparison_v1",
    }


def assert_unchanged(comparison: dict) -> None:
    if not comparison.get("equal"):
        raise RuntimeError("BLOCKED_PROTECTED_UPSTREAM_MUTATION")

