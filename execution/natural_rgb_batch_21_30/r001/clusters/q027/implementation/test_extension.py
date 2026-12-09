import ast,unittest
from pathlib import Path
import batch as b
class Extension(unittest.TestCase):
    def test_only_new_ten_ordinals(self):
        for n in range(21,31):self.assertEqual(b.checked_ordinal(n),n)
        for n in [3,20,31,False]:
            with self.assertRaises(ValueError):b.checked_ordinal(n)
    def test_predecessors_include_all_prior_locked_questions(self):
        paths=b.previous_roots(21)
        self.assertEqual(len(paths),20)
        self.assertEqual(len({b.read(p/'QUESTION_RECORD_PUBLIC.json')['question_id'] for p in paths}),20)
        self.assertIn('natural_rgb_batch_03_20',str(paths[-1]))
    def test_frozen_algorithms_unchanged(self):
        def funcs(p):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(p.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)}
        old,new=funcs(b.SECOND_IMPL/'runner.py'),funcs(Path(__file__).parent/'runner.py')
        for name in ['map_body','budget_plan','dispatch_saved','send_wire','validate_bridge_job','resolve_classes','correctness','evaluator_wire','catalog_check','ledger_snapshot','usage_cost']:self.assertEqual(old[name],new[name],name)
if __name__=='__main__':unittest.main(verbosity=2)
