import unittest

from implementation.cp0_20_governance_bridge import build_governing_register


AUTHORITY = {"path": "authority.md", "sha256": "c9879caac6742acf004a7a48858d9587777b90ac615c802cd202ac9d5f6441dc"}
DESIGN = {"path": "design.md", "sha256": "c7fd61c31abf74e0eb4561d76c0235c8cc6374118b4e20e0303642d87f07d66d"}


class GovernanceBridgeTests(unittest.TestCase):
    def setUp(self):
        self.register = build_governing_register(AUTHORITY, DESIGN)
        self.decisions = {item["dependency_id"]: item for item in self.register["decisions"]}

    def test_cp0_04_through_19_exact_coverage(self):
        self.assertEqual(list(self.decisions), [f"CP0-{number:02d}" for number in range(4, 20)])
        self.assertTrue(all(item["governance_status"] == "GOVERNANCE_RESOLVED" for item in self.decisions.values()))
        self.assertTrue(all(item["source_sha256"] == [AUTHORITY["sha256"], DESIGN["sha256"]] for item in self.decisions.values()))

    def test_cp0_06_qualifications_preserved(self):
        self.assertEqual(self.decisions["CP0-06"]["preserved_qualifications"], ["FROZEN_WITH_PRESERVED_HISTORICAL_EXECUTION_QUALIFICATIONS", "DO_NOT_SILENTLY_ERASE_BLOCKED_OR_FINALIZATION_QUALIFICATIONS"])
        self.assertEqual(self.decisions["CP0-06"]["semantics"]["accepted_lineage"], ["Revision 3/A2", "r003", "r003-f1"])

    def test_cp0_14_exact_semantics(self):
        semantics = self.decisions["CP0-14"]["semantics"]
        self.assertEqual(semantics, {"api": "POST /v1/chat/completions", "application_response_cache": "prohibited", "conversation_state": "prohibited", "max_completion_tokens": 200, "model": "gpt-4.1-mini-2025-04-14", "n": 1, "provider": "OpenAI", "runtime": "CPython 3.13.14 / Windows x64 / project-local .venv", "sdk": "openai==2.48.0", "store": False, "stream": False, "temperature": 0.2, "tools": "prohibited", "top_p": 1.0})

    def test_cp0_15_exact_seeds(self):
        semantics = self.decisions["CP0-15"]["semantics"]
        self.assertEqual(semantics["development_seeds"], [101, 202, 303])
        self.assertEqual(semantics["confirmation_seeds"], [1101, 1202, 1303])
        self.assertFalse(self.decisions["CP0-12"]["historical_approval_file_required"])
        self.assertFalse(self.decisions["CP0-17"]["historical_approval_file_required"])

