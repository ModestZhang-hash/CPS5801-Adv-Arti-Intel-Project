import unittest

from implementation.cp0_20_preflight_guard import (
    AUTHORIZATION_TOKEN,
    GuardBlocked,
    GuardPolicy,
    assert_base_mode_allowed,
    assert_dispatch_denied,
    assert_operation_denied,
)


class GuardTests(unittest.TestCase):
    def test_exact_base_authority_required(self):
        with self.assertRaises(GuardBlocked) as caught:
            assert_base_mode_allowed(GuardPolicy("wrong", False))
        self.assertEqual(caught.exception.code, "BLOCKED_FORMAL_EXECUTION_AUTHORITY_INVALID")

    def test_optional_full_preflight_false_required(self):
        with self.assertRaises(GuardBlocked) as caught:
            assert_base_mode_allowed(GuardPolicy(AUTHORIZATION_TOKEN, True))
        self.assertEqual(caught.exception.code, "BLOCKED_FORMAL_EXECUTION_AUTHORITY_INVALID")

    def test_dispatch_probe_never_called(self):
        calls = []
        with self.assertRaises(GuardBlocked):
            assert_dispatch_denied(lambda: calls.append("called"))
        self.assertEqual(calls, [])

    def test_network_attempt_blocked(self):
        with self.assertRaises(GuardBlocked) as caught:
            assert_operation_denied("network")
        self.assertEqual(caught.exception.code, "BLOCKED_UNAUTHORIZED_ACTION")

    def test_confirmatory_access_blocked(self):
        with self.assertRaises(GuardBlocked) as caught:
            assert_operation_denied("confirmatory_access")
        self.assertEqual(caught.exception.code, "BLOCKED_UNAUTHORIZED_ACTION")

    def test_seed_5801_blocked(self):
        with self.assertRaises(GuardBlocked) as caught:
            assert_operation_denied("seed_5801")
        self.assertEqual(caught.exception.code, "BLOCKED_UNAUTHORIZED_ACTION")

    def test_r001_mutation_blocked(self):
        with self.assertRaises(GuardBlocked) as caught:
            assert_operation_denied("r001_mutation")
        self.assertEqual(caught.exception.code, "BLOCKED_PROTECTED_UPSTREAM_MUTATION")

