from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path


def normalize_project(value: str) -> str:
    return re.sub(r"[-_.]+", "-", value).lower()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def compare(inventory: dict, registry: dict) -> dict:
    expected = list(registry.get("records", []))
    observed = list(inventory.get("records", []))

    for row in expected:
        row["_normalized_project"] = normalize_project(
            str(row.get("normalized_project", row.get("project", "")))
        )
    for row in observed:
        row["_normalized_project"] = normalize_project(
            str(row.get("normalized_package_name", row.get("project", "")))
        )

    filename_counts = Counter(str(row.get("filename", "")).lower() for row in observed)
    project_counts = Counter(row["_normalized_project"] for row in observed)
    duplicate_filenames = sorted(name for name, count in filename_counts.items() if count > 1)
    duplicate_projects = sorted(name for name, count in project_counts.items() if count > 1)

    expected_by_project = {row["_normalized_project"]: row for row in expected}
    observed_by_project = {}
    for row in observed:
        observed_by_project.setdefault(row["_normalized_project"], row)

    missing = sorted(set(expected_by_project) - set(observed_by_project))
    unexpected = sorted(set(observed_by_project) - set(expected_by_project))
    filename_mismatches = []
    version_mismatches = []
    byte_mismatches = []
    hash_mismatches = []

    for project in sorted(set(expected_by_project) & set(observed_by_project)):
        wanted = expected_by_project[project]
        actual = observed_by_project[project]
        if str(actual.get("filename")) != str(wanted.get("filename")):
            filename_mismatches.append(
                {"project": project, "expected": wanted.get("filename"), "observed": actual.get("filename")}
            )
        if str(actual.get("version")) != str(wanted.get("version")):
            version_mismatches.append(
                {"project": project, "expected": wanted.get("version"), "observed": actual.get("version")}
            )
        if int(actual.get("byte_count", -1)) != int(wanted.get("byte_count", -2)):
            byte_mismatches.append(
                {"project": project, "expected": wanted.get("byte_count"), "observed": actual.get("byte_count")}
            )
        if str(actual.get("sha256", "")).lower() != str(wanted.get("sha256", "")).lower():
            hash_mismatches.append(
                {"project": project, "expected": wanted.get("sha256"), "observed": actual.get("sha256")}
            )

    sdist_files = sorted(
        str(row.get("filename", "")) for row in observed if not str(row.get("filename", "")).lower().endswith(".whl")
    )
    expected_count = int(registry.get("entry_count", len(expected)))
    failures = (
        missing
        or unexpected
        or filename_mismatches
        or version_mismatches
        or byte_mismatches
        or hash_mismatches
        or duplicate_filenames
        or duplicate_projects
        or sdist_files
        or len(expected) != expected_count
        or len(observed) != expected_count
    )
    return {
        "schema": "cp0-07b-a006-frozen-target-registry-validation-v1",
        "status": "FAIL" if failures else "PASS",
        "expected_wheel_count": expected_count,
        "observed_wheel_count": len(observed),
        "missing_wheels": missing,
        "unexpected_wheels": unexpected,
        "sdist_count": len(sdist_files),
        "sdist_files": sdist_files,
        "filename_mismatches": filename_mismatches,
        "version_mismatches": version_mismatches,
        "byte_count_mismatches": byte_mismatches,
        "sha256_mismatches": hash_mismatches,
        "duplicate_filenames": duplicate_filenames,
        "duplicate_normalized_projects": duplicate_projects,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = compare(read_json(Path(args.inventory)), read_json(Path(args.registry)))
    write_json(Path(args.output), result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
