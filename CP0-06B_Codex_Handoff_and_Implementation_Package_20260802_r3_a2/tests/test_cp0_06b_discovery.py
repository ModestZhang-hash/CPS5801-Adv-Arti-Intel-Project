from __future__ import annotations

import copy
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from cp0_06b_discovery import (  # noqa: E402
    CandidateRejected,
    build_resolved_registry,
    normalized_windows_path,
    validate_candidate,
    validate_registry_contract,
    windows_path_sort_key,
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        encoding="utf-8",
        newline="\n",
    )


def write_sidecar(path: Path) -> Path:
    sidecar = path.parent / f"{path.name}.sha256"
    sidecar.write_text(f"{digest(path)}  {path.name}\n", encoding="ascii", newline="\n")
    return sidecar


def mutate_same_length(path: Path) -> None:
    data = bytearray(path.read_bytes())
    if not data:
        raise AssertionError(f"cannot mutate empty fixture: {path}")
    data[0] = data[0] ^ 1
    path.write_bytes(bytes(data))


SPACE_DATA = {
    "rgbn": ("rgb", "natural_source", "rgb-natural-snapshot", "1" * 64),
    "hqan": ("hotpotqa", "natural_source", "hqan-natural-snapshot", "2" * 64),
    "rgbc": (
        "rgb",
        "original_benchmark_controlled_evidence",
        "rgb-controlled-snapshot",
        "3" * 64,
    ),
}


