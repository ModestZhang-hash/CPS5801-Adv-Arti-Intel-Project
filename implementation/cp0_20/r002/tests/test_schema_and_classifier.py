import json
import unittest
from pathlib import Path

from implementation.cp0_20_dependency_classifier import (
    count_registry_units,
    derive_classification,
    rollup_dependency,
)
from implementation.schema_validation import assert_supported_schema, validate_instance


ROOT = Path(__file__).resolve().parents[1]


class ClassifierTests(unittest.TestCase):
    def test_valid_state_derivations(self):
        expected = {
            ("UPSTREAM", "VERIFIED_PRESENT"): "TECHNICALLY_MATERIALIZED",
            ("UPSTREAM", "VERIFIED_MISSING"): "TECHNICALLY_REQUIRED_MISSING",
            ("CP0_20_R002", "NOT_YET_CREATED"): "IMPLEMENTATION_CREATED",
            ("CP0_20_R002", "CREATED_AND_VERIFIED"): "IMPLEMENTATION_CREATED",
            ("NOT_APPLICABLE", "NOT_APPLICABLE"): "NOT_APPLICABLE",
        }
        self.assertEqual({key: derive_classification(*key) for key in expected}, expected)
        for schema_path in (ROOT / "schemas").glob("*.schema.json"):
            assert_supported_schema(json.loads(schema_path.read_text(encoding="utf-8")))

    def test_invalid_state_combinations_rejected(self):
        for owner, status in (("UPSTREAM", "NOT_YET_CREATED"), ("NOT_APPLICABLE", "VERIFIED_PRESENT"), ("CP0_20_R002", "VERIFIED_MISSING")):
            with self.subTest(owner=owner, status=status), self.assertRaises(ValueError):
                derive_classification(owner, status)

    def test_ambiguous_upstream_is_reconciliation_fatal(self):
        self.assertIsNone(derive_classification("UPSTREAM", "AMBIGUOUS"))
        rollup = rollup_dependency({"dependency_id": "CP0-08", "artifact_requirements": [{"artifact_role": "retriever", "lifecycle_owner": "UPSTREAM", "materialization_status": "AMBIGUOUS"}]})
        self.assertEqual(rollup["status"], "TECHNICAL_DEPENDENCY_AMBIGUOUS")

    def test_cp0_19_mixed_rollup(self):
        rollup = rollup_dependency({"dependency_id": "CP0-19", "artifact_requirements": [
            {"artifact_role": "frozen_price_table", "lifecycle_owner": "UPSTREAM", "materialization_status": "VERIFIED_MISSING"},
            {"artifact_role": "initial_budget_ledger", "lifecycle_owner": "CP0_20_R002", "materialization_status": "CREATED_AND_VERIFIED"},
        ]})
        self.assertEqual(rollup["blocking_roles"], ["frozen_price_table"])

    def test_cp0_14_governance_rollup(self):
        rollup = rollup_dependency({"dependency_id": "CP0-14", "artifact_requirements": [{"artifact_role": "model_policy", "lifecycle_owner": "NOT_APPLICABLE", "materialization_status": "NOT_APPLICABLE"}]})
        self.assertEqual(rollup["status"], "RESOLVED_EXACT_FROM_GOVERNANCE")

    def test_counts_use_declared_units(self):
        registry = {"dependencies": [
            {"dependency_id": "CP0-04", "artifact_requirements": [{"derived_classification": "TECHNICALLY_MATERIALIZED"}, {"derived_classification": "TECHNICALLY_MATERIALIZED"}]},
            {"dependency_id": "CP0-05", "artifact_requirements": [{"derived_classification": "TECHNICALLY_REQUIRED_MISSING"}]},
        ]}
        self.assertEqual(count_registry_units(registry), {"governance_cp0_count": 2, "artifact_role_count": 3, "technical_classification_counts": {"TECHNICALLY_MATERIALIZED": 2, "TECHNICALLY_REQUIRED_MISSING": 1}})

