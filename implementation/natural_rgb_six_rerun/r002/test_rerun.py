"""Offline gates for Q7 recovery after the sealed provider failure."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rerun
import runner


class SixRerunGateTests(unittest.TestCase):
    def test_exact_scope_and_separate_namespace(self):
        self.assertEqual(rerun.ORDINALS, (7,))
        for n in rerun.ORDINALS:
            self.assertNotEqual(rerun.root(n), rerun.original_root(n))
        for n in (5, 6, 9, 16, 17, 20, 21, 24, 25, 27, 29, 30):
            with self.assertRaises(ValueError):
                rerun.checked_ordinal(n)

    def test_original_locked_inputs_are_settled_failures(self):
        for n in rerun.ORDINALS:
            q = rerun.validate_original(n)
            self.assertEqual(q['cluster_ordinal'], n)
            self.assertEqual(len([p for p in rerun.original_files(n) if p.is_file()]), 7)

    def test_production_isolation_and_v2_are_loaded(self):
        self.assertEqual(runner.adapters.CONTRACT_VERSION, 'rifc.evidence_bounded_qa.v2')
        self.assertEqual(runner.adapters.contract_binding()['contract_version'], 'rifc.evidence_bounded_qa.v2')
        self.assertIsNotNone(runner.run_generator_slots)
        self.assertIsNotNone(runner.agent_terminal_exception)
        self.assertEqual(runner.PROJECT, rerun.PROJECT)
        self.assertEqual(runner.LEDGER, rerun.LEDGER)


if __name__ == '__main__':
    unittest.main()
