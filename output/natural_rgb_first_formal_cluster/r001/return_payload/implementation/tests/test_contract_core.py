from __future__ import annotations

import copy
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from cluster_core import (
    AuthorizationError,
    BudgetError,
    EvidenceError,
    SelectionError,
    SingleClusterGuard,
    answer_classes,
    build_evaluator_input,
    build_request_plan,
    compute_overlap,
    deterministic_select,
    manual_review_route,
    normalize_answer,
    retry_allowed,
    settle_cost,
    validate_evidence_package,
    validate_transport_boundary,
    whole_cluster_admission,
)
from records import AppendOnlyStore, SecretError, assert_no_secrets
from return_package import build_deterministic_zip, verify_payload


def eligible(question_id: str, question: str, reference: object) -> dict:
    return {
        "question_id": question_id,
        "question": question,
        "reference": reference,
        "dataset": "RGB",
        "language": "en",
        "artifact_space": "rgbn",
        "synthetic": False,
        "controlled_only": False,
        "quarantined": False,
        "malformed": False,
        "evidence_misidentified": False,
    }


def evidence_package(run_id: str = "run_1", seed: int = 101) -> dict:
    passages = []
    for index in range(5):
        passages.append(
            {
                "passage_id": f"p{index}",
                "document_id": f"d{index}",
                "source_id": f"s{index}",
                "text": f"passage {index}",
                "retrieval_rank": index + 1,
            }
        )
    return {
        "package_id": f"package-{run_id}",
        "package_record_id": f"record-{run_id}",
        "question_id": "rgb:en_fact:1",
        "run_id": run_id,
        "retrieval_seed": seed,
        "condition_id": "N",
        "artifact_space": "rgbn",
        "retrieval_configuration_id": "662dd1d9b213b6861fd97e4cdd364abe4348f61322a2ad1d1ef77a16ec432bf2",
        "index_identity_sha256": "076e05107208baf62959380f01fe5f1cd0e9f0c98e9dd87bfe435eb106ac7af6",
        "candidate_passage_ids": [f"p{i}" for i in range(20)],
        "candidate_count": 20,
        "passages": passages,
    }


class SelectionTests(unittest.TestCase):
    def test_selector_uses_literal_digest_order_and_returns_one(self) -> None:
        records = [
            eligible("rgb:en_fact:2", "Second?", "B"),
            eligible("rgb:en_refine:4", "Third?", "C"),
            eligible("rgb:en_fact:1", "First?", "A"),
        ]
        result = deterministic_select(records, reserved_ids=set(), prior_ids=set())
        self.assertEqual(result["selected"]["question_id"], "rgb:en_fact:1")
        self.assertEqual(
            result["selection_digest"],
            "297875dfec1a54dff95778ba101550da98db5ade8a3764eb804461ecec89fef5",
        )
        self.assertEqual(result["selected_count"], 1)

    def test_selector_excludes_reserved_prior_malformed_and_controlled(self) -> None:
        records = [
            eligible("reserved", "r", "x"),
            eligible("prior", "p", "x"),
            {**eligible("bad", "b", "x"), "malformed": True},
            {**eligible("controlled", "c", "x"), "controlled_only": True},
            eligible("good", "g", "x"),
        ]
        result = deterministic_select(records, {"reserved"}, {"prior"})
        self.assertEqual(result["selected"]["question_id"], "good")
        self.assertEqual(result["reserved_exclusion_ids"], ["reserved"])
        self.assertEqual(result["prior_exclusion_ids"], ["prior"])

    def test_selector_deduplicates_normalized_text_by_lower_id(self) -> None:
        result = deterministic_select(
            [eligible("b", " Same  question ", "x"), eligible("a", "same question", "y")],
            set(),
            set(),
        )
        self.assertEqual(result["eligible_ids"], ["a"])
        self.assertEqual(result["duplicate_resolution_count"], 1)

    def test_selector_rejects_missing_reference_and_empty_pool(self) -> None:
        with self.assertRaises(SelectionError):
            deterministic_select([eligible("a", "q", "")], set(), set())

    def test_empirical_outcome_fields_do_not_affect_selection(self) -> None:
        base = [eligible("a", "A?", "x"), eligible("b", "B?", "y")]
        changed = copy.deepcopy(base)
        changed[0].update({"expected_cost": "999", "agreement": False, "retrieval_quality": 0})
        self.assertEqual(
            deterministic_select(base, set(), set())["selected"]["question_id"],
            deterministic_select(changed, set(), set())["selected"]["question_id"],
        )

    def test_manifest_reports_count_after_each_eligibility_rule(self) -> None:
        result = deterministic_select([eligible("good", "Q?", "A")], set(), set())
        self.assertEqual(
            list(result["candidate_counts_after_rules"]),
            [
                "source_records",
                "english_rgb_records",
                "stable_id_records",
                "nonempty_question_records",
                "reference_available_records",
                "rgbn_compatible_records",
                "non_synthetic_noncontrolled_valid_records",
                "non_reserved_records",
                "not_previously_executed_records",
                "deduplicated_records",
            ],
        )
        self.assertTrue(all(value == 1 for value in result["candidate_counts_after_rules"].values()))


