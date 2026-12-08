import copy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).parent))
import scientific


def raw(value, finish='stop'):
    return {'choices': [{'finish_reason': finish, 'message': {'content': json.dumps(value)}}]}


class ExecutionRules(unittest.TestCase):
    def test_abstention_valid_but_contradictory_answer_rejected(self):
        value = {'final_answer':'','insufficient_evidence':True,'cited_evidence_ids':[], 'brief_support_statement':'Assigned evidence cannot establish this.'}
        self.assertTrue(scientific.parse(raw(value), 'generator')['insufficient_evidence'])
        value['final_answer'] = 'a partial answer'
        with self.assertRaises(ValueError): scientific.parse(raw(value), 'generator')

    def test_incomplete_output_and_wrong_evaluator_labels_rejected(self):
        with self.assertRaises(ValueError): scientific.parse(raw({'label':'SUPPORTED','brief_reason':'ok'}, 'length'), 'evidence_support')
        with self.assertRaises(ValueError): scientific.parse(raw({'label':'SUPPORTED','brief_reason':'ok'}), 'answer_equivalence')

    def test_majority_uses_three_planned_slots_and_flags_uncertainty(self):
        result = scientific.classes({0:'ENTITY_A',1:'Entity_A'}, {})
        self.assertEqual(result['majority_status'], 'MAJORITY_2_OF_3')
        result = scientific.classes({0:'A',1:'B',2:'C'}, {'0:1':'EQUIVALENT','0:2':'DIFFERENT','1:2':'EQUIVALENT'})
        self.assertEqual(result['majority_status'], 'UNRESOLVED_EQUIVALENCE')


if __name__ == '__main__': unittest.main(verbosity=2)
