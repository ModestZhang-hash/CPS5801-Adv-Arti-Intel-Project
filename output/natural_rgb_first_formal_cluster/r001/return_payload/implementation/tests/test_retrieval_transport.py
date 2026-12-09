from __future__ import annotations

import unittest

from provider_transport import ProviderBlocked, prepare_dispatch, transport_prerequisites
from retrieval_adapter import RetrievalBlocked, packages_from_top_m


def top_m() -> list[dict]:
    return [
        {
            "passage_id": f"p{i:02d}",
            "document_id": f"d{i:02d}",
            "source_id": f"s{i:02d}",
            "text": f"text {i}",
            "cosine_similarity": 1.0 - (i / 100.0),
            "retrieval_rank": i + 1,
            "passage_payload_sha256": f"{i:064x}",
        }
        for i in range(20)
    ]


class RetrievalTests(unittest.TestCase):
    def test_three_seeds_produce_three_distinct_bound_packages(self) -> None:
        packages = packages_from_top_m("rgb:en_fact:1", top_m())
        self.assertEqual([(p["run_id"], p["retrieval_seed"]) for p in packages], [("run_1", 101), ("run_2", 202), ("run_3", 303)])
        self.assertEqual(len({p["package_id"] for p in packages}), 3)
        self.assertEqual(len({p["package_record_id"] for p in packages}), 3)
        self.assertTrue(all(len(p["passages"]) == 5 for p in packages))

    def test_packages_fail_closed_on_shortage_unknown_lineage_or_duplicate(self) -> None:
        with self.assertRaises(RetrievalBlocked):
            packages_from_top_m("q", top_m()[:19])
        missing = top_m()
        del missing[0]["source_id"]
        with self.assertRaises(RetrievalBlocked):
            packages_from_top_m("q", missing)
        duplicate = top_m()
        duplicate[1]["passage_id"] = duplicate[0]["passage_id"]
        with self.assertRaises(RetrievalBlocked):
            packages_from_top_m("q", duplicate)


class TransportTests(unittest.TestCase):
    def test_transport_prerequisites_fail_before_network_without_credential(self) -> None:
        result = transport_prerequisites()
        self.assertFalse(result["credential_name_present"])
        self.assertEqual(result["network_attempt_count"], 0)
        self.assertEqual(result["provider_attempt_count"], 0)

    def test_prepare_dispatch_requires_exact_control_binding_and_official_endpoint(self) -> None:
        request = {"request_plan_id": "plan", "manifest_id": "manifest", "reservation_id": "budget", "authorization_id": "auth", "request_body": {"model": "gpt-4.1-mini-2025-04-14"}}
        controls = {"request_plan_id": "plan", "manifest_id": "manifest", "reservation_id": "budget", "authorization_id": "auth"}
        prepared = prepare_dispatch(request, controls)
        self.assertEqual(prepared["endpoint"], "POST /v1/chat/completions")
        self.assertEqual(prepared["base_url"], "https://api.openai.com/v1")
        self.assertNotIn("authorization", str(prepared).lower())
        wrong = dict(controls)
        wrong["reservation_id"] = "other"
        with self.assertRaises(ProviderBlocked):
            prepare_dispatch(request, wrong)


if __name__ == "__main__":
    unittest.main()
