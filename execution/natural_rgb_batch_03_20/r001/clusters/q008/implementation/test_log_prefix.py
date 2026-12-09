import hashlib
import tempfile
import unittest
from pathlib import Path
import batch
class LogPrefixTests(unittest.TestCase):
    def test_append_only_state_log_preserves_original_prefix(self):
        self.assertTrue(hasattr(batch,'verify_prepared_file'),'append-only prepared log verification required')
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            p=Path(tmp)/'CLUSTER_STATE_TRANSITIONS.jsonL'
            before=b'{"state":"LOCKED"}\n';p.write_bytes(before+b'{"state":"COMPLETE"}\n')
            batch.verify_prepared_file(p,hashlib.sha256(before).hexdigest())
            p.write_bytes(b'{"state":"CHANGED"}\n'+b'{"state":"COMPLETE"}\n')
            with self.assertRaises(ValueError):batch.verify_prepared_file(p,hashlib.sha256(before).hexdigest())
    def test_immutable_input_never_accepts_appended_bytes(self):
        self.assertTrue(hasattr(batch,'verify_prepared_file'),'immutable verification required')
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            p=Path(tmp)/'SELECTION_MANIFEST.json';p.write_bytes(b'{}\nextra')
            with self.assertRaises(ValueError):batch.verify_prepared_file(p,hashlib.sha256(b'{}\n').hexdigest())
if __name__=='__main__':unittest.main(verbosity=2)
