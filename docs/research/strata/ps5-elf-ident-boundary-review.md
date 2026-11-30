# PS5 ELF ident boundary review

Scope: `tools/firmware/binary_audit.py` and `tools/tests/test_binary_audit.py`. No firmware bytes were read.

## Exact emitted behavior

`detect` reads 4096 bytes and matches `\x7fELF` first.

Truncated header path, when `len(head) < 64`:
- `header_valid` false, `bounds_valid` false.
- `error_codes` and `warnings` both equal `["ELF_HEADER_TRUNCATED"]`.
- No `class`, `endian`, `architecture`, `type`, or `machine` key is emitted.

Unsupported ident path, when `head[4:6] != b"\x02\x01"` or `head[6] != 1`:
- `header_valid` false, `bounds_valid` false.
- `class` from `head[4]`, `endian` from `head[5]`, `architecture` fixed to `"unknown"`.
- `error_codes` and `warnings` both equal `["ELF_VARIANT_UNSUPPORTED"]`.
- Returns before any `e_type`, `machine`, segment, or range parsing.

Only ELF64, little-endian, `EI_VERSION` 1 reaches the struct parser.

## Test coverage

- `test_truncated_elf_header_is_reported` asserts only membership of `ELF_HEADER_TRUNCATED`.
- Variant tests flip `head[4]` to 1 or `head[5]` to 2. They assert `architecture` is `"unknown"`.
- No test covers `EI_VERSION` 2, the missing keys, or a short ELF32 header.

## Remaining ambiguity

1. The version check conflates `EI_VERSION` with class and endianness. A valid ELF64 LE header with version 2 is labeled unsupported.
2. Truncation is checked first. A 40-byte ELF32 header yields `ELF_HEADER_TRUNCATED`, not `ELF_VARIANT_UNSUPPORTED`.
3. The two branches emit different key sets. Consumers must handle both shapes.
4. Both codes are inline literals, unlike the `RANGE_*` constants.
