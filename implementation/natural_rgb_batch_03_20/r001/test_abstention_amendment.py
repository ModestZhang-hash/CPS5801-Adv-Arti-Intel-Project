import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent


def raw_generator_output(value):
    return {
        "id": "fixture-response",
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"content": json.dumps(value)},
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.001},
    }


class AbstentionContractV2Tests(unittest.TestCase):
    def contract(self):
        import abstention_contract_v2

        return abstention_contract_v2

    def parse(self, value):
        return self.contract().parse_generator_response(raw_generator_output(value))["parsed_output"]

    def test_valid_abstention_accepts_optional_assigned_evidence_citations(self):
        cited = {
            "final_answer": "",
            "cited_evidence_ids": ["E2", "E4", "E5"],
            "brief_support_statement": "The evidence lists nominees but does not identify the 2021 winner.",
            "insufficient_evidence": True,
        }
        uncited = {
            "final_answer": "",
            "cited_evidence_ids": [],
            "brief_support_statement": "No assigned evidence addresses the requested fact.",
            "insufficient_evidence": True,
        }

        self.assertEqual(self.parse(cited), cited)
        self.assertEqual(self.parse(uncited), uncited)

    def test_abstention_rejects_answer_blank_explanation_or_invalid_citations(self):
        valid = {
            "final_answer": "",
            "cited_evidence_ids": ["E2"],
            "brief_support_statement": "E2 identifies nominees but not the winner.",
            "insufficient_evidence": True,
        }
        mutations = {
            "nonempty answer": {**valid, "final_answer": "A nominee"},
            "blank explanation": {**valid, "brief_support_statement": "  "},
            "duplicate citation": {**valid, "cited_evidence_ids": ["E2", "E2"]},
            "unassigned citation": {**valid, "cited_evidence_ids": ["E6"]},
        }

        for name, value in mutations.items():
            with self.subTest(name=name), self.assertRaises(self.contract().AdapterError):
                self.parse(value)

    def test_substantive_answer_semantics_remain_unchanged(self):
        answer = {
            "final_answer": "Paris",
            "cited_evidence_ids": ["E1"],
            "brief_support_statement": "E1 identifies Paris.",
            "insufficient_evidence": False,
        }
        self.assertEqual(self.parse(answer), answer)
        with self.assertRaises(self.contract().AdapterError):
            self.parse({**answer, "final_answer": "   "})

    def test_built_generator_request_is_bound_to_version_two_artifacts(self):
        contract = self.contract()
        evidence = {f"E{i}": f"evidence {i}" for i in range(1, 6)}
        body = contract.build_generator_body("run_1", 101, "Who won?", evidence)
        binding = contract.contract_binding()

        self.assertEqual(binding["contract_version"], "rifc.evidence_bounded_qa.v2")
        self.assertEqual(binding["prompt_artifact_id"], "cp0_13_generator_prompt_v2")
        self.assertEqual(binding["schema_artifact_id"], "cp0_13_generator_output_schema_v2")
        self.assertEqual(body["response_format"]["json_schema"]["name"], "rifc_evidence_bounded_qa_v2")
        self.assertIn("may cite assigned evidence", body["messages"][0]["content"])
        self.assertEqual(hashlib.sha256(contract.PROMPT_PATH.read_bytes()).hexdigest(), binding["prompt_sha256"])
        self.assertEqual(hashlib.sha256(contract.SCHEMA_PATH.read_bytes()).hexdigest(), binding["schema_sha256"])

    def test_contract_binding_record_is_complete_and_prospective(self):
        contract = self.contract()
        record = json.loads(contract.AMENDMENT_PATH.read_text(encoding="utf-8"))
        binding = contract.contract_binding()

        self.assertEqual(record["amendment_id"], "rifc_abstention_contract_amendment_v2")
        self.assertEqual(record["effective_mode"], "prospective_only")
        self.assertTrue(record["historical_records_immutable"])
        self.assertEqual(record["scientific_output_taxonomy"], [
            "VALID_ANSWER", "VALID_ABSTENTION", "REJECTED_OUTPUT", "NEVER_EXECUTED"
        ])
        self.assertEqual(binding["amendment_id"], record["amendment_id"])
        self.assertEqual(binding["amendment_sha256"], hashlib.sha256(contract.AMENDMENT_PATH.read_bytes()).hexdigest())

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "ABSTENTION_CONTRACT_BINDING.json"
            contract.write_contract_binding(target)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), binding)

    def test_version_one_artifacts_remain_byte_identical(self):
        contract = self.contract()
        self.assertEqual(
            hashlib.sha256(contract.V1_PROMPT_PATH.read_bytes()).hexdigest(),
            "cc95ea29f34a131720fe150da78e9349c049cbb7262568d33585b2ce6d72ce4b",
        )
        self.assertEqual(
            hashlib.sha256(contract.V1_SCHEMA_PATH.read_bytes()).hexdigest(),
            "e705d26f68056fb6a4c011374de958f53e156ee2350d4bc46bb0af050898964f",
        )

    def test_batch_and_runner_are_wired_to_version_two_contract(self):
        import batch
        import runner

        self.assertEqual(batch.adapters.CONTRACT_VERSION, "rifc.evidence_bounded_qa.v2")
        self.assertEqual(runner.adapters.CONTRACT_VERSION, "rifc.evidence_bounded_qa.v2")
        cited_abstention = {
            "final_answer": "",
            "cited_evidence_ids": ["E2", "E4"],
            "brief_support_statement": "The assigned evidence identifies nominees but not the winner.",
            "insufficient_evidence": True,
        }
        self.assertEqual(
            runner.parse_output(raw_generator_output(cited_abstention), "generator"),
            cited_abstention,
        )

    def test_generator_output_record_carries_versioned_contract_binding(self):
        import runner

        parsed = {
            "final_answer": "",
            "cited_evidence_ids": ["E3"],
            "brief_support_statement": "E3 does not state the requested result.",
            "insufficient_evidence": True,
        }
        record = runner.generator_output_record(
            "generator_run_1", "generator_run_1_attempt_1", parsed
        )
        binding = self.contract().contract_binding()

        self.assertEqual(record["logical_call_id"], "generator_run_1")
        self.assertEqual(record["attempt_id"], "generator_run_1_attempt_1")
        self.assertEqual(record["parsed_output"], parsed)
        self.assertEqual(record["abstention_contract_version"], binding["contract_version"])
        self.assertEqual(record["abstention_prompt_sha256"], binding["prompt_sha256"])
        self.assertEqual(record["abstention_schema_sha256"], binding["schema_sha256"])


if __name__ == "__main__":
    unittest.main()
