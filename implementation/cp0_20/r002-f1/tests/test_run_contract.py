import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from cp0_20_artifact_catalog_v3 import build_catalog
from run_r002_f1 import (
    authorization_summary,
    readiness_blocker_entries,
    records_to_registry,
    test_suite_specs,
    true_gap_entries,
    write_schemas,
)


class RunContractTests(unittest.TestCase):
    def test_registry_groups_40_roles_under_16_dependencies(self):
        registry = records_to_registry(build_catalog())
        self.assertEqual("cp0_20_corrected_resolved_dependency_registry_v3", registry["schema"])
        self.assertEqual(16, len(registry["dependencies"]))
        self.assertEqual(
            40,
            sum(len(item["artifact_requirements"]) for item in registry["dependencies"]),
        )

    def test_true_gaps_and_readiness_blockers_keep_materialization_pending_separate(self):
        missing = {
            "dependency_id": "CP0-13", "artifact_role": "generator_prompt",
            "materialization_status": "VERIFIED_MISSING", "cardinality": "SINGLE_ARTIFACT",
            "blocking_for_full_preflight": True, "searched_evidence": [{"path": "x"}],
        }
        pending = {
            "dependency_id": "CP0-X", "artifact_role": "pending",
            "materialization_status": "MATERIALIZATION_PENDING", "cardinality": "SINGLE_ARTIFACT",
            "blocking_for_full_preflight": True, "searched_evidence": [{"path": "y"}],
        }
        self.assertEqual([missing], true_gap_entries([missing, pending]))
        self.assertEqual([missing, pending], readiness_blocker_entries([missing, pending]))

    def test_all_v3_schema_documents_are_emitted_as_valid_json(self):
        with tempfile.TemporaryDirectory() as td:
            paths = write_schemas(Path(td))
            self.assertGreaterEqual(len(paths), 6)
            for path in paths:
                document = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual("https://json-schema.org/draft/2020-12/schema", document["$schema"])

    def test_authorization_summary_is_zero_dispatch(self):
        summary = authorization_summary()
        self.assertEqual(0, summary["api_calls"])
        self.assertEqual(0, summary["network_calls"])
        self.assertFalse(summary["seed_5801_executed"])
        self.assertFalse(summary["core_smoke_executed"])
        self.assertFalse(summary["pilot_executed"])

    def test_each_test_suite_runs_from_its_own_import_root(self):
        project_root = Path(r"D:\project")
        namespace = project_root / "implementation" / "cp0_20" / "r002-f1"
        specs = test_suite_specs(namespace, project_root)
        self.assertEqual(namespace, specs[0]["cwd"])
        self.assertEqual(project_root / "implementation" / "cp0_20" / "r002", specs[1]["cwd"])


if __name__ == "__main__":
    unittest.main()
