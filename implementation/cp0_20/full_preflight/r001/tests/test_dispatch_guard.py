import unittest

from dispatch_guard import DispatchDenied, DispatchGuard


class DispatchGuardTests(unittest.TestCase):
    def test_preflight_denies_before_callback(self):
        called = []
        guard = DispatchGuard("PreflightOnly")
        with self.assertRaises(DispatchDenied):
            guard.dispatch(lambda: called.append(True))
        self.assertEqual([], called)
        self.assertEqual(0, guard.api_calls)

    def test_future_mode_requires_separate_active_authority(self):
        guard = DispatchGuard("CoreSmokeExecute")
        with self.assertRaises(DispatchDenied):
            guard.dispatch(lambda: None, authorization_token="CP0-20-FULL-PREFLIGHT-ONLY-R001-AUTHORIZED")
        self.assertEqual(0, guard.api_calls)

    def test_unknown_mode_fails_closed(self):
        with self.assertRaises(ValueError):
            DispatchGuard("UnknownMode")


if __name__ == "__main__":
    unittest.main()