def build_candidate(
    parent: Path,
    space: str = "rgbn",
    *,
    directory_name: str = "candidate",
    manifest_logical: str | None = None,
    manifest_dataset: str | None = None,
    manifest_role: str | None = None,
    manifest_source_hash: str | None = None,
    manifest_extra: dict[str, object] | None = None,
) -> tuple[dict[str, object], Path]:
    dataset, role, snapshot_id, logical = SPACE_DATA[space]
    directory = parent / directory_name
    directory.mkdir(parents=True)

    source = directory / "source_units.jsonl"
    source.write_bytes(b'{"record":1}\n{"record":2}\n')
    source_inventory = directory / "source_inventory.jsonl"
    source_inventory.write_bytes(b'{"inventory":1}\n')
    lineage = directory / "lineage_manifest.jsonl"
    lineage.write_bytes(b'{"lineage":1}\n')
    exclusion = directory / "exclusion_and_malformed_ledger.jsonl"
    exclusion.write_bytes(b"")
    duplicate_diagnostics = directory / "duplicate_diagnostics.json"
    duplicate_diagnostics.write_bytes(b'{"duplicate_groups":[]}\n')

    physical_source = digest(source)
    artifact_hashes = {
        "source_units.jsonl": manifest_source_hash or physical_source,
        "source_inventory.jsonl": digest(source_inventory),
        "lineage_manifest.jsonl": digest(lineage),
        "exclusion_and_malformed_ledger.jsonl": digest(exclusion),
        "duplicate_diagnostics.json": digest(duplicate_diagnostics),
    }
    manifest_value: dict[str, object] = {
        "artifact_hashes": artifact_hashes,
        "dataset_id": manifest_dataset or dataset,
        "snapshot_content_sha256": manifest_logical or logical,
        "snapshot_id": snapshot_id,
        "snapshot_role": manifest_role or role,
        "source_unit_count": 2,
    }
    if manifest_extra:
        manifest_value.update(manifest_extra)
    manifest = directory / "snapshot_manifest.json"
    write_json(manifest, manifest_value)

    artifacts = [source, manifest, source_inventory, lineage, exclusion, duplicate_diagnostics]
    sidecars = [write_sidecar(path) for path in artifacts]

    sibling_roles = {
        "source_inventory": source_inventory.name,
        "lineage_manifest": lineage.name,
        "exclusion_and_malformed_ledger": exclusion.name,
        "duplicate_diagnostics": duplicate_diagnostics.name,
    }
    sibling_physical = {
        path.name: {
            "expected_byte_count": path.stat().st_size,
            "expected_physical_sha256": digest(path),
        }
        for path in (source_inventory, lineage, exclusion, duplicate_diagnostics)
    }
    sidecar_identities = {
        sidecar.name: {
            "target_filename": artifacts[index].name,
            "expected_byte_count": sidecar.stat().st_size,
            "expected_physical_sha256": digest(sidecar),
            "expected_declared_target_sha256": digest(artifacts[index]),
        }
        for index, sidecar in enumerate(sidecars)
    }
    physical_schema = {
        "rgbn": {"additional_properties": False, "exact_keys": ["layer1_occurrence_key", "text"], "types": {"layer1_occurrence_key": "string", "text": "string"}},
        "hqan": {"additional_properties": False, "exact_keys": ["layer1_occurrence_key", "sentences", "title"], "types": {"layer1_occurrence_key": "string", "sentences": "array[string]", "title": "string"}},
        "rgbc": {"additional_properties": False, "exact_keys": ["layer1_occurrence_key", "text"], "types": {"layer1_occurrence_key": "string", "text": "string"}},
    }[space]
    logical_schema = {
        "rgbn": {"additional_properties": False, "exact_keys": ["text"], "types": {"text": "string"}},
        "hqan": {"additional_properties": False, "exact_keys": ["sentences", "title"], "types": {"sentences": "array[string]", "title": "string"}},
        "rgbc": {"additional_properties": False, "exact_keys": ["text"], "types": {"text": "string"}},
    }[space]
    entry: dict[str, object] = {
        "artifact_space": space,
        "expected_filename": "source_units.jsonl",
        "expected_physical_schema": physical_schema,
        "expected_logical_payload_schema": logical_schema,
        "expected_payload_serialization": {"allow_nan": False, "bom": False, "encoding": "utf-8", "ensure_ascii": False, "indentation": False, "separators": [",", ":"], "sort_keys": True, "trailing_lf": False},
        "registry_derivation_source": str(parent.resolve()),
        "non_identity_metadata": {"path_values_identity_effect": "none"},
        "dataset_id": dataset,
        "accepted_parent_snapshot_id": snapshot_id,
        "expected_snapshot_role": role,
        "expected_logical_snapshot_content_sha256": logical,
        "expected_physical_source_units_sha256": physical_source,
        "expected_source_units_byte_count": source.stat().st_size,
        "expected_source_unit_count": 2,
        "expected_snapshot_manifest_sha256": digest(manifest),
        "expected_snapshot_manifest_byte_count": manifest.stat().st_size,
        "expected_source_inventory_sha256": digest(source_inventory),
        "expected_source_inventory_byte_count": source_inventory.stat().st_size,
        "expected_lineage_manifest_sha256": digest(lineage),
        "expected_lineage_manifest_byte_count": lineage.stat().st_size,
        "required_sibling_artifact_identities": sibling_roles,
        "required_sibling_physical_sha256_values": sibling_physical,
        "required_external_sidecar_identities": sidecar_identities,
    }
    return entry, source


def refresh_manifest_registry(entry: dict[str, object], manifest: Path) -> None:
    write_sidecar(manifest)
    entry["expected_snapshot_manifest_sha256"] = digest(manifest)
    entry["expected_snapshot_manifest_byte_count"] = manifest.stat().st_size
    sidecar = manifest.parent / "snapshot_manifest.json.sha256"
    identities = entry["required_external_sidecar_identities"]
    assert isinstance(identities, dict)
    identities[sidecar.name] = {
        "target_filename": manifest.name,
        "expected_byte_count": sidecar.stat().st_size,
        "expected_physical_sha256": digest(sidecar),
        "expected_declared_target_sha256": digest(manifest),
    }


