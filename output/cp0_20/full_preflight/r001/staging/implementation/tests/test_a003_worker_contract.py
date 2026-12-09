import unittest

from a003_worker import validate_request


class A003WorkerContractTests(unittest.TestCase):
    def test_accepts_only_reserved_rgb_query_contract(self):
        request = validate_request({"stable_id": "rgb:en_fact:0", "query": "Super Bowl 2021 location"})
        self.assertEqual("rgb:en_fact:0", request["stable_id"])

    def test_accepts_reserved_hotpotqa_query_contract(self):
        request = validate_request({
            "stable_id": "5a70ed9f5542994082a3e3e7",
            "query": "The 1985 film Return to Oz is loosely based on which books?",
        })
        self.assertEqual("hqan", request["dataset"])

    def test_rejects_path_or_dataset_override(self):
        with self.assertRaises(ValueError):
            validate_request({"stable_id": "rgb:en_fact:0", "query": "q", "root": "C:\\other"})
        with self.assertRaises(ValueError):
            validate_request({"stable_id": "other", "query": "q"})


if __name__ == "__main__":
    unittest.main()
