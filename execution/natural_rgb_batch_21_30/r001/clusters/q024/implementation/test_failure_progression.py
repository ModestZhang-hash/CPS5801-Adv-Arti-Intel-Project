import unittest
import batch as b

class FailureProgression(unittest.TestCase):
    def test_authorized_sealed_failure_advances(self):
        self.assertTrue(b.can_advance({'formal_cluster_execution_complete':False,'terminal_status':'INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE','cost_settlement_complete':True},True))
    def test_unsealed_unsettled_or_unknown_failure_does_not_advance(self):
        for status,sealed in [({'terminal_status':'INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE','cost_settlement_complete':True},False),({'terminal_status':'INCOMPLETE_EMPIRICAL_CLUSTER_VALIDITY_FAILURE'},True),({'terminal_status':'OTHER','cost_settlement_complete':True},True)]:
            self.assertFalse(b.can_advance(status,sealed))
    def test_only_exhausted_schema_failure_is_similar(self):
        aa=[{'logical_call_id':'g1','attempt_no':i,'retry_reason':'schema_failure','terminal_error':None,'http_status':200,'parsed_output':None,'billing_status':'CONFIRMED_BILLED'} for i in [1,2]]
        self.assertTrue(b.similar_output_failure({'detail':'retry policy exhausted'},aa))
        for field,value in [('retry_reason','transport_failure'),('terminal_error','provider_identity_failure'),('billing_status','CONSERVATIVE_UNVERIFIED')]:
            bad=[dict(a,**{field:value}) for a in aa]
            self.assertFalse(b.similar_output_failure({'detail':'retry policy exhausted'},bad))
        self.assertFalse(b.similar_output_failure({'detail':'cost anomaly'},aa))

if __name__=='__main__':unittest.main(verbosity=2)
