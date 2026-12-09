import unittest

from cp0_07b.boundaries import authorize_mode


class ExecutionBoundaryTests(unittest.TestCase):
    def test_synthetic_only_needs_no_production_authorization(self):
        self.assertEqual(authorize_mode("SyntheticOnly", None), "SyntheticOnly")

    def test_production_modes_are_blocked_without_external_authorization(self):
        for mode in ("Discover", "PreflightOnly", "Execute"):
            with self.subTest(mode=mode), self.assertRaises(PermissionError):
                authorize_mode(mode, None)

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            authorize_mode("Pilot", None)


if __name__ == "__main__":
    unittest.main()
