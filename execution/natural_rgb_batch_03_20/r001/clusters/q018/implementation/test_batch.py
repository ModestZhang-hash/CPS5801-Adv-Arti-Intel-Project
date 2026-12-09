import ast
import sys
import unittest
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent

class BatchTests(unittest.TestCase):
    def api(self):
        self.assertTrue((HERE/'batch.py').exists(),'batch scope adapter required')
        import batch
        return batch

    def test_batch_ordinal_boundary(self):
        b=self.api()
        self.assertEqual([b.checked_ordinal(i) for i in range(3,21)],list(range(3,21)))
        for n in [0,1,2,21,25,30]:
            with self.assertRaises(ValueError):b.checked_ordinal(n)

    def test_no_skipping_failed_or_unsealed_cluster(self):
        b=self.api()
        self.assertTrue(b.can_advance({'formal_cluster_execution_complete':True,'terminal_status':'COMPLETE_EXECUTION_MANUAL_REVIEW_REQUIRED'},True))
        self.assertFalse(b.can_advance({'formal_cluster_execution_complete':False},True))
        self.assertFalse(b.can_advance({'formal_cluster_execution_complete':True},False))

    def test_pending_not_counted_as_negative(self):
        b=self.api()
        result=b.label_counts([{'false_consensus':None},{'false_consensus':False},{'false_consensus':True}])
        self.assertEqual(result,{'positive':1,'negative':1,'unresolved':1,'determinate_denominator':2,'total':3})

    def test_checkpoints_no_automatic_extension_and_pause_priority(self):
        b=self.api()
        self.assertEqual(b.checkpoint(20,unresolved=2,defect=False)['decision'],'PAUSE_FOR_PROTOCOL_REVIEW')
        self.assertEqual(b.checkpoint(20,unresolved=0,defect=False)['decision'],'CHECKPOINT_REVIEW_REQUIRED')
        self.assertEqual(b.checkpoint(30,unresolved=2,defect=True)['decision'],'MANDATORY_STOP_AT_30')

    def test_accepted_transport_and_measurement_algorithms_unchanged(self):
        b=self.api()
        funcs=lambda path:{n.name:ast.dump(n,include_attributes=False) for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)}
        old,new=funcs(b.SECOND_IMPL/'runner.py'),funcs(HERE/'runner.py')
        for name in ['map_body','budget_plan','dispatch_saved','send_wire','validate_bridge_job','resolve_classes','correctness','evaluator_wire','catalog_check','ledger_snapshot','usage_cost']:
            self.assertEqual(old[name],new[name],name)

if __name__=='__main__':unittest.main(verbosity=2)
