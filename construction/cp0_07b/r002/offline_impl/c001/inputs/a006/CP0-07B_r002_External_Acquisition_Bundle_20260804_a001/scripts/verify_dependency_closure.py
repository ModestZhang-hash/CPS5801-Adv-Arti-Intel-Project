from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from packaging.markers import default_environment
    from packaging.requirements import Requirement
    from packaging.version import Version
except ImportError:
    from pip._vendor.packaging.markers import default_environment
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.version import Version


def normalize(value: str) -> str:
    import re
    return re.sub(r"[-_.]+", "-", value).lower()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    records = json.loads(Path(args.inventory).read_text(encoding="utf-8"))["records"]
    selected = {r["normalized_package_name"]: r for r in records}
    env = default_environment()
    env.update({
        "python_version": "3.13", "python_full_version": "3.13.0",
        "os_name": "nt", "sys_platform": "win32", "platform_system": "Windows",
        "platform_machine": "AMD64", "implementation_name": "cpython",
        "implementation_version": "3.13.0", "extra": "",
    })
    rows = []
    failures = []
    for parent in records:
        for raw in parent.get("requires_dist", []):
            requirement = Requirement(raw)
            marker_result = True if requirement.marker is None else requirement.marker.evaluate(env)
            child = selected.get(normalize(requirement.name)) if marker_result else None
            version_match = bool(child and (not requirement.specifier or Version(child["version"]) in requirement.specifier))
            row = {
                "parent_package": parent["normalized_package_name"],
                "parent_version": parent["version"],
                "raw_requires_dist": raw,
                "evaluated_marker_result": marker_result,
                "selected_dependency_package": child["normalized_package_name"] if child else None,
                "selected_dependency_version": child["version"] if child else None,
                "matching_wheel_filename": child["filename"] if child and version_match else None,
                "version_constraint_satisfied": version_match if marker_result else None,
            }
            rows.append(row)
            if marker_result and not version_match:
                failures.append(row)
    if failures:
        raise SystemExit("BLOCKED_INCOMPLETE_WHEEL_DEPENDENCY_CLOSURE:" + json.dumps(failures, sort_keys=True))
    output = {"schema": "cp0-07b-dependency-closure-v1", "status": "PASS", "target_environment": env, "records": rows, "failure_count": 0}
    Path(args.output).write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": "PASS", "evaluated_requirement_count": len(rows)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
