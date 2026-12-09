from __future__ import annotations

import copy
import unittest

from tests.fixtures import (
    RetrievalFixture,
    ReusedObjectRetrievalFixture,
    load_profile,
    reserved_question,
)
from natural_rgb_runner import PlanValidationError, build_cluster_plan


class NaturalRgbRunnerTests(unittest.TestCase):
    def test_builds_exact_three_seed_dry_run_plan_with_hidden_audit_metadata(self) -> None:
        question = reserved_question()
        adapter = RetrievalFixture()
        plan = build_cluster_plan(question, load_profile(), adapter)

        self.assertEqual(plan["status"], "DRY_RUN_PLAN_ONLY")
        self.assertFalse(plan["empirical_execution"])
        self.assertFalse(plan["formal_cluster_complete"])
        self.assertEqual(plan["record_class"], "NON_EMPIRICAL_TEST_ONLY")
        self.assertEqual(
            [(run["run_id"], run["retrieval_seed"]) for run in plan["runs"]],
            [("run_1", 101), ("run_2", 202), ("run_3", 303)],
        )
        self.assertEqual([call["retrieval_seed"] for call in adapter.calls], [101, 202, 303])
        self.assertTrue(all(call["question_record"] is question for call in adapter.calls))
        self.assertTrue(all(call["top_m"] == 20 and call["k"] == 5 for call in adapter.calls))
        self.assertTrue(all(call["temperature"] == 0.1 for call in adapter.calls))
        first = plan["runs"][0]
        self.assertEqual(list(first["generator_evidence"]), ["E1", "E2", "E3", "E4", "E5"])
        self.assertEqual(first["generator_evidence"]["E1"], "Reserved evidence 101 item 1.")
        self.assertEqual(first["hidden_audit"]["passage_ids"][0], "passage-101-01")
        self.assertEqual(first["legacy_agent_id"], "run_1")
        self.assertIn("run-slot", first["legacy_agent_id_compatibility"])
        self.assertEqual(plan["controlled_only_fields"]["status"], "NOT_APPLICABLE")

    def test_equal_visible_content_is_allowed_when_package_records_are_independent(self) -> None:
        adapter = RetrievalFixture(equal_content=True)
        plan = build_cluster_plan(reserved_question(), load_profile(), adapter)
        pairs = plan["cross_run_overlap"]
        self.assertEqual(len(pairs), 3)
        self.assertTrue(all(pair["equal_visible_content"] for pair in pairs))
        self.assertEqual(len({run["evidence_package_id"] for run in plan["runs"]}), 3)
        self.assertEqual(len({run["evidence_package_record_id"] for run in plan["runs"]}), 3)

    def test_rejects_non_single_non_natural_rgb_or_synthetic_inputs(self) -> None:
        invalid_records = [
            [reserved_question()],
            {**reserved_question(), "dataset": "HotpotQA"},
            {**reserved_question(), "condition_id": "RGB_Controlled"},
            {**reserved_question(), "synthetic": True},
            {**reserved_question(), "questions": [reserved_question()]},
            {**reserved_question(), "record_class": "EMPIRICAL"},
            {**reserved_question(), "empirical_execution": True},
            {**reserved_question(), "question": " "},
        ]
        for record in invalid_records:
            with self.subTest(record=record):
                with self.assertRaises(PlanValidationError):
                    build_cluster_plan(record, load_profile(), RetrievalFixture())

    def test_candidate_shortage_and_seed_or_run_mismatch_fail_closed(self) -> None:
        mutations = [
            lambda package, _: {**package, "candidate_count": 19},
            lambda package, _: {**package, "passages": package["passages"][:4]},
            lambda package, _: {**package, "retrieval_seed": 999},
            lambda package, _: {**package, "run_id": "run_9"},
        ]
        for mutation in mutations:
            adapter = RetrievalFixture()
            adapter.mutate = mutation
            with self.subTest(mutation=mutation):
                with self.assertRaises(PlanValidationError):
                    build_cluster_plan(reserved_question(), load_profile(), adapter)

    def test_duplicate_package_ids_record_ids_or_object_identity_fail_closed(self) -> None:
        for field in ("package_id", "package_record_id"):
            adapter = RetrievalFixture()
            adapter.mutate = lambda package, _call, field=field: {**package, field: "duplicate"}
            with self.subTest(field=field):
                with self.assertRaises(PlanValidationError):
                    build_cluster_plan(reserved_question(), load_profile(), adapter)
        with self.assertRaises(PlanValidationError):
            build_cluster_plan(reserved_question(), load_profile(), ReusedObjectRetrievalFixture())

    def test_unknown_passage_duplicate_selected_passage_and_visibility_leakage_fail_closed(self) -> None:
        def unknown(package: dict, _call: int) -> dict:
            package["passages"][0]["passage_id"] = "not-in-top-m"
            return package

        def duplicate(package: dict, _call: int) -> dict:
            package["passages"][1]["passage_id"] = package["passages"][0]["passage_id"]
            return package

        def leak(package: dict, _call: int) -> dict:
            package["generator_visible_metadata"] = {"passage_id": package["passages"][0]["passage_id"]}
            return package

        for mutation in (unknown, duplicate, leak):
            adapter = RetrievalFixture()
            adapter.mutate = mutation
            with self.subTest(mutation=mutation.__name__):
                with self.assertRaises(PlanValidationError):
                    build_cluster_plan(reserved_question(), load_profile(), adapter)

    def test_frozen_retrieval_or_index_identity_mismatch_fails_closed(self) -> None:
        for field in ("retrieval_configuration_id", "index_identity_sha256"):
            adapter = RetrievalFixture()
            adapter.mutate = lambda package, _call, field=field: {**package, field: "wrong"}
            with self.subTest(field=field):
                with self.assertRaises(PlanValidationError):
                    build_cluster_plan(reserved_question(), load_profile(), adapter)

    def test_profile_tampering_fails_before_retrieval(self) -> None:
        for mutation in (
            lambda value: value.update(dataset="HotpotQA"),
            lambda value: value.update(condition_id="RGB_Controlled"),
            lambda value: value.update(run_count=2),
            lambda value: value.update(empirical_execution_authorized=True),
            lambda value: value["run_slots"][0].update(retrieval_seed=5801),
        ):
            profile = copy.deepcopy(load_profile())
            mutation(profile)
            adapter = RetrievalFixture()
            with self.subTest(profile=profile):
                with self.assertRaises(PlanValidationError):
                    build_cluster_plan(reserved_question(), profile, adapter)
                self.assertEqual(adapter.calls, [])


if __name__ == "__main__":
    unittest.main()
