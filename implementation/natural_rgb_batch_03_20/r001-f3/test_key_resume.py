import unittest
import batch as b

class KeyResume(unittest.TestCase):
    def test_only_preserved_q016_external_failure_exception(self):
        failure={'detail':'non_retryable_provider_error'}
        self.assertTrue(b.retained_q016_failure(16,failure,'04cd538f11c8c3b63faba20dea48d2573416a142b293712936f79783df89158b'))
        self.assertFalse(b.retained_q016_failure(17,failure,'04cd538f11c8c3b63faba20dea48d2573416a142b293712936f79783df89158b'))
        self.assertFalse(b.retained_q016_failure(16,failure,'tampered'))

if __name__=='__main__':unittest.main(verbosity=2)
