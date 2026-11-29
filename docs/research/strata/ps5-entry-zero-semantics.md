# PS5 e_entry zero semantics

## Scope

- Three declared sources were read: `tools/firmware/binary_audit.py`, `tools/tests/test_binary_audit.py`, and `PS5_ELF_INVENTORY.json`.
- No loader code, hardware, or firmware bytes were touched.

## How e_entry is read

- `detect` parses the header only when the file starts with `\x7fELF` and bytes 4 and 5 are `02 01`.
- `entry` is unpacked as a 64-bit little-endian field at header offset 24.
- No entry rule exists for ELF32 or big-endian files.

## How entry zero is validated

- `execs` is built from segments with type 1, flag bit 1, nonzero `filesz`, and a bounded file range.
- `entry_map` is the first exec segment where `vaddr <= entry < vaddr + filesz`.
- `entry_valid` is set to `entry_map is not None`.
- There is no branch for `entry == 0`.
- Zero entry is accepted when a segment starts at virtual address 0 and has nonzero `filesz`.
- Zero entry is reported invalid when every exec segment starts above 0.
- The mapping test uses `filesz`, not `memsz`.
- An entry inside the zero-initialized tail of a segment is therefore reported invalid.
- Entry status is reported even when `bounds_valid` is false.
- The only entry warning text is `entry point is outside file-backed executable PT_LOAD`.
- When no exec segment exists, that warning appears together with the segment warning.
- No error code or warning names entry zero.

## How the inventory reports it

- The code emits the keys `entry` and `entry_valid`.
- The inventory emits `entry_point` and `entry_point_mapped`.
- The declared code does not produce those two inventory key names.
- The inventory field naming is therefore not traceable to the declared parser.

## Counts visible in the declared inventory

- The read of `PS5_ELF_INVENTORY.json` stopped at the 12k character limit.
- Six candidates are visible in the returned text.
- Four show `entry_point` 0 and two show 112 or 128.
- Every visible candidate has one executable segment with `virtual_address` 0.
- Every visible candidate reports `entry_point_mapped` true and `error_codes` empty.
- The full candidate count is not recomputable from the returned text.

## Does the evidence prove sentinel semantics

- No. Sentinel semantics are not established by these sources.
- The parser treats 0 as an ordinary address and validates it by range.
- The mapping result follows from segment `vaddr` being 0, not from a documented entry convention.
- No declared source defines a loader entry contract.
- `e_type` 0xfe10 and 0xfe18 are labeled `other` because the type map covers only 1, 2 and 3.
- That type label carries no entry meaning in the declared code.
- Console loader behavior is not inferred here.

## Missing metadata test

- The tests cover entry validity only for entry `0x500000` outside two segments.
- No fixture sets `entry=0`.
- Missing test: a fixture with `entry=0` and a PT_LOAD at `vaddr=0` asserting `entry_valid` is true and the entry warning is absent.

## Limits

- The parser source was truncated at 12k characters, so the cache and CLI layers were not read.
- The inventory text was truncated, so per-candidate totals were not recomputed.
- Entry zero acceptance is a geometric result, not a semantic classification.
