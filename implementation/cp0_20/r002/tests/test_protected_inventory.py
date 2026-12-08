import hashlib
import tempfile
import unittest
from pathlib import Path

from implementation.protected_inventory import assert_unchanged, compare_inventories, inventory_files


class ProtectedInventoryTests(unittest.TestCase):
    def test_inventory_ordinal_determinism(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "z.txt").write_bytes(b"z")
            (root / "A.txt").write_bytes(b"a")
            first = inventory_files(root, root / "implementation/cp0_20/r002")
            second = inventory_files(root, root / "implementation/cp0_20/r002")
            self.assertEqual(first, second)
            self.assertEqual([item["relative_path"] for item in first["files"]], ["A.txt", "z.txt"])

    def test_inventory_detects_add_delete_change(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "deleted.txt").write_bytes(b"old")
            (root / "changed.txt").write_bytes(b"old")
            before = inventory_files(root, root / "r002")
            (root / "deleted.txt").unlink()
            (root / "changed.txt").write_bytes(b"new")
            (root / "added.txt").write_bytes(b"new")
            comparison = compare_inventories(before, inventory_files(root, root / "r002"))
            self.assertEqual(comparison["missing"], ["deleted.txt"])
            self.assertEqual(comparison["added"], ["added.txt"])
            self.assertEqual(comparison["changed"], ["changed.txt"])
            with self.assertRaises(RuntimeError):
                assert_unchanged(comparison)

    def test_inventory_excludes_only_r002(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            excluded = root / "implementation/cp0_20/r002"
            excluded.mkdir(parents=True)
            (excluded / "new.txt").write_bytes(b"excluded")
            neighbor = root / "implementation/cp0_20/r001"
            neighbor.mkdir(parents=True)
            (neighbor / "history.txt").write_bytes(b"protected")
            result = inventory_files(root, excluded)
            self.assertEqual([item["relative_path"] for item in result["files"]], ["implementation/cp0_20/r001/history.txt"])

    def test_powershell_python_aggregate_match(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.txt").write_bytes(b"a")
            item_hash = hashlib.sha256(b"a").hexdigest()
            expected = hashlib.sha256(f"a.txt\t1\t{item_hash}\n".encode("utf-8")).hexdigest()
            self.assertEqual(inventory_files(root, root / "r002")["aggregate_sha256"], expected)