def build_registry(entries: list[dict[str, object]], project_root: Path) -> dict[str, object]:
    return {
        "entries": entries,
        "identity_effect_of_paths": "none",
        "registry_derivation_source": str(project_root.resolve()),
        "registry_derivation_source_identity_effect": "none",
        "registry_schema": "cp0_06b_input_registry_v3",
        "resolution": "separate_physical_source_and_logical_snapshot_identity_then_full_parent_closure",
        "runtime_candidate_scope": "all_fully_conforming_copies_under_authorized_project_root",
        "runtime_locator_selection": "lexicographically_smallest_normalized_absolute_path",
    }


class DiscoveryIdentityDomainTests(unittest.TestCase):
    def assert_rejected(self, code: str, entry: dict[str, object], source: Path) -> None:
        with self.assertRaises(CandidateRejected) as caught:
            validate_candidate(source, entry)
        self.assertEqual(code, caught.exception.code)

    def test_revision1_erroneous_comparison_is_rejected_accepts_separate_domains(self) -> None:
        """Catches any return to physical_source_sha256 == logical_snapshot_sha256."""
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp))
            self.assertNotEqual(
                entry["expected_physical_source_units_sha256"],
                entry["expected_logical_snapshot_content_sha256"],
            )
            candidate = validate_candidate(source, entry)
            self.assertEqual("CONFORMING", candidate["candidate_status"])

    def test_physical_match_with_logical_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp), manifest_logical="f" * 64)
            self.assert_rejected("LOGICAL_SNAPSHOT_SHA256_MISMATCH", entry, source)

    def test_logical_match_with_physical_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp))
            source.write_bytes(source.read_bytes() + b"x")
            self.assert_rejected("PHYSICAL_SOURCE_SHA256_MISMATCH", entry, source)

    def test_manifest_declared_source_hash_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp), manifest_source_hash="9" * 64)
            self.assert_rejected("MANIFEST_SOURCE_UNITS_SHA256_MISMATCH", entry, source)

    def test_parent_manifest_physical_hash_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp))
            manifest = source.parent / "snapshot_manifest.json"
            mutate_same_length(manifest)
            self.assert_rejected("PARENT_MANIFEST_SHA256_MISMATCH", entry, source)

    def test_external_manifest_sidecar_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp))
            (source.parent / "snapshot_manifest.json.sha256").write_text(
                f"{'0' * 64}  snapshot_manifest.json\n", encoding="ascii", newline="\n"
            )
            self.assert_rejected("SIDECAR_PHYSICAL_SHA256_MISMATCH", entry, source)

    def test_required_sibling_artifact_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp))
            sibling = source.parent / "source_inventory.jsonl"
            mutate_same_length(sibling)
            self.assert_rejected("SIBLING_PHYSICAL_SHA256_MISMATCH", entry, source)

    def test_required_sibling_sidecar_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp))
            sidecar = source.parent / "source_inventory.jsonl.sha256"
            sidecar.write_text(
                f"{'0' * 64}  source_inventory.jsonl\n", encoding="ascii", newline="\n"
            )
            self.assert_rejected("SIDECAR_PHYSICAL_SHA256_MISMATCH", entry, source)

    def test_artifact_space_assignment_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp), manifest_dataset="wrong-dataset")
            self.assert_rejected("ARTIFACT_SPACE_ASSIGNMENT_MISMATCH", entry, source)

    def test_manifest_self_reference_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            entry, source = build_candidate(Path(tmp), manifest_extra={"manifest_sha256": "0" * 64})
            self.assert_rejected("MANIFEST_SELF_REFERENCE_PROHIBITED", entry, source)

    def test_identical_copies_select_deterministic_locator_and_alternates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry, _ = build_candidate(root, directory_name="z-copy")
            _, _ = build_candidate(root, directory_name="A-copy")
            hqan, _ = build_candidate(root, space="hqan", directory_name="hqan")
            rgbc, _ = build_candidate(root, space="rgbc", directory_name="rgbc")
            registry = build_registry([entry, hqan, rgbc], root)
            resolved = build_resolved_registry(root, registry)
            result = next(item for item in resolved["entries"] if item["artifact_space"] == "rgbn")
            self.assertEqual(2, len(result["all_conforming_candidates"]))
            self.assertIn("A-copy", result["selected_runtime_locator"])
            self.assertEqual(1, len(result["verified_identical_alternate_copies"]))
            self.assertEqual(
                "VERIFIED_IDENTICAL_ALTERNATE_COPY",
                result["verified_identical_alternate_copies"][0]["candidate_status"],
            )

    def test_windows_path_case_normalization_is_stable(self) -> None:
        left = normalized_windows_path(r"C:\Data\Corpus\source_units.jsonl")
        right = normalized_windows_path(r"c:\data\corpus\source_units.jsonl")
        self.assertEqual(left["comparison_key"], right["comparison_key"])

    def test_windows_path_separator_normalization_is_stable(self) -> None:
        left = normalized_windows_path(r"C:\Data\Corpus\source_units.jsonl")
        right = normalized_windows_path("C:/Data/Corpus/source_units.jsonl")
        self.assertEqual(left["comparison_key"], right["comparison_key"])

    def test_unicode_equivalent_paths_share_nfc_comparison_key(self) -> None:
        composed = r"C:\Data\Café\source_units.jsonl"
        decomposed = r"c:/data/" + unicodedata.normalize("NFD", "Café") + "/source_units.jsonl"
        self.assertEqual(
            normalized_windows_path(composed)["comparison_key"],
            normalized_windows_path(decomposed)["comparison_key"],
        )

    def test_ordinal_tie_breaker_is_deterministic(self) -> None:
        paths = [r"C:\DATA\x", r"c:\data\x"]
        first = sorted(paths, key=windows_path_sort_key)
        second = sorted(reversed(paths), key=windows_path_sort_key)
        self.assertEqual(first, second)

    def test_resolved_registry_keeps_logical_and_physical_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry, _ = build_candidate(root)
            hqan, _ = build_candidate(root, space="hqan", directory_name="hqan")
            rgbc, _ = build_candidate(root, space="rgbc", directory_name="rgbc")
            resolved = build_resolved_registry(
                root, build_registry([entry, hqan, rgbc], root)
            )["entries"]
            resolved = next(item for item in resolved if item["artifact_space"] == "rgbn")
            self.assertEqual(
                entry["expected_logical_snapshot_content_sha256"],
                resolved["logical_snapshot_content_sha256"],
            )
            self.assertEqual(
                entry["expected_physical_source_units_sha256"],
                resolved["physical_source_units_file_sha256"],
            )
            self.assertNotEqual(
                resolved["logical_snapshot_content_sha256"],
                resolved["physical_source_units_file_sha256"],
            )
            self.assertEqual("none", resolved["identity_effect_of_paths"])

    def test_all_three_spaces_use_the_same_separated_domain_contract(self) -> None:
        for space in ("rgbn", "hqan", "rgbc"):
            with self.subTest(space=space), tempfile.TemporaryDirectory() as tmp:
                entry, source = build_candidate(Path(tmp), space=space)
                candidate = validate_candidate(source, entry)
                self.assertEqual(space, candidate["artifact_space"])
                self.assertNotEqual(
                    candidate["logical_snapshot_content_sha256"],
                    candidate["physical_source_units_file_sha256"],
                )

    def test_structured_rejections_are_recorded_without_hiding_conforming_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry, _ = build_candidate(root, directory_name="good")
            bad_entry, bad_source = build_candidate(root, directory_name="bad")
            self.assertEqual(entry, bad_entry)
            bad_source.write_bytes(bad_source.read_bytes() + b"bad")
            hqan, _ = build_candidate(root, space="hqan", directory_name="hqan")
            rgbc, _ = build_candidate(root, space="rgbc", directory_name="rgbc")
            resolved = build_resolved_registry(
                root, build_registry([copy.deepcopy(entry), hqan, rgbc], root)
            )["entries"]
            resolved = next(item for item in resolved if item["artifact_space"] == "rgbn")
            self.assertEqual(1, len(resolved["all_conforming_candidates"]))
            self.assertEqual("PHYSICAL_SOURCE_SHA256_MISMATCH", resolved["rejected_candidates"][0]["code"])


