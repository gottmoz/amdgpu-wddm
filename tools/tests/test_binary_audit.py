"""Tests for ELF e_type handling and range truncation in the firmware audit tool."""

import hashlib
import json
import struct
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE = Path(__file__).parents[1] / "firmware" / "binary_audit.py"
import importlib.util

spec = importlib.util.spec_from_file_location("binary_audit", MODULE)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def build_elf64(e_type, machine=62, phnum=0, shnum=0):
    head = bytearray(64)
    head[0:4] = b"\x7fELF"
    head[4] = 2
    head[5] = 1
    head[6] = 1
    head[7] = 0
    struct.pack_into("<HH", head, 16, e_type, machine)
    struct.pack_into("<I", head, 20, 1)
    struct.pack_into("<QQQ", head, 24, 0, 0, 0)
    struct.pack_into("<HHHHH", head, 52, 64, 56, phnum, 64, shnum)
    return bytes(head) + b"\x00" * 64


class ETypeValidation(unittest.TestCase):
    def test_known_names(self):
        self.assertEqual(audit.elf_type_name(1), "REL")
        self.assertEqual(audit.elf_type_name(2), "EXEC")
        self.assertEqual(audit.elf_type_name(3), "DYN")

    def test_unknown_names(self):
        for value in (0, 4, 5, 128, 255, 65535):
            self.assertEqual(audit.elf_type_name(value), "unknown")

    def test_unknown_marker_is_constant(self):
        self.assertEqual(audit.UNKNOWN_E_TYPE, "unknown")

    def _detect(self, e_type):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.bin"
            path.write_bytes(build_elf64(e_type))
            return audit.detect(path)

    def test_known_type_is_preserved(self):
        elf = self._detect(2)["elf"]
        self.assertEqual(elf["type"], 2)
        self.assertEqual(elf["type_name"], "EXEC")
        self.assertTrue(elf["type_known"])
        self.assertFalse(any("ELF_E_TYPE_UNKNOWN" in w for w in elf["warnings"]))

    def test_unknown_type_stays_raw_integer(self):
        elf = self._detect(255)["elf"]
        self.assertIsInstance(elf["type"], int)
        self.assertEqual(elf["type"], 255)
        self.assertEqual(elf["type_name"], "unknown")
        self.assertFalse(elf["type_known"])

    def test_unknown_type_emits_warning(self):
        elf = self._detect(4)["elf"]
        self.assertIn("ELF_E_TYPE_UNKNOWN:4", elf["warnings"])

    def test_unknown_type_survives_json_round_trip(self):
        elf = self._detect(65535)["elf"]
        restored = json.loads(json.dumps(elf))["type"]
        self.assertIsInstance(restored, int)
        self.assertEqual(restored, 65535)

    def test_cache_keeps_unknown_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.bin"
            path.write_bytes(build_elf64(255))
            cache = Path(tmp) / "cache.json"
            first = audit.cached_detect(path, cache)
            second = audit.cached_detect(path, cache)
            self.assertEqual(first["elf"]["type"], 255)
            self.assertEqual(second["elf"]["type"], 255)
            self.assertEqual(second["elf"]["type_name"], "unknown")

    def test_non_elf_file_has_no_elf_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blob.bin"
            path.write_bytes(b"MZ" + b"\x00" * 60)
            result = audit.detect(path)
            self.assertEqual(result["format"], "PE/DOS")
            self.assertNotIn("elf", result)


