from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from cp0_06b_cli import validate_resolved_inputs_with_adapter
from cp0_06b_core import CP0Error
from test_cp0_06b_logical_snapshot_reconstruction import build_artifact


class FuturePreflightAdapterGateTests(unittest.TestCase):
    def build_inputs(self, base: Path):
        entries = []
        resolved = []
        for space in ("rgbn", "hqan", "rgbc"):
            directory = base / space
            directory.mkdir()
            entry, _ = build_artifact(directory, space)
            entries.append(entry)
            resolved.append({"artifact_space": space, "selected_runtime_locator": str(directory / "source_units.jsonl")})
        return {"registry_schema": "cp0_06b_input_registry_v3", "entries": entries}, {"registry_schema": "cp0_06b_resolved_input_registry_v3", "entries": resolved}

    def test_future_preflight_gate_scans_all_three_spaces(self):
        with tempfile.TemporaryDirectory() as td:
            registry, resolved = self.build_inputs(Path(td))
            result = validate_resolved_inputs_with_adapter(resolved, registry)
        self.assertEqual([item["artifact_space"] for item in result["entries"]], ["rgbn", "hqan", "rgbc"])
        self.assertTrue(all(item["status"] == "PASS" for item in result["entries"]))

    def test_future_preflight_gate_requires_complete_reconstruction(self):
        with tempfile.TemporaryDirectory() as td:
            registry, resolved = self.build_inputs(Path(td))
            registry["entries"][1]["expected_logical_snapshot_content_sha256"] = "0" * 64
            with self.assertRaises(CP0Error) as caught:
                validate_resolved_inputs_with_adapter(resolved, registry)
        self.assertEqual(caught.exception.code, "BLOCKED_LAYER1_LOGICAL_SNAPSHOT_RECONSTRUCTION_MISMATCH")

    def test_future_preflight_gate_reports_no_layer2_output(self):
        with tempfile.TemporaryDirectory() as td:
            registry, resolved = self.build_inputs(Path(td))
            result = validate_resolved_inputs_with_adapter(resolved, registry)
            self.assertTrue(all(item["no_layer2_output"] for item in result["entries"]))
            self.assertFalse(any((Path(td) / name).exists() for name in ("run_a", "run_b", "FORMAL_EXECUTION_STARTED.json")))


if __name__ == "__main__":
    unittest.main()
