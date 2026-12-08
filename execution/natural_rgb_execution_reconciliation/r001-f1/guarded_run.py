"""One offline bootstrap for every project import, test cycle, and packaging run."""
from __future__ import annotations

import builtins
import io
import json
import os
from pathlib import Path
import runpy
import socket
import sys
import unittest

ROOT = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence")
I = ROOT / "implementation/natural_rgb_execution_reconciliation/r001-f1"
E = ROOT / "execution/natural_rgb_execution_reconciliation/r001-f1"
O = ROOT / "output/natural_rgb_execution_reconciliation/r001-f1"
sys.dont_write_bytecode = True
for key in ("OPENAI_API_KEY", "AZURE_OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
    if key in os.environ:
        del os.environ[key]

EVENTS = {"network_attempts": 0, "provider_import_attempts": 0, "inactive_route_attempts": 0, "frozen_builder_calls": 0}


def deny_network(*args, **kwargs):
    EVENTS["network_attempts"] += 1
    raise RuntimeError("BLOCKED_UNAUTHORIZED_NETWORK_OR_API_PATH")


for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
    setattr(socket, name, deny_network)
for name in ("connect", "connect_ex", "sendto", "sendmsg", "send", "sendall"):
    if hasattr(socket.socket, name):
        setattr(socket.socket, name, deny_network)

original_import = builtins.__import__
PROVIDERS = {"openai", "anthropic", "requests", "httpx", "aiohttp", "urllib3"}
INACTIVE = {"cp0_20_runner", "a003_worker", "evaluator_payload_builder", "verdict", "controlled_fixture", "retrieval_stack"}


def checked_import(name, *args, **kwargs):
    top = name.split(".")[0]
    if top in PROVIDERS:
        EVENTS["provider_import_attempts"] += 1
        raise RuntimeError("PROVIDER_IMPORT_PROHIBITED")
    if top in INACTIVE:
        EVENTS["inactive_route_attempts"] += 1
        raise RuntimeError("INACTIVE_ROUTE_IMPORT_PROHIBITED")
    return original_import(name, *args, **kwargs)


def trace_calls(frame, event, arg):
    if event == "call" and frame.f_code.co_filename.endswith("generator_payload_builder.py"):
        if frame.f_code.co_name == "_payload":
            EVENTS["frozen_builder_calls"] += 1
        elif frame.f_code.co_name in {"build_generator_payloads", "validate_generator_payloads"}:
            EVENTS["inactive_route_attempts"] += 1
            raise RuntimeError("MIXED_ORCHESTRATOR_PROHIBITED")


def write_new(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(value if isinstance(value, str) else json.dumps(value, indent=2) + "\n")


builtins.__import__ = checked_import
sys.setprofile(trace_calls)
sys.path.insert(0, str(I))
os.environ["NATURAL_RGB_OFFLINE_GUARD_INSTALLED"] = "1"

if __name__ == "__main__":
    label, target = sys.argv[1:3]
    if target.endswith(".py"):
        runpy.run_path(target, run_name="__main__")
        write_new(E / (label + "_GUARD.json"), EVENTS)
    else:
        loader = unittest.TestLoader()
        suite = loader.discover(str(I / "tests"), top_level_dir=str(I)) if target == "ALL" else loader.loadTestsFromName(target)
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        failed_methods = {getattr(test, "test_case", test).id() for test, _ in result.failures}
        error_methods = {getattr(test, "test_case", test).id() for test, _ in result.errors}
        report = {"label": label, "tests_run": result.testsRun, "passed": result.testsRun - len(failed_methods | error_methods) - len(result.skipped), "failed": len(failed_methods), "failure_events": len(result.failures), "errors": len(error_methods), "skipped": len(result.skipped), "guard_installed_before_project_imports": True, "credentials_removed_without_reading_values": True, "events": EVENTS, "failures": [{"test": test.id(), "traceback": tb} for test, tb in result.failures + result.errors]}
        write_new(E / (label + ".txt"), stream.getvalue())
        write_new(E / (label + ".json"), report)
        print(stream.getvalue())
        print(json.dumps({key: value for key, value in report.items() if key != "failures"}))
        if any(EVENTS[key] for key in ("network_attempts", "provider_import_attempts", "inactive_route_attempts")):
            raise SystemExit(3)
        raise SystemExit(0 if result.wasSuccessful() else 1)
