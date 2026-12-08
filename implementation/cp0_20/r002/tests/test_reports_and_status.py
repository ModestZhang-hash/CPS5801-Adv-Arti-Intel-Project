import unittest

from implementation.cp0_20_reports import (
    assert_evidence_hygiene,
    build_gap_actions,
    build_status,
    render_reconciliation_report,
    terminal_status,
)
from implementation.schema_validation import validate_instance


def requirement(role, owner="UPSTREAM", status="VERIFIED_PRESENT", blocker=None):
    classification = {"VERIFIED_PRESENT": "TECHNICALLY_MATERIALIZED", "VERIFIED_MISSING": "TECHNICALLY_REQUIRED_MISSING", "AMBIGUOUS": None}[status]
    return {"artifact_evidence": [], "artifact_role": role, "blocking_effects": ["full_preflight"] if blocker else [], "blocking_reason": blocker, "derived_classification": classification, "historical_evidence": [], "lifecycle_owner": owner, "materialization_status": status, "preserved_qualifications": [], "selected_local_artifacts": []}


def registry(*requirements):
    return {"schema": "cp0_20_resolved_dependency_registry_v2", "dependencies": [{"dependency_id": "CP0-08", "governance": {"status": "GOVERNANCE_RESOLVED"}, "artifact_requirements": list(requirements), "rollup": {}}]}


class ReportsAndStatusTests(unittest.TestCase):
    def test_terminal_precedence(self):
        base = registry(requirement("artifact"))
        codes = [
            "BLOCKED_PROTECTED_UPSTREAM_MUTATION",
            "BLOCKED_UNAUTHORIZED_ACTION",
            "BLOCKED_GOVERNANCE_TECHNICAL_CONTRADICTION_REQUIRES_CHAT_REVIEW",
        ]
        for index, expected in enumerate(codes):
            events = [{"code": code} for code in reversed(codes[index:])]
            self.assertEqual(terminal_status(base, events, {}), expected)
        self.assertEqual(terminal_status(registry(requirement("artifact", status="AMBIGUOUS", blocker="conflict")), [], {}), "BLOCKED_TECHNICAL_DEPENDENCY_AMBIGUOUS")
        self.assertEqual(terminal_status(registry(requirement("artifact", status="VERIFIED_MISSING", blocker="absent")), [], {}), "BLOCKED_TRUE_TECHNICAL_DEPENDENCIES_MISSING")
        self.assertEqual(terminal_status(base, [], {}), "R002_DEPENDENCY_RECONCILIATION_PASS")

    def test_one_terminal_status(self):
        status = build_status(registry(requirement("artifact")), [], {"governance_reconciliation": "PASS"})
        self.assertEqual(set(status), {"counts", "milestones", "terminal_status"})
        schema = {"type": "object", "required": ["terminal_status"], "additionalProperties": False, "properties": {"terminal_status": {"type": "string"}}}
        self.assertTrue(validate_instance({**status, "terminal_status_2": "bad"}, schema))

    def test_role_level_markdown_rows(self):
        source = registry(requirement("one"), requirement("two"))
        report = render_reconciliation_report(source)
        self.assertEqual(sum(line.startswith("| CP0-") for line in report.splitlines()), 2)

    def test_gap_actions_complete(self):
        source = registry(requirement("missing", status="VERIFIED_MISSING", blocker="not found"), requirement("ambiguous", status="AMBIGUOUS", blocker="conflict"))
        actions = build_gap_actions(source)
        self.assertEqual([item["artifact_role"] for item in actions], ["ambiguous", "missing"])
        self.assertTrue(all(item["forbidden_shortcuts"] and item["bounded_next_task"] for item in actions))

    def test_final_evidence_hygiene(self):
        assert_evidence_hygiene(b"concrete value\n")
        for malformed in (b"$ImplementationRoot\n", b"$(Get-Date)\n", b"TODO\n", b"bad\r\n", b"nul\x00\n", b"\xff\n"):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                assert_evidence_hygiene(malformed)