class CliDiscoveryOrchestrationTests(unittest.TestCase):
    def test_cli_discovery_delegates_registry_v3_to_focused_module(self) -> None:
        """Catches restoration of Revision 1's inline expected_sha256 comparison."""
        import cp0_06b_cli

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entries = []
            for space in ("rgbn", "hqan", "rgbc"):
                entry, _ = build_candidate(root, space=space, directory_name=space)
                entries.append(entry)
            registry_path = root / "registry.json"
            write_json(registry_path, build_registry(entries, root))
            revision = root / "synthetic-revision"
            original_boot = cp0_06b_cli.BOOT
            cp0_06b_cli.BOOT = registry_path
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    cp0_06b_cli.discover(root, revision)
            finally:
                cp0_06b_cli.BOOT = original_boot
            status = json.loads((revision / "control" / "DISCOVERY_STATUS.json").read_text())
            resolved = json.loads(
                (revision / "control" / "RESOLVED_INPUT_ARTIFACT_REGISTRY.json").read_text()
            )
            self.assertEqual("PREFLIGHT_INPUTS_RESOLVED", status["status"])
            self.assertEqual(["rgbn", "hqan", "rgbc"], [x["artifact_space"] for x in resolved["entries"]])
            self.assertEqual("cp0_06b_resolved_input_registry_v3", resolved["registry_schema"])


