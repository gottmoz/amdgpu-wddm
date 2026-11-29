# Ghidra bounds review

## Successful imports
- The status file reports 40 successful imports and no repeat of the batch.
- Two samples were imported twice on 2026-11-27 for targeted metadata reports.
- The older static report says the ELF batch is in progress. The Ghidra status file records 40 successful imports, so that older status text is stale.
- Its logs and inventories stay in scratch outside Git, so per-file counts are unverifiable here.

## Executable mappings
- Six EXEC files report one function each.
- The other 34 report zero functions despite executable load segments.
- The PUP 11.00 candidate maps an executable block at 0x0.
- The kdata1001.bin control maps an executable block at 0x400000.

## Entry-point evidence
- PUP e_entry 0x70 is mapped, with no function at or containing it.
- Ghidra reports zero external entry points for that sample.
- kdata e_entry 0x400200 is mapped, with no function there.
- Ghidra reports one external entry point at 0x400080 for the control.
- Ghidra entry lists differ from ELF e_entry values in both samples.

## Unresolved PT_NOTE warnings
- The PUP log reports a failed note parse at 0x173ed8.
- Two PT_NOTE ranges are bounded: 0x173ed8 length 0x24 and 0x1748c4 length 0x48.
- The first 12 bytes of each range do not fit a standard note of that length.
- No cause is assigned.

## Not established
- Component identity or role.
- Valid instruction content in mapped bytes.
- The reason for the zero function count.
- Whether the x86-64 language matches the PS5 ABI.

## Follow-up
Metadata only. Compare the two declared PT_NOTE lengths with the 12-byte note headers already read. No rerun and no forced disassembly.
