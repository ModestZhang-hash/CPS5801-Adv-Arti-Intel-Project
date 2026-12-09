from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "natural_rgb_profile.json"


def load_profile() -> dict:
    if not PROFILE_PATH.is_file():
        raise AssertionError(f"profile is absent: {PROFILE_PATH}")
    return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))


class NaturalRgbProfileTests(unittest.TestCase):
    def test_profile_exists_and_limits_scope_to_natural_rgb_measurement(self) -> None:
        profile = load_profile()
        self.assertEqual(profile["profile_id"], "natural_rgb_measurement_pre_pilot_v1")
        self.assertEqual(profile["dataset"], "RGB")
        self.assertEqual(profile["artifact_space"], "rgbn")
        self.assertEqual(profile["condition_id"], "N")
        self.assertEqual(profile["study_type"], "measurement")
        self.assertEqual(profile["execution_semantics"], "homogeneous_repeated_rag_runs")
        self.assertEqual(profile["record_class"], "NON_EMPIRICAL_TEST_ONLY")
        self.assertFalse(profile["question_selection_authorized"])
        self.assertFalse(profile["empirical_execution_authorized"])
        self.assertFalse(profile["provider_dispatch_authorized"])

    def test_profile_freezes_three_distinct_run_slots_and_retrieval(self) -> None:
        profile = load_profile()
        self.assertEqual(
            profile["run_slots"],
            [
                {"run_id": "run_1", "retrieval_seed": 101},
                {"run_id": "run_2", "retrieval_seed": 202},
                {"run_id": "run_3", "retrieval_seed": 303},
            ],
        )
        self.assertEqual(profile["run_count"], 3)
        self.assertEqual(
            profile["retrieval"],
            {
                "M": 20,
                "k": 5,
                "sampling": "seeded_softmax_utility_without_replacement",
                "temperature": 0.1,
                "larger_utility_is_better": True,
                "tie_break": "score_descending_then_passage_id_ascending",
                "candidate_shortage": "HARD_STOP",
            },
        )

    def test_profile_binds_frozen_generator_evaluators_logging_and_budget(self) -> None:
        profile = load_profile()
        self.assertEqual(profile["generator"]["model"], "gpt-4.1-mini-2025-04-14")
        self.assertEqual(profile["generator"]["endpoint"], "POST /v1/chat/completions")
        self.assertEqual(
            profile["generator"]["decoding"],
            {
                "temperature": 0.2,
                "top_p": 1.0,
                "max_completion_tokens": 200,
                "n": 1,
                "frequency_penalty": 0.0,
                "presence_penalty": 0.0,
                "tools": False,
                "conversation_state": False,
                "store": False,
                "stream": False,
            },
        )
        self.assertEqual(profile["active_evaluators"], ["answer_equivalence", "evidence_support"])
        self.assertEqual(profile["inactive_evaluators"], ["contradiction"])
        self.assertEqual(profile["evaluator"]["model"], "gpt-4.1-2025-04-14")
        self.assertEqual(profile["logging"]["api_attempt_count"], 0)
        self.assertEqual(profile["logging"]["actual_cost_usd"], "0")
        self.assertEqual(profile["budget"]["soft_warning_usd"], "10.00")
        self.assertEqual(profile["budget"]["hard_ceiling_usd"], "20.00")
        self.assertEqual(profile["budget"]["cluster_anomaly_usd"], "1.00")

    def test_profile_binds_exact_source_identities(self) -> None:
        identities = load_profile()["frozen_identities"]
        self.assertEqual(identities["embedding_model"], "Alibaba-NLP/gte-modernbert-base")
        self.assertEqual(
            identities["embedding_revision"],
            "e7f32e3c00f91d699e8c43b53106206bcc72bb22",
        )
        self.assertEqual(identities["embedding_dimension"], 768)
        self.assertEqual(
            identities["retrieval_configuration_id"],
            "662dd1d9b213b6861fd97e4cdd364abe4348f61322a2ad1d1ef77a16ec432bf2",
        )
        self.assertEqual(
            identities["generator_prompt_sha256"],
            "cc95ea29f34a131720fe150da78e9349c049cbb7262568d33585b2ce6d72ce4b",
        )
        self.assertEqual(
            identities["generator_schema_sha256"],
            "e705d26f68056fb6a4c011374de958f53e156ee2350d4bc46bb0af050898964f",
        )

    def test_profile_explicitly_deactivates_every_out_of_scope_route(self) -> None:
        profile = load_profile()
        self.assertEqual(profile["inactive_datasets"], ["HotpotQA"])
        self.assertEqual(profile["inactive_conditions"], ["RGB_Controlled", "CL", "CH", "PL", "PH"])
        self.assertEqual(
            profile["inactive_study_paths"],
            [
                "matched_intervention",
                "retrieval_attribution",
                "confirmed_retrieval_induction",
                "detector_training",
                "old_mixed_core_smoke",
                "baseline_experiments",
            ],
        )
        self.assertEqual(profile["prohibitions"]["question_manifest"], True)
        self.assertEqual(profile["prohibitions"]["network_access"], True)
        self.assertEqual(profile["prohibitions"]["api_key_access"], True)
        self.assertEqual(profile["prohibitions"]["formal_cluster_execution"], True)

    def test_profile_contains_the_complete_gate_disposition_registry(self) -> None:
        dispositions = load_profile()["gate_dispositions"]
        expected = {
            "S00-001": "REBIND_REQUIRED", "S00-002": "RETAIN_REQUIRED", "S00-003": "REBIND_REQUIRED",
            "S01-001": "REBIND_REQUIRED", "S01-002": "REBIND_REQUIRED", "S01-003": "REBIND_REQUIRED", "S01-004": "REBIND_REQUIRED",
            "S02-001": "RETAIN_REQUIRED", "S02-002": "RETAIN_REQUIRED", "S02-003": "RETAIN_REQUIRED", "S02-004": "RETAIN_REQUIRED", "S02-005": "RETAIN_REQUIRED",
            "S03-001": "NOT_APPLICABLE", "S03-002": "NOT_APPLICABLE", "S03-003": "NOT_APPLICABLE", "S03-004": "NOT_APPLICABLE", "S03-005": "REBIND_REQUIRED",
            "S04-N01": "RETAIN_REQUIRED", "S04-N02": "RETAIN_REQUIRED", "S04-N03": "RETAIN_REQUIRED", "S04-N04": "RETAIN_REQUIRED", "S04-N05": "RETAIN_REQUIRED", "S04-N06": "RETAIN_REQUIRED", "S04-N07": "RETAIN_REQUIRED", "S04-N08": "RETAIN_REQUIRED",
            "S05-001": "REBIND_REQUIRED", "S05-002": "NOT_APPLICABLE", "S05-003": "OPTIONAL_NON_EMPIRICAL",
            "S06-001": "REBIND_REQUIRED",
            "S07-001": "REBIND_REQUIRED", "S07-002": "REBIND_REQUIRED", "S07-003": "NOT_APPLICABLE", "S07-004": "RETAIN_REQUIRED",
            "S08-001": "RETAIN_REQUIRED", "S08-002": "REBIND_REQUIRED", "S08-003": "RETAIN_REQUIRED",
            "S09-001": "REBIND_REQUIRED",
        }
        self.assertEqual(dispositions, expected)


if __name__ == "__main__":
    unittest.main()
