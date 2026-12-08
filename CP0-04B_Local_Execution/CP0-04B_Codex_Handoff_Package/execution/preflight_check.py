#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import pathlib
import platform
import shutil
import socket
import sys
from datetime import datetime, timezone

REQUIRED_MAJOR = 3
REQUIRED_MINOR = 13
REQUIRED_PATCH = 14
MIN_FREE_BYTES = 2 * 1024 * 1024 * 1024
TARGET_HOSTS = ["raw.githubusercontent.com", "curtis.ml.cmu.edu"]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execution-root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent)
    args = parser.parse_args()
    root = args.execution_root.resolve()
    reports = root / "reports"
    reports.mkdir(parents=True, exist_ok=True)

    version = sys.version_info
    python_exact = (version.major, version.minor, version.micro) == (REQUIRED_MAJOR, REQUIRED_MINOR, REQUIRED_PATCH)
    architecture = platform.machine()
    windows = platform.system().casefold() == "windows"
    free_bytes = shutil.disk_usage(root).free
    dns = {}
    for host in TARGET_HOSTS:
        try:
            addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
            dns[host] = {"status": "PASS", "addresses": addresses}
        except Exception as exc:
            dns[host] = {"status": "FAIL", "error": f"{type(exc).__name__}: {exc}"}

    reserve_candidates = list(root.rglob("hotpot_dev_distractor_v1.json"))
    target_existing = [
        root / "raw" / "rgb" / "en_refine.json",
        root / "raw" / "rgb" / "en_int.json",
        root / "raw" / "rgb" / "en_fact.json",
        root / "raw" / "hotpotqa" / "hotpot_train_v1.1.json",
    ]
    unknown_existing = [str(path) for path in target_existing if path.exists()]

    checks = {
        "native_windows_x64": windows and architecture.casefold() in {"amd64", "x86_64"},
        "python_exact_3_13_14": python_exact,
        "standard_gil_build": not bool(getattr(sys, "_is_gil_enabled", lambda: True)() is False),
        "free_disk_at_least_2gb": free_bytes >= MIN_FREE_BYTES,
        "dns_all_hosts": all(item["status"] == "PASS" for item in dns.values()),
        "reserve_file_absent": not reserve_candidates,
        "no_preexisting_target_raw_files": not unknown_existing,
    }
    overall = "PASS" if all(checks.values()) else "BLOCKED"
    report = {
        "timestamp_utc": utc_now(),
        "overall_status": overall,
        "checks": checks,
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "architecture": architecture,
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "executable": sys.executable,
            "virtual_env": os.environ.get("VIRTUAL_ENV"),
            "free_bytes": free_bytes,
        },
        "dns": dns,
        "reserve_candidates": [str(p) for p in reserve_candidates],
        "preexisting_target_raw_files": unknown_existing,
    }
    output = reports / "preflight_report.json"
    output.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if overall == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
