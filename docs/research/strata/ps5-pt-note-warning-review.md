# PT_NOTE boundary warning review

## Scope

This review traces PT_NOTE boundary warnings to their source.
It separates parser error codes from Ghidra log warnings.
No binary was re-imported. No component identity is inferred.

## Parser error codes

`detect()` in `tools/firmware/binary_audit.py` appends codes to the local `errors` list.
Header codes are `ELF_EHSIZE_INVALID`, `ELF_PHENTSIZE_INVALID` and `ELF_SHENTSIZE_INVALID`.
Table codes are `ELF_PHDR_TABLE_TRUNCATED` and `ELF_SHDR_TABLE_TRUNCATED`.
Range codes are `SEGMENT_FILE_RANGE_INVALID` and `PT_LOAD_FILESZ_GT_MEMSZ`.
`ELF_EXTENDED_NUMBERING_UNSUPPORTED` covers `shnum == 0` with a nonzero `shoff`.
Each code sets `valid` to false.
Only then does `warnings.extend(errors)` move the codes into `warnings`.
The result field `bounds_valid` reports that state.
The declared parser version is `PARSER_VERSION = 2` with schema `bc250.firmware-audit/v1`.

## Parser note handling

The program header loop unpacks each entry as `typ, flags, off, va, _, filesz, memsz, _`.
`bounded` is true only when `off` and `filesz` stay inside the file.
The `filesz > memsz` check applies only when `typ == 1`.
No branch tests `typ == 4`.
The parser never reads the note body.
It never reads `namesz` or `descsz`.
So no parser code can report a malformed note.
There is no note warning string in `detect()`.
Every program header is still stored in `program_headers` with its `type`, `offset` and `filesz`.

## Parser warnings

Two warning strings exist in `detect()`.
They are `no file-backed executable PT_LOAD segment` and `entry point is outside file-backed executable PT_LOAD`.
Neither mentions notes.

## Ghidra recorded warning

`GHIDRA_ANALYSIS_STATUS.md` states that the original PUP log reports a failed ELF note parse.
The same file names two `PT_NOTE` ranges for the PUP sample.
Entry 9 uses offset `0x173ed8` and length `0x24`.
Entry 13 uses offset `0x1748c4` and length `0x48`.
The status file calls both file ranges bounded.
That matches the parser definition of `bounded`.
The status file also states that the first 12 bytes of each range do not fit the declared length.
That statement is a manual log observation.
It is not a parser output.

## Separation

| Item | Source | Meaning |
|---|---|---|
| `SEGMENT_FILE_RANGE_INVALID` | `detect()` in `tools/firmware/binary_audit.py` | Parser error code. It sets `bounds_valid` to false. |
| `no file-backed executable PT_LOAD segment` | `detect()` | Parser warning. It is emitted when `execs` is empty. |
| failed ELF note parse | Ghidra log quoted in `GHIDRA_ANALYSIS_STATUS.md` | Recorded loader warning. The parser does not produce it. |

The note warning is external to the deterministic parser.
`PS5_ELF_REJECTION_REPORT.md` reports that all 34 PUP candidates pass header, program table and segment boundary checks.
So the parser did not flag these files.
The Ghidra note warning appears only in the Ghidra log.
The status file states that the note warning does not explain the zero function count.

## Test coverage

`tools/tests/test_binary_audit.py` contains eight tests.

- `test_valid_elf_without_section_headers`
- `test_invalid_header_entry_sizes`
- `test_truncated_program_and_section_tables`
- `test_invalid_segment_range_and_non_loadable_type`
- `test_overlapping_loads_and_entry_validation`
- `test_extended_numbering_is_explicit`
- `test_entropy_cli_and_hash_range_validation`
- `test_cache_parser_version_invalidation`

`make_elf` defaults to `ptype=1`.
Only `test_invalid_segment_range_and_non_loadable_type` sets `ptype=4`.
That test asserts `validated_executable_bytes` equals 0.
It does not assert any warning.
No test writes a note body.
No test sets a note length mismatch.
So the note path is untested.

## Bounded follow-up

Add one fixture with `ptype=4`, `filesz=0x24`, and a note body where `namesz + descsz + 8` exceeds `filesz`.
Then assert whether `detect()` reports a note code.
The expected current result is no code.
No `typ == 4` branch exists.
This is one test. It does not re-import binaries.

## Limitations

- The read of `tools/firmware/binary_audit.py` stopped at 12k characters. The cache and CLI sections after `cached_detect` were not inspected.
- `PS5_ELF_REJECTION_REPORT.json` and `PS5_ELF_INVENTORY.json` are cited but not declared as sources. Per-candidate note records cannot be recomputed.
- Ghidra log files are not declared sources. The note warning is quoted, not read.
- The two `PT_NOTE` offsets come from `GHIDRA_ANALYSIS_STATUS.md` only.
