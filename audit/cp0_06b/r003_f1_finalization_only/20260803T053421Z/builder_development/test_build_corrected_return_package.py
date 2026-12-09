import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from build_corrected_return_package import (
    build_deterministic_zip,
    corrected_contract,
    copy_tree_byte_identical,
    rehash_protected_inventory,
    safe_relative_path,
    sidecar_text,
    validate_zip_against_tree,
    write_repair_package_controls,
)


class CorrectedReturnBuilderTests(unittest.TestCase):
    def test_sidecar_text_is_ascii_with_two_spaces_and_one_lf(self):
        value = sidecar_text("a" * 64, "archive.zip")
        self.assertEqual(value, ("a" * 64 + "  archive.zip\n").encode("ascii"))

    def test_corrected_contract_preserves_content_and_only_supersedes_counts(self):
        contract = corrected_contract()
        self.assertEqual(contract["repair_id"], "CP0-06B-R003-FINALIZATION-REPAIR-F1")
        self.assertEqual(contract["repair_scope"], "RETURN_PACKAGE_FINALIZATION_ONLY")
        self.assertEqual(contract["prior_erroneous_expected_return_files"], 165)
        self.assertEqual(contract["corrected_return_files"], 170)
        self.assertEqual(contract["prior_erroneous_expected_manifest_entries"], 161)
        self.assertEqual(contract["corrected_manifest_entries"], 166)
        self.assertEqual(contract["prior_erroneous_expected_sha256sums_entries"], 163)
        self.assertEqual(contract["corrected_sha256sums_entries"], 168)
        self.assertEqual(contract["prior_erroneous_expected_implementation_files"], 40)
        self.assertEqual(contract["corrected_implementation_files"], 45)
        self.assertEqual(contract["prior_erroneous_expected_r003_files"], 321)
        self.assertEqual(contract["preserved_actual_r003_files"], 326)
        self.assertFalse(contract["content_deletion_authorized"])
        self.assertFalse(contract["content_mutation_authorized"])
        self.assertFalse(contract["r003_mutation_authorized"])
        self.assertFalse(contract["rematerialization_authorized"])

    def test_safe_relative_path_rejects_unsafe_names(self):
        self.assertEqual(safe_relative_path("nested/file.txt"), "nested/file.txt")
        for unsafe in ("", "/absolute.txt", "../escape.txt", "a/../../escape.txt", "a\\b.txt"):
            with self.subTest(unsafe=unsafe):
                with self.assertRaises(ValueError):
                    safe_relative_path(unsafe)

    def test_copy_tree_preserves_paths_bytes_and_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            destination = root / "destination"
            (source / "nested").mkdir(parents=True)
            (source / "a.txt").write_bytes(b"alpha\n")
            (source / "nested" / "b.bin").write_bytes(bytes(range(64)))

            result = copy_tree_byte_identical(source, destination)

            self.assertEqual(result["source_file_count"], 2)
            self.assertEqual(result["destination_file_count"], 2)
            self.assertEqual(result["content_mutation_count"], 0)
            self.assertEqual(result["content_addition_count"], 0)
            self.assertEqual(result["content_removal_count"], 0)
            self.assertEqual((destination / "a.txt").read_bytes(), b"alpha\n")
            self.assertEqual((destination / "nested" / "b.bin").read_bytes(), bytes(range(64)))

    def test_deterministic_zip_has_one_root_ordinal_order_and_fixed_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            (source / "zeta").mkdir(parents=True)
            (source / "b.txt").write_bytes(b"bravo")
            (source / "zeta" / "A.txt").write_bytes(b"alpha")
            zip_paths = [root / f"build{i}.zip" for i in range(3)]

            build_results = [build_deterministic_zip(source, path, "ROOT") for path in zip_paths]
            zip_hashes = [hashlib.sha256(path.read_bytes()).hexdigest() for path in zip_paths]

            self.assertEqual(len(set(zip_hashes)), 1)
            self.assertEqual(len({result["bytes"] for result in build_results}), 1)
            with zipfile.ZipFile(zip_paths[-1]) as archive:
                infos = archive.infolist()
                names = [info.filename for info in infos]
                self.assertEqual(names, sorted(names))
                self.assertEqual(names, ["ROOT/b.txt", "ROOT/zeta/A.txt"])
                self.assertTrue(all(info.date_time == (1980, 1, 1, 0, 0, 0) for info in infos))
                self.assertTrue(all((info.external_attr >> 16) & 0xFFFF == 0o100644 for info in infos))
                self.assertTrue(all(not info.is_dir() for info in infos))
                self.assertTrue(all(info.compress_type == zipfile.ZIP_DEFLATED for info in infos))

            validation = validate_zip_against_tree(zip_paths[-1], source, "ROOT")
            self.assertEqual(validation["status"], "PASS")
            self.assertEqual(validation["member_count"], 2)
            self.assertTrue(validation["one_top_level_root"])
            self.assertTrue(validation["strict_ordinal_member_order"])
            self.assertTrue(validation["crc_validation"])
            self.assertEqual(validation["content_mismatch_count"], 0)
            self.assertEqual(validation["duplicate_member_count"], 0)
            self.assertEqual(validation["absolute_member_count"], 0)
            self.assertEqual(validation["traversal_member_count"], 0)
            self.assertEqual(validation["explicit_directory_member_count"], 0)
            self.assertEqual(validation["prohibited_cache_count"], 0)
            self.assertEqual(validation["prohibited_working_database_count"], 0)
            self.assertEqual(validation["source_corpus_copy_count"], 0)
            self.assertTrue(validation["fixed_timestamps"])
            self.assertTrue(validation["fixed_permissions"])
            self.assertTrue(validation["deflated_level_9_contract"])
            self.assertTrue(validation["no_comments_or_extra_metadata"])

    def test_repair_package_controls_close_payload_without_self_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "nested").mkdir()
            (root / "a.txt").write_bytes(b"alpha")
            (root / "nested" / "b.txt").write_bytes(b"bravo")

            result = write_repair_package_controls(root)

            self.assertEqual(result["status"], "PASS")
            manifest = __import__("json").loads((root / "REPAIR_PACKAGE_MANIFEST.json").read_text("utf-8"))
            self.assertEqual(manifest["entry_count"], 2)
            self.assertEqual([entry["path"] for entry in manifest["entries"]], ["a.txt", "nested/b.txt"])
            sums = (root / "REPAIR_SHA256SUMS.txt").read_text("ascii").splitlines()
            self.assertEqual(len(sums), 4)
            self.assertTrue((root / "REPAIR_PACKAGE_MANIFEST.json.sha256").read_bytes().endswith(b"\n"))
            self.assertTrue((root / "REPAIR_SHA256SUMS.txt.sha256").read_bytes().endswith(b"\n"))

    def test_protected_inventory_rehash_detects_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "protected.bin"
            path.write_bytes(b"frozen")
            digest = hashlib.sha256(b"frozen").hexdigest()
            pre = {
                "schema": "test",
                "groups": [
                    {
                        "label": "protected",
                        "root_path": str(Path(temp)),
                        "root_type": "explicit_file_set",
                        "file_count": 1,
                        "total_bytes": 6,
                        "inventory_sha256": "pre-aggregate-receipt",
                        "files": [
                            {
                                "absolute_path": str(path),
                                "relative_path": "protected.bin",
                                "bytes": 6,
                                "sha256": digest,
                                "last_write_time_utc": "audit-only",
                            }
                        ],
                    }
                ],
            }

            post, preservation = rehash_protected_inventory(pre)
            self.assertEqual(post["status"], "PASS")
            self.assertEqual(preservation["status"], "PASS")
            self.assertEqual(preservation["protected_files_rehashed"], 1)

            path.write_bytes(b"changed")
            post, preservation = rehash_protected_inventory(pre)
            self.assertEqual(post["status"], "FAIL")
            self.assertEqual(preservation["status"], "FAIL")
            self.assertIn("protected:identity_changed:protected.bin", preservation["failures"])


if __name__ == "__main__":
    unittest.main()
