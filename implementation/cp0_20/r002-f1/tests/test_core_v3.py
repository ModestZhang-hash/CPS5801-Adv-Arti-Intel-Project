import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from cp0_20_artifact_catalog_v3 import build_catalog, validate_requirement
from cp0_20_dependency_classifier_v3 import compute_status
from cp0_20_dependency_resolver_v3 import (
    resolve_bundle,
    resolve_logical_index,
    resolve_semantic_record,
    verify_sidecar,
)
from cp0_20_equivalence import canonical_bundle_identity, select_solution


class CatalogTests(unittest.TestCase):
    def test_catalog_has_40_roles_and_orthogonal_axes(self):
        catalog = build_catalog()
        self.assertEqual(40, len(catalog))
        for record in catalog:
            validate_requirement(record)
            self.assertIn(record["cardinality"], {
                "SINGLE_ARTIFACT", "COMPOSITE_SET", "DATASET_SCOPED_SET"
            })
            self.assertIn(record["representation"], {
                "FILE_BYTES", "MANIFEST_BOUND_BUNDLE", "SEMANTIC_RECORD", "LOGICAL_INDEX"
            })
            self.assertNotIn(record["requirement_disposition"], {
                "SINGLE_ARTIFACT", "COMPOSITE_SET", "DATASET_SCOPED_SET"
            })

    def test_invalid_axis_value_is_rejected(self):
        record = dict(build_catalog()[0])
        record["cardinality"] = "IMPLEMENTATION_CREATED"
        with self.assertRaisesRegex(ValueError, "cardinality"):
            validate_requirement(record)


class BundleTests(unittest.TestCase):
    def test_bundle_identity_is_path_sorted_and_machine_independent(self):
        members = [
            {"relative_path": "b.bin", "byte_count": 2, "sha256": "b" * 64},
            {"relative_path": "a.bin", "byte_count": 1, "sha256": "a" * 64},
        ]
        literal = (
            f"a.bin\t1\t{'a' * 64}\n"
            f"b.bin\t2\t{'b' * 64}\n"
        ).encode("utf-8")
        self.assertEqual(hashlib.sha256(literal).hexdigest(), canonical_bundle_identity(members))

    def test_complete_bundle_with_different_member_hashes_is_present(self):
        candidates = [
            {"relative_path": "a.bin", "byte_count": 1, "sha256": "a" * 64},
            {"relative_path": "b.bin", "byte_count": 2, "sha256": "b" * 64},
        ]
        result = resolve_bundle(["a.bin", "b.bin"], candidates)
        self.assertEqual("VERIFIED_PRESENT", result["materialization_status"])
        self.assertEqual("COMPLETE_COMPOSITE_SET", result["resolution_form"])
        self.assertEqual(2, len(result["members"]))

    def test_incomplete_bundle_is_missing(self):
        result = resolve_bundle(
            ["a.bin", "b.bin"],
            [{"relative_path": "a.bin", "byte_count": 1, "sha256": "a" * 64}],
        )
        self.assertEqual("VERIFIED_MISSING", result["materialization_status"])
        self.assertEqual(["b.bin"], result["missing_members"])

    def test_equivalent_solution_aliases_do_not_become_ambiguous(self):
        solution = {"authority_rank": 1, "canonical_solution_sha256": "a" * 64, "path": "run_a"}
        alias = {"authority_rank": 1, "canonical_solution_sha256": "a" * 64, "path": "run_b"}
        result = select_solution([solution, alias])
        self.assertEqual("VERIFIED_PRESENT", result["materialization_status"])
        self.assertEqual(["run_b"], result["equivalent_aliases"])

    def test_unequal_equal_authority_solutions_are_ambiguous(self):
        first = {"authority_rank": 1, "canonical_solution_sha256": "a" * 64, "path": "one"}
        second = {"authority_rank": 1, "canonical_solution_sha256": "b" * 64, "path": "two"}
        result = select_solution([first, second])
        self.assertEqual("AMBIGUOUS", result["materialization_status"])


class EvidenceTests(unittest.TestCase):
    def test_sidecar_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as td:
            data = Path(td) / "data.bin"
            sidecar = Path(td) / "data.bin.sha256"
            data.write_bytes(b"real")
            sidecar.write_text(f"{'0' * 64}  data.bin\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "sidecar"):
                verify_sidecar(data, sidecar)

    def test_semantic_record_has_exact_locator_and_value_hash(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "config.json"
            source.write_text(json.dumps({"canonical_payload": {"sampling_temperature": 0.1}}), encoding="utf-8")
            result = resolve_semantic_record(
                source,
                "/canonical_payload/sampling_temperature",
                package_identity="p" * 64,
            )
            self.assertEqual("VERIFIED_PRESENT", result["materialization_status"])
            self.assertEqual(0.1, result["canonical_value"])
            self.assertEqual(
                hashlib.sha256(b"0.1").hexdigest(),
                result["canonical_value_sha256"],
            )

    def test_logical_index_uses_matrix_without_duplicate_index_file(self):
        manifest = {
            "status": "PASS",
            "index_identity_sha256": "1" * 64,
            "canonical_identity_payload": {
                "index_type": "PROJECT_EXACT_FLAT_NORMALIZED_DENSE_V1",
                "embedding_matrix_sha256": "2" * 64,
                "row_map_sha256": "3" * 64,
                "embedding_configuration_id": "4" * 64,
                "exact_search_implementation_sha256": "5" * 64,
                "metric": "cosine_similarity",
                "dimension": 768,
                "passage_count": 10,
            },
        }
        result = resolve_logical_index(manifest, "2" * 64, "3" * 64)
        self.assertEqual("VERIFIED_PRESENT", result["materialization_status"])
        self.assertEqual("ACCEPTED_LOGICAL_INDEX", result["resolution_form"])


class StatusTests(unittest.TestCase):
    def test_materialization_pending_blocks_readiness_but_not_repair(self):
        status = compute_status([
            {"materialization_status": "MATERIALIZATION_PENDING", "blocking_for_full_preflight": True}
        ], repair_gates_pass=True)
        self.assertEqual("PASS", status["repair_status"])
        self.assertEqual("PASS_WITH_GAPS", status["reconciliation_status"])
        self.assertEqual("BLOCKED_MATERIALIZATION_PENDING", status["readiness_status"])
        self.assertEqual(
            "R002_F1_RESOLVER_REPAIR_PASS_RECONCILIATION_PASS_WITH_GAPS",
            status["terminal_status"],
        )


if __name__ == "__main__":
    unittest.main()