class PackagedRegistryTests(unittest.TestCase):
    def test_registry_contract_rejects_unversioned_or_ambiguous_identity_fields(self) -> None:
        registry = json.loads((ROOT / "config" / "cp0_06b_input_registry_v3.json").read_text())
        registry["entries"][0]["expected_sha256"] = registry["entries"][0][
            "expected_physical_source_units_sha256"
        ]
        with self.assertRaises(CandidateRejected) as caught:
            validate_registry_contract(registry)
        self.assertEqual("REGISTRY_SCHEMA_INVALID", caught.exception.code)

    def test_packaged_registry_v3_has_verified_separated_domains_for_all_spaces(self) -> None:
        registry = json.loads((ROOT / "config" / "cp0_06b_input_registry_v3.json").read_text())
        validate_registry_contract(registry)
        by_space = {entry["artifact_space"]: entry for entry in registry["entries"]}
        expected = {
            "rgbn": (
                "df41dc88c30653a8ca3ace1a4d6c7cb93398f7dfc1fe508128eb20ffb41f4ed3",
                "b9fdbe058dc9ce2feac024447f21a39e60579b9ec8669bc8b839182592afcec9",
                10732,
                10126374,
            ),
            "hqan": (
                "dc3f25df16a65f71956bb01fc3e483c58688525d95b1c1ace8fd7f9f06e35095",
                "783ae3ebea964e457dcb66ecafcae576f3aad30a23a1d17e7ba34f9c619c2590",
                899667,
                671001245,
            ),
            "rgbc": (
                "ce15de718b33a88c4d2f4acaacf9d5d0ceea08006b6ed49f01be29899306fe5a",
                "e494e3bc25b82ca5ed014b9d7a1634ae3096549943ffeea6f09e9b532007366d",
                395,
                121474,
            ),
        }
        self.assertEqual(set(expected), set(by_space))
        for space, values in expected.items():
            logical, physical, count, byte_count = values
            entry = by_space[space]
            self.assertEqual(logical, entry["expected_logical_snapshot_content_sha256"])
            self.assertEqual(physical, entry["expected_physical_source_units_sha256"])
            self.assertEqual(count, entry["expected_source_unit_count"])
            self.assertEqual(byte_count, entry["expected_source_units_byte_count"])
            self.assertNotIn("expected_sha256", entry)
            self.assertEqual(4, len(entry["required_sibling_artifact_identities"]))
            self.assertEqual(6, len(entry["required_external_sidecar_identities"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
