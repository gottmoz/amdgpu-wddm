# PS5 extended-numbering parser review

## Scope

The review covers the ELF branch of `detect()` in `tools/firmware/binary_audit.py`.
The focused tests are in `tools/tests/test_binary_audit.py`.
The rejection report is `PS5_ELF_REJECTION_REPORT.json`.
No firmware binary was read. No test command was supplied.

## The rule inside `detect()`

One guard owns the extended-numbering path.
It fires when `shnum` is zero and `shoff` is nonzero.
The guard appends `ELF_EXTENDED_NUMBERING_UNSUPPORTED` and sets `valid` to false.
The guard runs before the program header and section header truncation guards.
The guard never reads the bytes at `shoff`.
Once `valid` is false, the segment loop and the section loop are skipped.
So `program_headers` stays empty and every error moves into `warnings`.

## Explicitly supported values

- `shnum == 0` with `shoff == 0`. `test_valid_elf_without_section_headers` asserts `section_header_count` is 0 and `bounds_valid` is true.
- `shnum > 0` with `shentsize == 64`. `test_truncated_program_and_section_tables` uses that shape.
- `phnum > 0` with `phentsize == 56`. `make_elf` defaults to that shape.
- Segment ranges that stay inside the file. `test_overlapping_loads_and_entry_validation` keeps `bounds_valid` true while reporting overlaps.
- Overlapping `PT_LOAD` ranges. They are reported in `overlapping_segments` and are not treated as invalid.

## Explicitly rejected values

- `shnum == 0` with `shoff != 0`. `test_extended_numbering_is_explicit` sets `shoff=120` and asserts `ELF_EXTENDED_NUMBERING_UNSUPPORTED`.
- `phentsize != 56` when `phnum > 0`. `test_invalid_header_entry_sizes` asserts `ELF_PHENTSIZE_INVALID`.
- `shentsize != 64` when `shnum > 0`. The same test asserts `ELF_SHENTSIZE_INVALID`.
- A program header table past the file size. `test_truncated_program_and_section_tables` asserts `ELF_PHDR_TABLE_TRUNCATED`.
- A section header table past the file size. The same test asserts `ELF_SHDR_TABLE_TRUNCATED`.
- A segment range past the file size. `test_invalid_segment_range_and_non_loadable_type` asserts `SEGMENT_FILE_RANGE_INVALID`.
- `ehsize != 64`. The guard emits `ELF_EHSIZE_INVALID`. No test covers it.
- `PT_LOAD` with `filesz > memsz`. The guard emits `PT_LOAD_FILESZ_GT_MEMSZ`. No test covers it.

Note that `ptype == 4` is not rejected. It is only excluded from the executable set.

## Report evidence

The JSON read returned five complete rows and one partial row.
Each complete row reports `section_header_count` 0 and an empty `error_codes` list.
Each complete row also reports `bounds_valid` true.
So `shoff` must be 0 in those files.
The extended-numbering guard never fired in the visible rows.
The visible rows show `e_type` 65048 and 65040.
`type_name` maps both to `other` because only 1, 2 and 3 are named.
The report labels these files as rejected by parser v1 and accepted by parser v2.

## Uncovered boundary cases

1. Well-formed extended numbering. A file with `shnum == 0` and a valid 64-byte section header at `shoff` is rejected without inspection. No fixture builds that file.
2. `shentsize` is unchecked when `shnum == 0`. A fixture with `shnum=0`, `shentsize=0` and `shoff=0` is accepted. No test asserts that acceptance.
3. `shoff` equal to the file size with `shnum == 0`. The guard rejects it as unsupported. No test separates that case from `shoff=120`.
4. Combined codes. No test asserts that `ELF_EXTENDED_NUMBERING_UNSUPPORTED` can coexist with `ELF_PHDR_TABLE_TRUNCATED`.
5. Downstream state. `test_extended_numbering_is_explicit` checks only the error code. It does not assert `bounds_valid` is false, `program_headers` is empty, or the missing executable segment warning appears.
6. `phnum == 0` with `shnum == 0` and `shoff != 0`. No fixture builds that shape.

## Suggested tests

Add a fixture with `shnum=0`, `shoff=64` and a valid 64-byte section header at `shoff`. Assert the code and the empty `program_headers`.
Add a fixture with `ptype=1`, `filesz=256` and `memsz=128`. Assert `PT_LOAD_FILESZ_GT_MEMSZ`.
Add a fixture with `ehsize` set to 60. Assert `ELF_EHSIZE_INVALID`.
Add a fixture with `shnum=0`, `shoff=0` and `phnum=0`. Assert the missing segment warning.

## Limitation

`PS5_ELF_REJECTION_REPORT.json` was read once and truncated at 12k characters.
Only five complete rows were inspected. The remaining rows were not opened.
No firmware binary was read, so the report values are taken as given.
