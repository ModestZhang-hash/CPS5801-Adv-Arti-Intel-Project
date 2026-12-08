import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).parent))
import finalize


class FinalReferenceGate(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.rows = [{'question_cluster_id': str(i), 'stratum': 'U' if i < 21 else 'H',
                      'decision': 'VERIFIED', 'source_examined': True, 'reviewer': 'Codex trusted unblinded research controller',
                      'review_completed_utc': self.now.isoformat(), 'source_bindings': [{'path': 'test', 'sha256': 'synthetic'}]}
                     for i in range(41)]

    def test_full_cohort_verified_within_window(self):
        finalize.validate_rechecks(self.rows, self.now + timedelta(hours=1))

    def test_any_invalid_u_stops_batch(self):
        self.rows[0]['decision'] = 'INVALIDATED'
        with self.assertRaisesRegex(ValueError, 'U.*stop'):
            finalize.validate_rechecks(self.rows, self.now + timedelta(hours=1))

    def test_stale_future_duplicate_or_incomplete_review_blocks(self):
        for kind in ('stale', 'future', 'duplicate', 'missing_source', 'unreviewed'):
            rows = copy.deepcopy(self.rows)
            if kind == 'stale': rows[0]['review_completed_utc'] = (self.now - timedelta(hours=25)).isoformat()
            elif kind == 'future': rows[0]['review_completed_utc'] = (self.now + timedelta(hours=3)).isoformat()
            elif kind == 'duplicate': rows[0]['question_cluster_id'] = rows[1]['question_cluster_id']
            elif kind == 'missing_source': rows[0]['source_bindings'] = []
            else: rows[0]['source_examined'] = False
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                finalize.validate_rechecks(rows, self.now + timedelta(hours=1))


if __name__ == '__main__': unittest.main(verbosity=2)
