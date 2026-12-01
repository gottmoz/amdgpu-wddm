"""Regression controls for the narrow PE linker-identity comparison."""

import struct
import unittest

from compare_pe_identity import compare


def fixture():
    image = bytearray(1536)
    image[0:2] = b"MZ"
    struct.pack_into("<I", image, 60, 128)
    struct.pack_into("<4sHHIIIHH", image, 128, b"PE\0\0", 0x8664, 2, 0, 0, 0, 240, 0)
    op = 152
    struct.pack_into("<H", image, op, 0x20B)
    struct.pack_into("<I", image, op + 56, 12288)
    struct.pack_into("<I", image, op + 108, 16)
    struct.pack_into("<II", image, op + 112 + 6 * 8, 8192, 56)
    for index, (name, rva, offset, flags) in enumerate((
        (b".text", 4096, 512, 0x60000020), (b".rdata", 8192, 1024, 0x40000040)
    )):
        struct.pack_into("<8sIIIIIIHHI", image, 392 + index * 40,
                         name, 512, rva, 512, offset, 0, 0, 0, 0, flags)
    struct.pack_into("<IIHHIIII", image, 1024, 0, 0, 0, 0, 2, 27, 8256, 1088)
    struct.pack_into("<IIHHIIII", image, 1052, 0, 0, 0, 0, 16, 0, 0, 0)
    image[1088:1092] = b"RSDS"
    image[1112:1115] = b"a\0\0"
    return image


class ComparePeIdentity(unittest.TestCase):
    def test_exact_equal(self):
        image = fixture()
        self.assertEqual(compare(image, image)["classification"], "identical")

    def test_recognized_linker_fields_only(self):
        image = fixture()
        changed = bytearray(image)
        for offset in (136, 1028, 1056, 1092):
            changed[offset] = 1
        result = compare(image, changed)
        self.assertEqual(result["classification"], "linker-identity-only")
        self.assertEqual(result["different_bytes"], 4)
        self.assertEqual(result["changed_sections"], [".rdata"])

    def test_code_or_nonidentity_data_is_material(self):
        image = fixture()
        for offset in (512, 1112, 1160):
            with self.subTest(offset=offset):
                changed = bytearray(image)
                changed[offset] ^= 1
                self.assertEqual(compare(image, changed)["outside_linker_identity_bytes"], 1)

    def test_debug_directory_cannot_mask_executable_section(self):
        changed = fixture()
        struct.pack_into("<I", changed, 392 + 40 + 36, 0x60000020)
        with self.assertRaisesRegex(ValueError, "read-only"):
            compare(fixture(), changed)


if __name__ == "__main__":
    unittest.main()
