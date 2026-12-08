import json
import tempfile
import unittest
from pathlib import Path

from implementation.cp0_20_preflight_guard import AUTHORIZATION_TOKEN
from implementation.run_r002 import run_governance_dependency_preflight


R002_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = R002_ROOT.parents[2]
AUTHORITY_PATH = R002_ROOT / "authority/R002_GOVERNANCE_BRIDGE_AUTHORITY.md"
DESIGN_PATH = PROJECT_ROOT / "docs/superpowers/specs/2026-08-09-cp0-20-r002-governance-dependency-reconciliation-design.md"


def flatten_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten_tests(item)
        else:
            yield item


class RunR002Tests(unittest.TestCase):
    def run_fixture(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        return run_governance_dependency_preflight({
            "allow_optional_full_preflight_preparation": False,
            "authority_path": str(AUTHORITY_PATH),
            "authority_sha256": "c9879caac6742acf004a7a48858d9587777b90ac615c802cd202ac9d5f6441dc",
            "authorization_token": AUTHORIZATION_TOKEN,
            "design_path": str(DESIGN_PATH),
            "design_sha256": "c7fd61c31abf74e0eb4561d76c0235c8cc6374118b4e20e0303642d87f07d66d",
            "project_root": temporary.name,
            "revision_root": str(R002_ROOT),
        })

    def test_missing_roles_yield_bounded_terminal(self):
        result = self.run_fixture()
        self.assertEqual(result["status"]["terminal_status"], "BLOCKED_TRUE_TECHNICAL_DEPENDENCIES_MISSING")
        self.assertEqual(result["hard_stop_status"]["hard_stop_count"], 1)
        self.assertEqual(result["hard_stop_status"]["events"][0]["severity"], "DOWNSTREAM_BLOCKING")

    def test_milestones_pass_under_bounded_block(self):
        result = self.run_fixture()
        self.assertTrue(all(value == "PASS" for value in result["status"]["milestones"].values()))

    def test_full_preflight_and_smoke_counts_zero(self):
        counts = self.run_fixture()["execution_counts"]
        self.assertEqual((counts["full_preflight_runs"], counts["smoke_executed"], counts["smoke_registered"], counts["named_negative_executed"], counts["named_negative_registered"]), (0, 0, 37, 0, 8))

    def test_zero_dispatch_end_to_end(self):
        counts = self.run_fixture()["execution_counts"]
        self.assertEqual((counts["api_model_calls"], counts["network_calls"], counts["confirmatory_access"], counts["seed_5801_executed"]), (0, 0, False, False))

    def test_registry_test_bijection(self):
        registered = json.loads((R002_ROOT / "tests/r002_test_registry.json").read_text(encoding="utf-8"))["tests"]
        registered_keys = {(item["module"], item["class"], item["test_name"]) for item in registered}
        suite = unittest.defaultTestLoader.discover(str(R002_ROOT / "tests"), pattern="test_*.py")
        discovered_keys = {(test.__class__.__module__.split(".")[-1], test.__class__.__name__, test._testMethodName) for test in flatten_tests(suite)}
        self.assertEqual(len(registered), 52)
        self.assertEqual(len({item["test_id"] for item in registered}), 52)
        self.assertEqual(registered_keys, discovered_keys)
