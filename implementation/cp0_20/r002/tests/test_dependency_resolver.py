import hashlib
import os
import tempfile
import time
import unittest
from pathlib import Path

from implementation.cp0_20_dependency_resolver import discover_candidates, resolve_all, resolve_role


def upstream_role(**overrides):
    value = {"artifact_role": "artifact", "dependency_id": "CP0-08", "filename_terms": ("artifact",), "lifecycle_owner": "UPSTREAM", "requirement": "artifact", "search_roots": (".",), "downstream_blockers": ["full preflight"]}
    value.update(overrides)
    return value


def write_bound(root: Path, relative: str, data: bytes) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    Path(str(path) + ".sha256").write_text(f"{digest}  {path.name}\n", encoding="utf-8", newline="\n")
    return path


class DependencyResolverTests(unittest.TestCase):
    def test_manifest_sidecar_candidate_present(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            write_bound(root, "artifact.bin", b"accepted")
            result = resolve_role(upstream_role(), discover_candidates(root, upstream_role()), {})
            self.assertEqual(result.materialization_status, "VERIFIED_PRESENT")

    def test_no_candidate_missing(self):
        with tempfile.TemporaryDirectory() as td:
            result = resolve_role(upstream_role(), discover_candidates(Path(td), upstream_role()), {})
            self.assertEqual(result.materialization_status, "VERIFIED_MISSING")

    def test_equal_authority_conflict_ambiguous(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            write_bound(root, "one/artifact.bin", b"one")
            write_bound(root, "two/artifact.bin", b"two")
            result = resolve_role(upstream_role(), discover_candidates(root, upstream_role()), {})
            self.assertEqual(result.materialization_status, "AMBIGUOUS")

    def test_filename_only_not_authoritative(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "artifact.bin").write_bytes(b"name only")
            write_bound(root, "implementation/cp0_20/r002/artifact.bin", b"self generated")
            candidates = discover_candidates(root, upstream_role())
            self.assertNotIn("implementation/cp0_20/r002/artifact.bin", [item.project_relative_path for item in candidates])
            result = resolve_role(upstream_role(), candidates, {})
            self.assertEqual(result.materialization_status, "VERIFIED_MISSING")

    def test_mtime_never_selects_authority(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            old = write_bound(root, "old/artifact.bin", b"old")
            new = write_bound(root, "new/artifact.bin", b"new")
            os.utime(old, (1, 1))
            os.utime(new, (time.time(), time.time()))
            result = resolve_role(upstream_role(), discover_candidates(root, upstream_role()), {})
            self.assertEqual(result.materialization_status, "AMBIGUOUS")

    def test_blocked_report_proves_absence_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            report = root / "artifact_BLOCKED_report.json"
            report.write_text('{"status":"missing"}\n', encoding="utf-8", newline="\n")
            result = resolve_role(upstream_role(), discover_candidates(root, upstream_role()), {})
            self.assertEqual(result.materialization_status, "VERIFIED_MISSING")

    def test_non_upstream_roles_skip_search(self):
        catalog = [upstream_role(lifecycle_owner="CP0_20_R002"), upstream_role(artifact_role="policy", lifecycle_owner="NOT_APPLICABLE")]
        results = resolve_all(Path("Z:/path/that/must/not/be/read"), catalog, {})
        self.assertEqual([item["materialization_status"] for item in results["artifact_requirements"]], ["NOT_YET_CREATED", "NOT_APPLICABLE"])
        self.assertEqual(results["search_count"], 0)
