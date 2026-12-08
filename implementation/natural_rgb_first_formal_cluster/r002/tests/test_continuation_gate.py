from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import continuation_gate as gate

from continuation_gate import (
    credential_gate,
    deterministic_zip_bytes,
    inspect_r001_return,
    scan_secret_free,
)


R001_ZIP = Path(r"D:\WKU_CIS\Advanced Artificial Intelligence\output\natural_rgb_first_formal_cluster\r001\Natural_Only_RGB_First_Formal_Cluster_r001_Return_To_Chat.zip")


class InheritanceTests(unittest.TestCase):
    def test_sealed_r001_yields_exact_locked_cluster_and_three_packages(self) -> None:
        result = inspect_r001_return(
            R001_ZIP,
            "817f4de955c2f18f2ea61d30d9e2cf39fc25e58ba221203fc4f728dd0b208151",
        )
        self.assertEqual(result["cluster_id"], "nrgc-efbd68cc56b9c9698d0cb30a")
        self.assertEqual(result["question_id"], "rgb:en_refine:160")
        self.assertEqual(result["selection_digest"], "00179b74f0daab681a8c2630534e45dfecb77f8b94e9add15fad03eb0f7df7c3")
        self.assertEqual(
            [item["package_id"] for item in result["evidence_packages"]],
            [
                "pkg-rgbn-24beaeaf8a2ae84e113a49ec06f3bf02d5f73c3232fddd546779af1630170d71",
                "pkg-rgbn-4b6799872b62bf418e788798181b5102e10ceb90b461ab056eb48e48a22f1290",
                "pkg-rgbn-e38526d7f5978b62203b8341d17fd3b8b7da7cfd71c042c10e31c3ce76d365e2",
            ],
        )
        self.assertTrue(result["internal_sha256s_pass"])

    def test_r001_hash_mismatch_fails_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "r001 ZIP hash mismatch"):
            inspect_r001_return(R001_ZIP, "0" * 64)


class CredentialAndSecretTests(unittest.TestCase):
    def test_missing_credential_is_zero_attempt_hard_stop_without_value_access(self) -> None:
        result = credential_gate({})
        self.assertEqual(result["status"], "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING")
        self.assertEqual(result["provider_attempt_count"], 0)
        self.assertFalse(result["credential_name_present"])
        self.assertFalse(result["credential_value_accessed"])

    def test_present_credential_reports_only_name_presence(self) -> None:
        result = credential_gate({"OPENAI_API_KEY": "do-not-return-this-value"})
        self.assertEqual(result["status"], "READY_FOR_PROVIDER_EXECUTION")
        self.assertTrue(result["credential_name_present"])
        self.assertNotIn("do-not-return-this-value", json.dumps(result))

    def test_secret_scanner_rejects_headers_and_key_shapes(self) -> None:
        self.assertTrue(scan_secret_free({"safe": "value"}))
        with self.assertRaisesRegex(ValueError, "secret"):
            scan_secret_free({"Authorization": "Bearer hidden"})
        with self.assertRaisesRegex(ValueError, "secret"):
            scan_secret_free({"message": "sk-testcredential123"})


class PackageTests(unittest.TestCase):
    def test_blocker_records_preserve_inheritance_and_prove_zero_dispatch(self) -> None:
        inherited = {
            "cluster_id": "nrgc-efbd68cc56b9c9698d0cb30a",
            "question_id": "rgb:en_refine:160",
            "selection_digest": "00179b74f0daab681a8d0cb30a",
            "evidence_packages": [{"package_id": "p1"}, {"package_id": "p2"}, {"package_id": "p3"}],
        }
        records = gate.build_blocker_records(inherited, credential_gate({}))
        self.assertEqual(records["execution_status"]["terminal_status"], "BLOCKED_PROVIDER_CREDENTIAL_OR_BILLING")
        self.assertEqual(records["execution_status"]["provider_attempt_count"], 0)
        self.assertEqual(records["execution_status"]["question_selection_count"], 1)
        self.assertFalse(records["execution_status"]["retrieval_repeated"])
        self.assertEqual(records["call_plan"]["logical_call_count_range"], [6, 9])
        self.assertEqual(records["call_plan"]["answer_equivalence_calls"], "0_TO_3_AS_NEEDED")

    def test_zip_rebuild_is_byte_identical_sorted_and_fixed_timestamp(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "b.txt").write_text("b\n", encoding="utf-8")
            (root / "a.txt").write_text("a\n", encoding="utf-8")
            first, first_members = deterministic_zip_bytes(root)
            second, second_members = deterministic_zip_bytes(root)
        self.assertEqual(first, second)
        self.assertEqual(first_members, ["a.txt", "b.txt"])
        self.assertEqual(first_members, second_members)
        with zipfile.ZipFile(__import__("io").BytesIO(first)) as archive:
            self.assertEqual({item.date_time for item in archive.infolist()}, {(1980, 1, 1, 0, 0, 0)})
        self.assertEqual(hashlib.sha256(first).hexdigest(), hashlib.sha256(second).hexdigest())


if __name__ == "__main__":
    unittest.main()