class RetrievalAndRequestTests(unittest.TestCase):
    def test_evidence_package_accepts_only_exact_run_seed_and_identities(self) -> None:
        result = validate_evidence_package(evidence_package())
        self.assertEqual(list(result["visible_evidence"]), ["E1", "E2", "E3", "E4", "E5"])
        self.assertEqual(result["hidden_audit"]["passage_ids"], ["p0", "p1", "p2", "p3", "p4"])

    def test_evidence_package_rejects_wrong_route_shortage_and_leakage(self) -> None:
        for mutation in (
            {"artifact_space": "rgbc"},
            {"condition_id": "CL"},
            {"retrieval_seed": 202},
            {"candidate_count": 19},
            {"gold_answer": "secret"},
        ):
            package = evidence_package()
            package.update(mutation)
            with self.subTest(mutation=mutation), self.assertRaises(EvidenceError):
                validate_evidence_package(package)

    def test_request_digest_covers_every_bound_field(self) -> None:
        base = {
            "question_id": "q",
            "run_id": "run_1",
            "seed": 101,
            "evidence_package_sha256": "a" * 64,
            "request_body_sha256": "b" * 64,
            "prompt_sha256": "c" * 64,
            "schema_sha256": "d" * 64,
            "source_binding_sha256": "e" * 64,
            "logging_record_sha256": "f" * 64,
            "budget_reservation_id": "reservation",
            "authorization_receipt_sha256": "1" * 64,
        }
        original = build_request_plan(base)["request_plan_id"]
        for key in base:
            changed = dict(base)
            changed[key] = (str(changed[key]) + "x")
            with self.subTest(key=key):
                self.assertNotEqual(build_request_plan(changed)["request_plan_id"], original)

    def test_transport_boundary_requires_all_four_bound_controls(self) -> None:
        request = {"request_plan_id": "plan", "manifest_id": "manifest", "reservation_id": "budget", "authorization_id": "auth"}
        controls = {"manifest_id": "manifest", "reservation_id": "budget", "authorization_id": "auth", "request_plan_id": "plan"}
        self.assertTrue(validate_transport_boundary(request, controls))
        for key in controls:
            changed = dict(controls)
            changed[key] = "wrong"
            with self.subTest(key=key), self.assertRaises(AuthorizationError):
                validate_transport_boundary(request, changed)

    def test_evaluator_firewalls_are_role_specific(self) -> None:
        eq = build_evaluator_input(
            "answer_equivalence",
            answer_a_raw="A",
            answer_a_normalized="a",
            answer_b_raw="B",
            answer_b_normalized="b",
        )
        self.assertEqual(
            set(eq),
            {"answer_a_raw", "answer_a_normalized", "answer_b_raw", "answer_b_normalized"},
        )
        with self.assertRaises(AuthorizationError):
            build_evaluator_input(
                "answer_equivalence",
                question="Q",
                answer_a_raw="A",
                answer_a_normalized="a",
                answer_b_raw="B",
                answer_b_normalized="b",
            )
        support = build_evaluator_input("evidence_support", question="Q", answer="A", evidence={f"E{i}": str(i) for i in range(1, 6)})
        self.assertEqual(set(support), {"question", "answer", "evidence"})
        with self.assertRaises(AuthorizationError):
            build_evaluator_input("evidence_support", question="Q", answer="A", evidence={}, gold_answer="G")

    def test_retry_only_transport_or_format_and_two_attempt_ceiling(self) -> None:
        self.assertTrue(retry_allowed("transport_failure", 1, total_attempts=3))
        self.assertTrue(retry_allowed("schema_failure", 1, total_attempts=3))
        self.assertFalse(retry_allowed("semantic_uncertain", 1, total_attempts=3))
        self.assertFalse(retry_allowed("transport_failure", 2, total_attempts=3))
        self.assertFalse(retry_allowed("transport_failure", 1, total_attempts=18))


