import importlib.util
import sys
import unittest
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent

class SecondClusterTests(unittest.TestCase):
    def target(self):
        self.assertTrue((HERE/'second.py').exists(), 'second-question binding adapter is required')
        import second
        return second

    def test_predecessor_and_reserved_excluded_without_outcome_fields(self):
        s = self.target()
        records = [{'selected_question_id':'rgb:en_refine:160','reserved_exclusion_ids':['rgb:en_fact:0']},
                   {'selected_question_id':'rgb:en_int:999','reserved_exclusion_ids':['rgb:en_fact:999']}]
        reserved, prior = s.exclusion_sets(records)
        self.assertEqual(reserved, {'rgb:en_fact:0','rgb:en_fact:999'})
        self.assertEqual(prior, {'rgb:en_refine:160','rgb:en_int:999'})

    def test_packages_must_belong_to_new_locked_question(self):
        s = self.target()
        packages = [{'question_id':'rgb:en_int:1','run_id':f'run_{i}','retrieval_seed':seed,
                     'package_id':f'new{i}','package_record_id':f'rec{i}'} for i,seed in enumerate([101,202,303],1)]
        s.validate_package_bindings(packages, 'rgb:en_int:1', {'old'})
        with self.assertRaises(ValueError): s.validate_package_bindings(packages, 'rgb:en_refine:160', {'old'})
        with self.assertRaises(ValueError): s.validate_package_bindings(packages, 'rgb:en_int:1', {'new1'})
        packages[2]['retrieval_seed'] = 101
        with self.assertRaises(ValueError): s.validate_package_bindings(packages, 'rgb:en_int:1', {'old'})

    def test_runtime_scope_and_transport_algorithms(self):
        s = self.target()
        import ast
        old = ast.parse((s.FIRST_IMPL/'r003/resume.py').read_text())
        new = ast.parse((HERE/'runner.py').read_text())
        funcs = lambda tree: {n.name:ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, ast.FunctionDef)}
        a,b = funcs(old),funcs(new)
        for name in ['map_body','budget_plan','dispatch_saved','send_wire','validate_bridge_job',
                     'resolve_classes','correctness','evaluator_wire','catalog_check','ledger_snapshot']:
            self.assertEqual(a[name],b[name], name)
        import runner
        self.assertEqual(runner.EXEC, s.EXEC)
        self.assertEqual(runner.LEDGER, s.LEDGER)
        self.assertNotEqual(runner.EXEC, runner.OLD)
        self.assertNotIn('prepare', b)

if __name__ == '__main__': unittest.main(verbosity=2)
