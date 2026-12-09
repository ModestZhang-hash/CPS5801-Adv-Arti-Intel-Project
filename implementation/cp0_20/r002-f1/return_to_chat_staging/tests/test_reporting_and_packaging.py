import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parents[2]
sys.path.insert(0, str(ROOT / "implementation"))

from cp0_20_reports_v3 import baseline_gap_map, build_gap_delta, summarize_records
from protected_inventory_v3 import compare_inventory_records
from return_packager_v3 import build_deterministic_zip


class ReportingTests(unittest.TestCase):
    def test_r002_baseline_is_exactly_32_unique_gap_keys(self):
        registry = PROJECT_ROOT / "implementation" / "cp0_20" / "r002" / "registry" / "RESOLVED_FROZEN_DEPENDENCY_REGISTRY.json"
        gaps = baseline_gap_map(registry)
        self.assertEqual(32, len(gaps))
        self.assertEqual(32, len(set(gaps)))
        self.assertEqual("AMBIGUOUS", gaps[("CP0-04", "raw_rgb")])
        self.assertEqual("VERIFIED_MISSING", gaps[("CP0-19", "budget_ledger_contract")])

    def test_delta_classifies_fixed_and_true_gap_without_dropping_keys(self):
        baseline = {
            ("CP0-04", "raw_rgb"): "AMBIGUOUS",
            ("CP0-13", "generator_prompt"): "VERIFIED_MISSING",
        }
        records = [
            {
                "dependency_id": "CP0-04", "artifact_role": "raw_rgb",
                "materialization_status": "VERIFIED_PRESENT", "resolution_form": "COMPLETE_COMPOSITE_SET",
                "selected_evidence": [{"sha256": "a" * 64}], "blocking_for_full_preflight": False,
                "repair_category": "FALSE_POSITIVE_CARDINALITY",
            },
            {
                "dependency_id": "CP0-13", "artifact_role": "generator_prompt",
                "materialization_status": "VERIFIED_MISSING", "resolution_form": "NO_VALID_RESOLUTION",
                "selected_evidence": [], "blocking_for_full_preflight": True,
                "repair_category": "TRUE_TECHNICAL_GAP",
            },
        ]
        delta = build_gap_delta(baseline, records)
        self.assertEqual(2, len(delta))
        self.assertTrue(delta[0]["changed"])
        self.assertFalse(delta[1]["changed"])

    def test_summary_counts_readiness_blockers_separately(self):
        records = [
            {"materialization_status": "VERIFIED_PRESENT", "blocking_for_full_preflight": False},
            {"materialization_status": "VERIFIED_MISSING", "blocking_for_full_preflight": True},
            {"materialization_status": "MATERIALIZATION_PENDING", "blocking_for_full_preflight": True},
        ]
        summary = summarize_records(records)
        self.assertEqual(1, summary["verified_missing_count"])
        self.assertEqual(1, summary["materialization_pending_count"])
        self.assertEqual(2, summary["full_preflight_blocking_count"])


class InventoryTests(unittest.TestCase):
    def test_inventory_comparison_detects_changed_added_and_removed(self):
        pre = [
            {"root_kind": "PROJECT_ROOT", "relative_path": "same", "byte_count": 1, "sha256": "a" * 64},
            {"root_kind": "PROJECT_ROOT", "relative_path": "changed", "byte_count": 1, "sha256": "b" * 64},
            {"root_kind": "PROJECT_ROOT", "relative_path": "removed", "byte_count": 1, "sha256": "c" * 64},
        ]
        post = [
            {"root_kind": "PROJECT_ROOT", "relative_path": "same", "byte_count": 1, "sha256": "a" * 64},
            {"root_kind": "PROJECT_ROOT", "relative_path": "changed", "byte_count": 2, "sha256": "d" * 64},
            {"root_kind": "PROJECT_ROOT", "relative_path": "added", "byte_count": 1, "sha256": "e" * 64},
        ]
        result = compare_inventory_records(pre, post)
        self.assertFalse(result["pass"])
        self.assertEqual(["PROJECT_ROOT:changed"], result["changed"])
        self.assertEqual(["PROJECT_ROOT:added"], result["added"])
        self.assertEqual(["PROJECT_ROOT:removed"], result["removed"])


class PackagingTests(unittest.TestCase):
    def test_deterministic_zip_is_byte_identical_and_has_fixed_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "staging"
            root.mkdir()
            (root / "b.txt").write_text("b\n", encoding="utf-8")
            (root / "a.txt").write_text("a\n", encoding="utf-8")
            one = Path(td) / "one.zip"
            two = Path(td) / "two.zip"
            first_hash = build_deterministic_zip(root, one)
            second_hash = build_deterministic_zip(root, two)
            self.assertEqual(first_hash, second_hash)
            self.assertEqual(one.read_bytes(), two.read_bytes())
            with zipfile.ZipFile(one) as archive:
                self.assertEqual(["a.txt", "b.txt"], archive.namelist())
                self.assertTrue(all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in archive.infolist()))
            self.assertEqual(hashlib.sha256(one.read_bytes()).hexdigest(), first_hash)


if __name__ == "__main__":
    unittest.main()