class RangeTruncation(unittest.TestCase):
    def _blob(self, tmp, payload):
        path = Path(tmp) / "blob.bin"
        path.write_bytes(payload)
        return path

    def test_range_ending_beyond_eof_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._blob(tmp, b"abcdefghij")
            with self.assertRaises(ValueError) as caught:
                audit.hash_range(path, 5, 100)
            self.assertEqual(str(caught.exception), audit.RANGE_TRUNCATED_AT_EOF)

    def test_error_is_raised_before_any_hashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._blob(tmp, b"abcdefghij")
            calls = []
            original = hashlib.sha256

            def spy():
                calls.append(1)
                return original()

            audit.hashlib.sha256 = spy
            try:
                with self.assertRaises(ValueError):
                    audit.hash_range(path, 0, len(path.read_bytes()) + 1)
            finally:
                audit.hashlib.sha256 = original
            self.assertEqual(calls, [])

    def test_partial_hash_is_never_returned(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = b"abcdefghij"
            path = self._blob(tmp, payload)
            prefix_hash = hashlib.sha256(payload[5:]).hexdigest()
            try:
                value = audit.hash_range(path, 5, 100)
            except ValueError as error:
                self.assertEqual(str(error), audit.RANGE_TRUNCATED_AT_EOF)
            else:
                self.fail("hash_range returned a partial digest: " + value)
            self.assertNotEqual(prefix_hash, audit.hash_file(path))

    def test_offset_beyond_eof_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._blob(tmp, b"abcdefghij")
            with self.assertRaises(ValueError) as caught:
                audit.hash_range(path, 11, 1)
            self.assertEqual(str(caught.exception), audit.RANGE_BEYOND_EOF)

    def test_offset_at_eof_with_zero_size_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._blob(tmp, b"abcdefghij")
            self.assertEqual(audit.hash_range(path, 10, 0), hashlib.sha256(b"").hexdigest())

    def test_negative_bounds_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._blob(tmp, b"abcdefghij")
            for offset, size in ((-1, 5), (0, -5), (-1, -1)):
                with self.assertRaises(ValueError) as caught:
                    audit.hash_range(path, offset, size)
                self.assertEqual(str(caught.exception), audit.RANGE_INVALID)

    def test_exact_eof_range_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = b"abcdefghij"
            path = self._blob(tmp, payload)
            self.assertEqual(audit.hash_range(path, 0, len(payload)), audit.hash_file(path))
            self.assertEqual(audit.hash_range(path, 4, 6), hashlib.sha256(payload[4:]).hexdigest())

    def test_entropy_range_uses_same_truncation_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._blob(tmp, b"abcdefghij")
            with self.assertRaises(ValueError) as caught:
                audit.entropy_range(path, 5, 100)
            self.assertEqual(str(caught.exception), audit.RANGE_TRUNCATED_AT_EOF)

    def test_detect_reports_truncated_segment_without_partial_hash(self):
        head = bytearray(64)
        head[0:4] = b"\x7fELF"
        head[4] = 2
        head[5] = 1
        head[6] = 1
        head[7] = 0
        struct.pack_into("<HH", head, 16, 2, 62)
        struct.pack_into("<I", head, 20, 1)
        struct.pack_into("<QQQ", head, 24, 0, 64, 0)
        struct.pack_into("<HHHHH", head, 52, 64, 56, 1, 64, 0)
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 64, 0x1000, 0, 4096, 4096, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "truncated.bin"
            path.write_bytes(bytes(head) + phdr + b"\x00" * 10)
            result = audit.detect(path)
            elf = result["elf"]
            self.assertFalse(elf["bounds_valid"])
            self.assertIn("SEGMENT_FILE_RANGE_INVALID", elf["warnings"])
            self.assertNotIn("sha256", elf["program_headers"][0])

    def test_bounded_slice_ends_before_container_eof(self):
        """A candidate slice that stops inside the file is not a truncated container."""
        head = bytearray(64)
        head[0:4] = b"\x7fELF"
        head[4] = 2
        head[5] = 1
        head[6] = 1
        head[7] = 0
        struct.pack_into("<HH", head, 16, 0xFE18, 62)
        struct.pack_into("<I", head, 20, 1)
        struct.pack_into("<QQQ", head, 24, 0x1000, 64, 0)
        struct.pack_into("<HHHHH", head, 52, 64, 56, 1, 64, 0)
        payload = bytes(range(16))
        trailing = b"\x00" * 10
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 120, 0x1000, 0, len(payload), 32, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bounded.bin"
            path.write_bytes(bytes(head) + phdr + payload + trailing)
            result = audit.detect(path)
            elf = result["elf"]
            seg = elf["program_headers"][0]
            self.assertTrue(elf["bounds_valid"])
            self.assertNotIn("SEGMENT_FILE_RANGE_INVALID", elf["error_codes"])
            self.assertNotIn("SEGMENT_FILE_RANGE_INVALID", elf["warnings"])
            self.assertTrue(seg["bounded"])
            self.assertTrue(seg["load_valid"])
            self.assertEqual(result["size"], 146)
            self.assertEqual(seg["offset"] + seg["filesz"], 136)
            self.assertLess(seg["offset"] + seg["filesz"], result["size"])
            self.assertEqual(seg["hashed_bytes"], 16)
            self.assertEqual(seg["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(seg["entropy_bits_per_byte"], audit.entropy_range(path, 120, 16))
            self.assertNotEqual(seg["sha256"], audit.hash_file(path))
            self.assertEqual(elf["load_size_report"]["zero_initialized_bytes"], 16)
            self.assertEqual(elf["validated_executable_bytes"], 16)
            self.assertEqual(elf["entry_file_offset"], 120)

    def test_error_codes_are_named_constants(self):
        self.assertEqual(audit.RANGE_BEYOND_EOF, "RANGE_BEYOND_EOF")
        self.assertEqual(audit.RANGE_TRUNCATED_AT_EOF, "RANGE_TRUNCATED_AT_EOF")
        self.assertEqual(audit.RANGE_INVALID, "RANGE_OUT_OF_BOUNDS")
        self.assertEqual(audit.UNEXPECTED_EOF, "UNEXPECTED_EOF")


class ELFHeaderVariants(unittest.TestCase):
    def _detect(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate.elf"
            path.write_bytes(payload)
            return audit.detect(path)

    def test_truncated_elf_header_is_reported(self):
        result = self._detect(b"\x7fELF" + b"\x02\x01\x01")
        self.assertEqual(result["format"], "ELF")
        self.assertFalse(result["elf"]["header_valid"])
        self.assertIn("ELF_HEADER_TRUNCATED", result["elf"]["error_codes"])

    def test_unsupported_class_is_not_labeled_x86_64(self):
        header = bytearray(build_elf64(2))
        header[4] = 1
        result = self._detect(header)
        self.assertFalse(result["elf"]["header_valid"])
        self.assertEqual(result["elf"]["architecture"], "unknown")
        self.assertIn("ELF_VARIANT_UNSUPPORTED", result["elf"]["error_codes"])

    def test_unsupported_endianness_is_reported(self):
        header = bytearray(build_elf64(2))
        header[5] = 2
        result = self._detect(header)
        self.assertFalse(result["elf"]["header_valid"])
        self.assertIn("ELF_VARIANT_UNSUPPORTED", result["elf"]["error_codes"])

    def test_invalid_ident_version_has_specific_error(self):
        header = bytearray(build_elf64(2))
        header[6] = 2
        result = self._detect(header)
        self.assertIn("ELF_IDENT_VERSION_INVALID", result["elf"]["error_codes"])


class ELFTableValidation(unittest.TestCase):
    def _elf(self, *, phnum=0, phentsize=56, phoff=64,
             shnum=0, shentsize=64, shoff=0, shstrndx=0, entry=0, body=b"\0" * 64):
        header = bytearray(64)
        header[:7] = b"\x7fELF\x02\x01\x01"
        struct.pack_into("<HH", header, 16, 2, 62)
        struct.pack_into("<I", header, 20, 1)
        struct.pack_into("<QQQ", header, 24, entry, phoff, shoff)
        struct.pack_into("<HHHHHH", header, 52, 64, phentsize, phnum,
                         shentsize, shnum, shstrndx)
        return bytes(header) + body

    def _detect(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate.elf"
            path.write_bytes(payload)
            return audit.detect(path)["elf"]

    def test_nonzero_program_count_rejects_zero_entry_size(self):
        elf = self._detect(self._elf(phnum=1, phentsize=0))
        self.assertIn("ELF_PHENTSIZE_INVALID", elf["error_codes"])

    def test_nonzero_section_count_rejects_zero_entry_size(self):
        elf = self._detect(self._elf(shnum=1, shentsize=0))
        self.assertIn("ELF_SHENTSIZE_INVALID", elf["error_codes"])

    def test_truncated_program_header_table_is_rejected(self):
        elf = self._detect(self._elf(phnum=1, phoff=120))
        self.assertIn("ELF_PHDR_TABLE_TRUNCATED", elf["error_codes"])

    def test_truncated_section_header_table_is_rejected(self):
        elf = self._detect(self._elf(shnum=1, shoff=120))
        self.assertIn("ELF_SHDR_TABLE_TRUNCATED", elf["error_codes"])

    def test_extended_program_count_is_explicitly_unsupported(self):
        elf = self._detect(self._elf(phnum=0xFFFF))
        self.assertIn("ELF_EXTENDED_NUMBERING_UNSUPPORTED", elf["error_codes"])

    def test_extended_section_name_index_is_explicitly_unsupported(self):
        elf = self._detect(self._elf(shstrndx=0xFFFF))
        self.assertIn("ELF_EXTENDED_NUMBERING_UNSUPPORTED", elf["error_codes"])

    def test_section_name_index_must_fit_section_table(self):
        elf = self._detect(self._elf(shnum=1, shoff=64, shstrndx=1))
        self.assertIn("ELF_SHSTRNDX_INVALID", elf["error_codes"])

    def test_section_payload_outside_file_has_specific_error(self):
        section = struct.pack("<IIQQQQIIQQ", 0, 1, 0, 0, 0x1000, 4, 0, 0, 1, 0)
        elf = self._detect(self._elf(shnum=1, shoff=64, body=section))
        self.assertIn("ELF_SECTION_FILE_RANGE_INVALID", elf["error_codes"])

    def test_sectionless_header_is_a_supported_variant(self):
        elf = self._detect(build_elf64(2))
        self.assertTrue(elf["header_valid"])
        self.assertTrue(elf["bounds_valid"])
        self.assertEqual(elf["section_header_count"], 0)

    def test_zero_initialized_executable_memory_does_not_map_entry(self):
        header = bytearray(64)
        header[:7] = b"\x7fELF\x02\x01\x01"
        struct.pack_into("<HH", header, 16, 2, 62)
        struct.pack_into("<I", header, 20, 1)
        struct.pack_into("<QQQ", header, 24, 0x1000, 64, 0)
        struct.pack_into("<HHHHHH", header, 52, 64, 56, 1, 64, 0, 0)
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 128, 0x1000, 0, 0, 16, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bss-entry.elf"
            path.write_bytes(bytes(header) + phdr)
            elf = audit.detect(path)["elf"]
        self.assertEqual(elf["validated_executable_bytes"], 0)
        self.assertEqual(elf["zero_initialized_bytes"], 16)
        self.assertFalse(elf["entry_valid"])
        self.assertIsNone(elf["entry_file_offset"])

    def test_load_segment_file_size_cannot_exceed_memory_size(self):
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 120, 0x1000, 0, 8, 4, 0)
        elf = self._detect(self._elf(phnum=1, body=phdr + b"12345678"))
        self.assertIn("PT_LOAD_FILESZ_GT_MEMSZ", elf["error_codes"])
        self.assertEqual(elf["declared_executable_bytes"], 8)
        self.assertEqual(elf["validated_executable_bytes"], 0)

    def test_invalid_load_segment_offset_is_not_hashed(self):
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 0x1000, 0x1000, 0, 8, 8, 0)
        elf = self._detect(self._elf(phnum=1, body=phdr))
        self.assertIn("SEGMENT_FILE_RANGE_INVALID", elf["error_codes"])
        self.assertFalse(elf["program_headers"][0]["bounded"])
        self.assertNotIn("sha256", elf["program_headers"][0])
        self.assertEqual(elf["validated_executable_bytes"], 0)

    def test_nonloadable_segment_does_not_apply_load_size_rule(self):
        phdr = struct.pack("<IIQQQQQQ", 4, 1, 120, 0x1000, 0, 8, 0, 0)
        elf = self._detect(self._elf(phnum=1, body=phdr + b"12345678"))
        self.assertNotIn("PT_LOAD_FILESZ_GT_MEMSZ", elf["error_codes"])
        self.assertEqual(elf["executable_segment_count"], 0)

    def test_overlapping_loadable_segments_are_reported_by_index(self):
        phdrs = b"".join((
            struct.pack("<IIQQQQQQ", 1, 1, 176, 0x1000, 0, 4, 8, 0),
            struct.pack("<IIQQQQQQ", 1, 1, 180, 0x1004, 0, 4, 8, 0),
        ))
        elf = self._detect(self._elf(phnum=2, body=phdrs + b"abcdefgh"))
        self.assertEqual(elf["overlapping_segments"], [[0, 1]])

    def test_entry_offset_uses_the_executable_segment(self):
        phdrs = b"".join((
            struct.pack("<IIQQQQQQ", 1, 4, 176, 0x1000, 0, 8, 8, 0),
            struct.pack("<IIQQQQQQ", 1, 1, 184, 0x1004, 0, 4, 4, 0),
        ))
        elf = self._detect(self._elf(phnum=2, entry=0x1004, body=phdrs + b"abcdefghijkl"))
        self.assertTrue(elf["entry_valid"])
        self.assertEqual(elf["entry_file_offset"], 184)

    def test_executable_entry_lower_bound_is_inclusive(self):
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 120, 0x1000, 0, 8, 8, 0)
        for entry, offset in ((0x0FFF, None), (0x1000, 120)):
            with self.subTest(entry=entry):
                elf = self._detect(self._elf(phnum=1, entry=entry, body=phdr + b"12345678"))
                self.assertTrue(elf["bounds_valid"])
                self.assertEqual(elf["entry_valid"], offset is not None)
                self.assertEqual(elf["entry_file_offset"], offset)

    def test_entry_in_nonexecutable_load_segment_is_not_mapped(self):
        phdr = struct.pack("<IIQQQQQQ", 1, 4, 120, 0x1000, 0, 8, 8, 0)
        elf = self._detect(self._elf(phnum=1, body=phdr + b"12345678"))
        self.assertFalse(elf["entry_valid"])
        self.assertIsNone(elf["entry_file_offset"])

    def test_entry_at_file_backed_end_does_not_map_zero_initialized_memory(self):
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 120, 0x1000, 0, 4, 8, 0)
        elf = self._detect(self._elf(phnum=1, entry=0x1004, body=phdr + b"code"))
        self.assertEqual(elf["zero_initialized_bytes"], 4)
        self.assertFalse(elf["entry_valid"])
        self.assertIsNone(elf["entry_file_offset"])

    def test_zero_entry_preserves_bounded_executable_segment(self):
        phdr = struct.pack("<IIQQQQQQ", 1, 1, 120, 0x1000, 0, 8, 8, 0)
        elf = self._detect(self._elf(phnum=1, entry=0, body=phdr + b"12345678"))
        self.assertEqual(elf["entry"], 0)
        self.assertTrue(elf["bounds_valid"])
        self.assertEqual(elf["executable_segment_count"], 1)
        self.assertFalse(elf["entry_valid"])
        self.assertIsNone(elf["entry_file_offset"])

    def test_dynamic_header_is_metadata_not_executable_mapping(self):
        phdr = struct.pack("<IIQQQQQQ", 2, 1, 120, 0x1000, 0, 8, 8, 0)
        elf = self._detect(self._elf(phnum=1, body=phdr + b"12345678"))
        self.assertEqual(len(elf["dynamic_segments"]), 1)
        self.assertEqual(elf["executable_segment_count"], 0)
        self.assertFalse(elf["entry_valid"])

    def test_invalid_elf_header_version_has_specific_error(self):
        header = bytearray(build_elf64(2))
        struct.pack_into("<I", header, 20, 2)
        elf = self._detect(header)
        self.assertIn("ELF_HEADER_VERSION_INVALID", elf["error_codes"])
        self.assertFalse(elf["header_valid"])

    def test_cache_discards_previous_parser_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate.elf"
            payload = bytearray(build_elf64(2))
            payload[4] = 1
            path.write_bytes(payload)
            cache = Path(tmp) / "cache.json"
            cache.write_text(json.dumps({
                "schema": audit.SCHEMA,
                "parser_version": audit.PARSER_VERSION - 1,
                "entries": {str(path.resolve()): {"mtime_ns": path.stat().st_mtime_ns,
                                                   "size": path.stat().st_size,
                                                   "result": {"format": "ELF", "architecture": "x86-64"}}},
            }), encoding="utf-8")
            result = audit.cached_detect(path, cache)
            self.assertEqual(result["elf"]["architecture"], "unknown")
            self.assertEqual(json.loads(cache.read_text(encoding="utf-8"))["parser_version"], audit.PARSER_VERSION)

    def test_cli_entropy_emits_json_entropy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bytes.bin"
            path.write_bytes(b"aabb")
            stdout = io.StringIO()
            with patch("sys.argv", [str(MODULE), str(path), "--entropy"]), contextlib.redirect_stdout(stdout):
                audit.main()
            result = json.loads(stdout.getvalue())
            self.assertEqual(result["files"][0]["entropy_bits_per_byte"], 1.0)


if __name__ == "__main__":
    unittest.main()
