import unittest
import importlib
import os
import json
import tempfile
from pathlib import Path

try:
    import failed_rerun
except ModuleNotFoundError:
    failed_rerun = None


class FailedRerunTests(unittest.TestCase):
    def test_authorized_scope_contains_only_final_failures(self):
        self.assertIsNotNone(failed_rerun, "failed_rerun module is not implemented")
        self.assertEqual(
            failed_rerun.FAILED_ORDINALS,
            (6, 7, 9, 16, 17, 24, 25, 27, 29),
        )

    def test_original_cluster_path_uses_the_correct_frozen_batch(self):
        self.assertTrue(
            hasattr(failed_rerun, "original_cluster_dir"),
            "original_cluster_dir is not implemented",
        )
        project = Path("D:/project")
        self.assertEqual(
            failed_rerun.original_cluster_dir(project, 6),
            project / "execution/natural_rgb_batch_03_20/r001/clusters/q006",
        )
        self.assertEqual(
            failed_rerun.original_cluster_dir(project, 24),
            project / "execution/natural_rgb_batch_21_30/r001/clusters/q024",
        )
        with self.assertRaises(ValueError):
            failed_rerun.original_cluster_dir(project, 10)

    def test_rerun_question_keeps_question_but_creates_new_cluster_identity(self):
        self.assertTrue(
            hasattr(failed_rerun, "build_rerun_question"),
            "build_rerun_question is not implemented",
        )
        original = {
            "question_cluster_id": "nrgc-original",
            "question_id": "rgb:en_fact:63",
            "question_text": "What movie won the Oscar for Best Animated Film in 2021?",
            "cluster_ordinal": 6,
        }
        rerun = failed_rerun.build_rerun_question(original, "r001")
        self.assertEqual(rerun["question_id"], original["question_id"])
        self.assertEqual(rerun["question_text"], original["question_text"])
        self.assertEqual(rerun["cluster_ordinal"], 6)
        self.assertNotEqual(rerun["question_cluster_id"], original["question_cluster_id"])
        self.assertEqual(rerun["rerun_of_cluster_id"], "nrgc-original")
        self.assertEqual(rerun["rerun_revision"], "r001")
        self.assertTrue(rerun["selection_reused"])
        self.assertTrue(rerun["retrieval_reused"])

    def test_rerun_records_rebind_question_reference_and_manifest(self):
        self.assertTrue(
            hasattr(failed_rerun, "build_rerun_records"),
            "build_rerun_records is not implemented",
        )
        question = {
            "question_cluster_id": "nrgc-original",
            "question_id": "rgb:en_fact:63",
            "question_text": "Question text",
            "cluster_ordinal": 6,
        }
        reference = {
            "question_cluster_id": "nrgc-original",
            "question_id": "rgb:en_fact:63",
            "gold_reference": ["Answer"],
            "gold_reference_sha256": "gold-hash",
        }
        manifest = {
            "selected_question_id": "rgb:en_fact:63",
            "selection_locked": True,
            "question_record_hash": "old-question-hash",
            "separate_gold_reference_hash": "old-reference-hash",
        }
        records = failed_rerun.build_rerun_records(
            question, reference, manifest, "r001", "batch-auth-id"
        )
        new_id = records["question"]["question_cluster_id"]
        self.assertEqual(records["reference"]["question_cluster_id"], new_id)
        self.assertEqual(records["manifest"]["selected_question_id"], question["question_id"])
        self.assertNotEqual(records["manifest"]["question_record_hash"], "old-question-hash")
        self.assertNotEqual(
            records["manifest"]["separate_gold_reference_hash"],
            "old-reference-hash",
        )
        self.assertEqual(records["authorization"]["batch_authorization_id"], "batch-auth-id")
        self.assertEqual(records["rerun_manifest"]["original_cluster_id"], "nrgc-original")

    def test_runner_targets_the_isolated_rerun_namespace(self):
        os.environ["NRGB_CLUSTER_ORDINAL"] = "6"
        try:
            runner = importlib.import_module("runner")
        except ModuleNotFoundError:
            runner = None
        self.assertIsNotNone(runner, "runner module is not implemented")
        self.assertEqual(
            runner.EXEC,
            runner.PROJECT / "execution/natural_rgb_failed_rerun/r001/clusters/q006",
        )
        self.assertEqual(
            runner.OUT,
            runner.PROJECT / "output/natural_rgb_failed_rerun/r001/clusters/q006",
        )

    def test_original_target_must_be_a_terminal_execution_failure(self):
        self.assertTrue(
            hasattr(failed_rerun, "validate_original_failure"),
            "validate_original_failure is not implemented",
        )
        status = failed_rerun.validate_original_failure(failed_rerun.PROJECT, 6)
        self.assertFalse(status["formal_cluster_execution_complete"])
        self.assertEqual(status["question_id"], "rgb:en_fact:63")

    def test_retry_envelope_allows_three_attempts_per_logical_call(self):
        os.environ["NRGB_CLUSTER_ORDINAL"] = "6"
        runner = importlib.import_module("runner")
        wire = {"model": "test/model", "messages": [], "max_tokens": 200}
        plan = runner.budget_plan([wire] * 3, [wire] * 3, [wire] * 3)
        self.assertEqual(plan["attempt_limit"], 27)
        self.assertTrue(all(call["attempt_limit"] == 3 for call in plan["calls"]))
        self.assertEqual(list(runner.attempt_numbers()), [1, 2, 3])

    def test_static_rerun_preparation_reuses_locked_inputs(self):
        self.assertTrue(
            hasattr(failed_rerun, "prepare_static_rerun"),
            "prepare_static_rerun is not implemented",
        )
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            original = failed_rerun.original_cluster_dir(project, 6)
            (original / "restricted").mkdir(parents=True)
            (original / "evidence_packages").mkdir()
            question = {
                "question_cluster_id": "nrgc-original",
                "question_id": "rgb:en_fact:63",
                "question_text": "Question text",
                "cluster_ordinal": 6,
            }
            reference = {
                "question_cluster_id": "nrgc-original",
                "question_id": "rgb:en_fact:63",
                "gold_reference": "Answer",
            }
            reference["gold_reference_sha256"] = failed_rerun.canonical_sha256(
                reference["gold_reference"]
            )
            manifest = {
                "selected_question_id": "rgb:en_fact:63",
                "selection_locked": True,
            }
            status = {
                "terminal_status": "INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE",
                "formal_cluster_execution_complete": False,
                "cost_settlement_complete": True,
                "question_id": "rgb:en_fact:63",
            }
            for path, value in [
                (original / "QUESTION_RECORD_PUBLIC.json", question),
                (original / "restricted" / "REFERENCE_RECORD.json", reference),
                (original / "SELECTION_MANIFEST.json", manifest),
                (original / "EXECUTION_STATUS.json", status),
            ]:
                path.write_text(json.dumps(value), encoding="utf-8")
            original_packages = []
            for index in range(1, 4):
                package = {
                    "question_id": "rgb:en_fact:63",
                    "run_id": f"run_{index}",
                    "retrieval_seed": index * 101,
                    "package_id": f"package-{index}",
                }
                data = json.dumps(package, sort_keys=True).encode("utf-8")
                (original / "evidence_packages" / f"run_{index}.json").write_bytes(data)
                original_packages.append(data)

            target = failed_rerun.prepare_static_rerun(
                project, 6, "r001", "owner-authorized-single-question-rerun"
            )

            prepared_question = json.loads(
                (target / "QUESTION_RECORD_PUBLIC.json").read_text(encoding="utf-8")
            )
            self.assertEqual(prepared_question["question_id"], "rgb:en_fact:63")
            self.assertNotEqual(
                prepared_question["question_cluster_id"], "nrgc-original"
            )
            self.assertEqual(
                [
                    (target / "evidence_packages" / f"run_{index}.json").read_bytes()
                    for index in range(1, 4)
                ],
                original_packages,
            )
            self.assertEqual(
                json.loads((target / "RERUN_MANIFEST.json").read_text())["ordinal"],
                6,
            )
            binding = failed_rerun.validate_execution_binding(6, project)
            self.assertEqual(binding[0]["question_id"], "rgb:en_fact:63")
            self.assertEqual(len(binding[1]), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
