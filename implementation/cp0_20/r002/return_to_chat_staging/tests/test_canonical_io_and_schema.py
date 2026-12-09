import tempfile
import unittest
from pathlib import Path

from implementation.canonical_io import (
    assert_utf8_lf,
    canonical_json_bytes,
    sha256_bytes,
    write_new_bytes,
)
from implementation.schema_validation import (
    UnsupportedSchemaKeyword,
    validate_instance,
)


class CanonicalIoTests(unittest.TestCase):
    def test_canonical_json_is_sorted_compact_utf8_lf(self):
        self.assertEqual(canonical_json_bytes({"z": 1, "a": "é"}), b'{"a":"\xc3\xa9","z":1}\n')
        self.assertEqual(sha256_bytes(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    def test_write_new_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            path = root / "evidence.json"
            write_new_bytes(path, b"one\n", root)
            with self.assertRaises(FileExistsError):
                write_new_bytes(path, b"two\n", root)

    def test_write_new_refuses_outside_root(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            with self.assertRaises(ValueError):
                write_new_bytes(root.parent / "outside.txt", b"blocked\n", root)

    def test_encoding_guard_rejects_bom_cr_nul_invalid_utf8(self):
        for malformed in (b"\xef\xbb\xbftext\n", b"text\r\n", b"nul\x00\n", b"\xff\n", b"no-final-lf"):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                assert_utf8_lf(malformed)


class SchemaValidationTests(unittest.TestCase):
    SCHEMA = {
        "type": "object",
        "required": ["name"],
        "additionalProperties": False,
        "properties": {"name": {"type": "string", "minLength": 1}},
    }

    def test_supported_schema_valid_instance(self):
        self.assertEqual(validate_instance({"name": "r002"}, self.SCHEMA), [])

    def test_required_and_additional_properties(self):
        errors = validate_instance({"extra": True}, self.SCHEMA)
        self.assertTrue(any("$.name" in error for error in errors), errors)
        self.assertTrue(any("$.extra" in error for error in errors), errors)

    def test_unsupported_keyword_fails_closed(self):
        with self.assertRaises(UnsupportedSchemaKeyword):
            validate_instance("x", {"anyOf": [{"type": "string"}]})