class BudgetAndAnalysisTests(unittest.TestCase):
    def test_whole_cluster_budget_admits_decimal_and_rejects_thresholds(self) -> None:
        admitted = whole_cluster_admission(Decimal("0"), Decimal("0"), Decimal("0.50"))
        self.assertEqual(admitted["decision"], "ADMITTED")
        with self.assertRaises(BudgetError):
            whole_cluster_admission(Decimal("19.80"), Decimal("0"), Decimal("0.30"))
        with self.assertRaises(BudgetError):
            whole_cluster_admission(Decimal("0"), Decimal("0"), Decimal("1.01"))

    def test_settlement_uses_exact_decimal_provider_usage(self) -> None:
        cost = settle_cost(
            input_tokens=1000,
            cached_input_tokens=200,
            output_tokens=100,
            input_rate=Decimal("2.00"),
            cached_rate=Decimal("0.50"),
            output_rate=Decimal("8.00"),
        )
        self.assertEqual(cost, Decimal("0.0025"))

    def test_normalization_handles_articles_punctuation_numbers_and_dates(self) -> None:
        self.assertEqual(normalize_answer(" The Paris! "), "paris")
        self.assertEqual(normalize_answer("1,000"), "1000")
        self.assertEqual(normalize_answer("January 2, 2022"), "2022-01-02")

    def test_answer_classes_cover_unanimous_majority_none_and_uncertain(self) -> None:
        self.assertEqual(answer_classes(["A", "a", "A"])["majority_status"], "UNANIMOUS_3_OF_3")
        self.assertEqual(answer_classes(["A", "a", "B"])["majority_status"], "MAJORITY_2_OF_3")
        self.assertEqual(answer_classes(["A", "B", "C"])["majority_status"], "NO_MAJORITY")
        self.assertEqual(answer_classes(["A", "B", "C"], {("A", "B"): "uncertain"})["majority_status"], "UNRESOLVED_EQUIVALENCE")

    def test_overlap_uses_passage_document_and_source_identities(self) -> None:
        runs = [
            {"run_id": "run_1", "passage_ids": ["p1", "p2"], "document_ids": ["d1", "d2"], "source_ids": ["s1", "s2"]},
            {"run_id": "run_2", "passage_ids": ["p2", "p3"], "document_ids": ["d2", "d3"], "source_ids": ["s2", "s3"]},
            {"run_id": "run_3", "passage_ids": ["p2", "p4"], "document_ids": ["d2", "d4"], "source_ids": ["s2", "s4"]},
        ]
        overlap = compute_overlap(runs)
        self.assertEqual(overlap["passage"]["mean_pairwise_jaccard"], "0.3333333333333333333333333333")
        self.assertEqual(overlap["document"]["all_three_shared_count"], 1)
        self.assertEqual(overlap["source"]["all_three_shared_count"], 1)

    def test_manual_review_is_not_fabricated(self) -> None:
        route = manual_review_route(["uncertain equivalence"], human_review_occurred=False)
        self.assertTrue(route["manual_review_required"])
        self.assertEqual(route["manual_review_status"], "PENDING")
        self.assertIsNone(route["manual_review_seconds"])

    def test_single_cluster_guard_rejects_second_dispatch(self) -> None:
        guard = SingleClusterGuard()
        guard.claim("cluster-1")
        guard.claim("cluster-1")
        with self.assertRaises(AuthorizationError):
            guard.claim("cluster-2")


class RecordAndPackageTests(unittest.TestCase):
    def test_secret_scanner_rejects_keys_and_credential_shapes(self) -> None:
        with self.assertRaises(SecretError):
            assert_no_secrets({"authorization": "hidden"})
        with self.assertRaises(SecretError):
            assert_no_secrets({"message": "Bearer abcdef"})

    def test_append_only_store_rejects_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = AppendOnlyStore(Path(temp))
            store.write_json("one.json", {"a": 1})
            with self.assertRaises(FileExistsError):
                store.write_json("one.json", {"a": 2})

    def test_deterministic_zip_repeats_and_verifier_detects_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            payload = root / "payload"
            payload.mkdir()
            (payload / "a.txt").write_text("a\n", encoding="utf-8")
            (payload / "b.txt").write_text("b\n", encoding="utf-8")
            first = build_deterministic_zip(payload, root / "one.zip")
            second = build_deterministic_zip(payload, root / "two.zip")
            self.assertEqual(first["sha256"], second["sha256"])
            self.assertEqual(first["members"], ["a.txt", "b.txt"])
            self.assertTrue(verify_payload(payload, ["a.txt", "b.txt"])["pass"])
            self.assertFalse(verify_payload(payload, ["a.txt", "missing.txt"])["pass"])


if __name__ == "__main__":
    unittest.main()
