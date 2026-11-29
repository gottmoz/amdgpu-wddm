# PS5 Ghidra single control candidate

Scope: one candidate is selected for a possible single-file Ghidra configuration control.
Only the three declared sources were read. No Ghidra run was performed. No component identity is claimed.

## Selected candidate

Exact candidate name: `1100_PS5UPDATE1.PUP_offset_13b11295.elf`

- Source container: `1100_PS5UPDATE1.PUP.dec`
- Recorded source offset: 330371733, shown as `0x13b11295`
- File size: 1526028 bytes
- File sha256: `84e76cb5415093eb61212d621f7144e376dc3539c4131fa7dc2987677210f5f3`
- Saved Ghidra log sha256: `9f667dad3ee458ae881b39ed1e924babefa82a50024c62595c9defc2e7955731`

Reason for the choice: it is the only PUP candidate with a targeted Ghidra entry report and a saved log hash.
The status file treats it as the PUP representative. The kdata file is a positive control, not a PUP candidate.

## Mapped entry evidence

| Field | Inventory value | Ghidra status value |
|---|---|---|
| e_type | 65040, shown as `0xfe10` | `0xfe10` |
| e_entry | 112, shown as `0x70` | `0x70` |
| entry_point_mapped | true | mapped in executable memory |
| Ghidra functions | 0 | 0 |
| Ghidra external entry points | not in inventory | 0 |

Supporting notes:

- Ghidra maps `0x70` inside executable memory.
- No function starts at or contains that address.
- The external entry point list does not match the ELF entry value.
- The candidate is one of 4 nonzero mapped entries in the 11.00 set.

## Executable segment evidence

| Segment field | Value |
|---|---|
| index | 0 |
| file_offset | 16384 |
| virtual_address | 0 |
| file_size | 985772 |
| memory_size | 985772 |
| flags | 1 |
| zero_initialized_bytes | 0 |
| segment sha256 | `b5e270bd1999a527c2aa21ade49a973688be901fa9daa38f64a4a6f1633b9880` |
| entropy | 7.99763 bits per byte |

Supporting notes:

- One bounded executable `PT_LOAD` segment is declared.
- Declared and validated executable bytes match at 985772.
- Bounds are valid and error codes are empty.
- Ghidra reports one executable block at `0x0`.
- Entropy does not identify compression, encryption or instruction content.

## One setting or warning to inspect

Primary warning: the failed ELF note parse at file offset `0x173ed8`.

- Two `PT_NOTE` ranges exist in this candidate.
- Entry 9 covers offset `0x173ed8` with length `0x24`.
- Entry 13 covers offset `0x1748c4` with length `0x48`.
- Both file ranges are bounded.
- The first 12 bytes of each range do not fit the declared segment length.
- The status file states this does not explain the zero function count.

Secondary setting to inspect: the saved batch script sets no explicit processor, compiler specification or analyzer options.

- It uses Ghidra 12.1.4 with `-analysisTimeoutPerFile 120` and `-max-cpu 4`.
- The log shows language `x86:LE:64:default:gcc`.
- That confirms language selection only. It does not confirm the correct PS5 ABI.
- The batch deletes each temporary project, so no saved project exists for reinspection.

## Control design note

A single-file control can compare two settings on this one candidate.

1. Keep the default language and compiler from the saved log.
2. Change only one analyzer or entry handling option.
3. Record function count, external entry points and the note warning.

The kdata control shows that the same language can find one function. It does not explain the PUP result.

## Limits

- The inventory read was truncated before the last candidate rows.
- The selection does not depend on the unread rows.
- `PS5_SEGMENT_COMPARISON.json`, `PS5_PUP_ENTRY_COMPARISON.json` and `PS5_SEGMENT_HASH_AUDIT.json` were not declared and were not read.
- Segment hashes are distinct. They do not establish component identity.
- No disassembly is justified by executable flags alone.
