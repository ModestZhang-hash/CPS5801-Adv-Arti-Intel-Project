from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "discover_cp0_05b_inputs.py"
SPEC = importlib.util.spec_from_file_location("discover_cp0_05b_inputs", MODULE_PATH)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MOD)


class TestDiscoveryUtilities(unittest.TestCase):
    def test_next_revision_does_not_create_output_revision(self):
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td)
            (parent / "r001").mkdir()
            name, path = MOD.next_revision(parent, "r")
            self.assertEqual(name, "r002")
            self.assertFalse(path.exists())

    def test_path_score_prefers_cp004_local_execution(self):
        package = Path(r"D:\project\package")
        canonical = Path(r"D:\project\CP0-04B_Local_Execution\raw\rgb\en_refine.json")
        incoming = Path(r"D:\project\incoming\en_refine.json")
        self.assertGreater(
            MOD.path_score(canonical, [r"raw\rgb\en_refine.json"], package),
            MOD.path_score(incoming, [r"raw\rgb\en_refine.json"], package),
        )

    def test_runtime_match_requires_all_frozen_fields(self):
        req = {
            "implementation": "CPython",
            "python_version": "3.13.14",
            "architecture_allowed": ["AMD64", "x86_64"],
            "standard_gil_required": True,
            "pyarrow_version": "25.0.0",
            "arrow_cpp_version": "25.0.0",
        }
        probe = {
            "probe_status": "PASS",
            "implementation": "CPython",
            "python_version": "3.13.14",
            "architecture": "AMD64",
            "gil_status": True,
            "pyarrow_version": "25.0.0",
            "arrow_cpp_version": "25.0.0",
        }
        self.assertTrue(MOD.runtime_matches(probe, req))
        probe["pyarrow_version"] = "24.0.0"
        self.assertFalse(MOD.runtime_matches(probe, req))


if __name__ == "__main__":
    unittest.main()
