"""Produce the protected POST inventory and exact PRE/POST comparison."""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from common import sha256_file, write_json_with_sidecar


PROJECT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
EXTERNAL = Path(r"D:\A811\r001\a003")
EXECUTION_CONTROL = PROJECT / "execution/cp0_20/runtime_prerequisite/r001/control"
EXCLUDED_RELATIVE = (
    "implementation/cp0_20/runtime_prerequisite/r001",
    "execution/cp0_20/runtime_prerequisite/r001",
    "output/cp0_20/runtime_prerequisite/r001",
    "runtime/cp0_20/openai_2_48_0_py31314_win_amd64_r001",
)
EXCLUDED_ABSOLUTE = tuple((PROJECT / value).resolve() for value in EXCLUDED_RELATIVE)


def is_excluded(path: Path) -> bool:
    resolved = path.resolve()
    return any(resolved == root or root in resolved.parents for root in EXCLUDED_ABSOLUTE)


def inventory_root(root: Path, kind: str, *, exclude: bool) -> list[dict[str, object]]:
    records = []
    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        if exclude:
            directories[:] = sorted(
                (name for name in directories if not is_excluded(current_path / name)),
                key=str.casefold,
            )
        else:
            directories[:] = sorted(directories, key=str.casefold)
        for name in sorted(filenames, key=str.casefold):
            path = current_path / name
            if exclude and is_excluded(path):
                continue
            records.append({
                "byte_count": path.stat().st_size,
                "relative_path": path.relative_to(root).as_posix(),
                "root": str(root),
                "root_kind": kind,
                "sha256": sha256_file(path),
            })
    records.sort(key=lambda item: item["relative_path"])
    return records


def main() -> int:
    external = inventory_root(EXTERNAL, "EXTERNAL_A003", exclude=False)
    project = inventory_root(PROJECT, "PROJECT_ROOT", exclude=True)
    records = external + project
    post = {
        "schema": "cp0_20_runtime_prerequisite_protected_inventory_v1",
        "phase": "POST",
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "project_root": str(PROJECT),
        "external_a003_root": str(EXTERNAL),
        "excluded_authorized_roots": list(EXCLUDED_RELATIVE),
        "project_file_count": len(project),
        "external_a003_file_count": len(external),
        "file_count": len(records),
        "files": records,
    }
    post_path = EXECUTION_CONTROL / "POST_PROTECTED_FILE_INVENTORY.json"
    write_json_with_sidecar(post_path, post)
    pre = json.loads((EXECUTION_CONTROL / "PRE_PROTECTED_FILE_INVENTORY.json").read_text(encoding="utf-8"))
    key = lambda item: (item["root_kind"], item["relative_path"])
    before = {key(item): item for item in pre["files"]}
    after = {key(item): item for item in post["files"]}
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = sorted(
        item for item in set(before) & set(after)
        if before[item]["byte_count"] != after[item]["byte_count"] or before[item]["sha256"] != after[item]["sha256"]
    )
    format_keys = lambda values: [{"root_kind": root_kind, "relative_path": relative_path} for root_kind, relative_path in values]
    comparison = {
        "schema": "cp0_20_runtime_prerequisite_protected_comparison_v1",
        "pre_file_count": pre["file_count"], "post_file_count": post["file_count"],
        "pre_project_file_count": pre["project_file_count"], "post_project_file_count": post["project_file_count"],
        "pre_external_a003_file_count": pre["external_a003_file_count"], "post_external_a003_file_count": post["external_a003_file_count"],
        "added_count": len(added), "removed_count": len(removed), "changed_count": len(changed),
        "added": format_keys(added), "removed": format_keys(removed), "changed": format_keys(changed),
        "authorized_roots_excluded": list(EXCLUDED_RELATIVE),
        "protected_upstream_mutation": bool(added or removed or changed),
        "pass": not (added or removed or changed),
    }
    write_json_with_sidecar(EXECUTION_CONTROL / "PROTECTED_FILE_COMPARISON.json", comparison)
    print(json.dumps(comparison, sort_keys=True))
    return 0 if comparison["pass"] else 27


if __name__ == "__main__":
    raise SystemExit(main())
