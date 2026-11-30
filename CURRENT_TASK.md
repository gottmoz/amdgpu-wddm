# Current task

Branch: `research/ps5-firmware`.

Complete the deterministic ELF parser correction and refresh the metadata inventory for the 40 existing candidate extracts. Preserve source binaries and do not repeat the Ghidra batch.

## Verified in this task

- Added explicit truncated-header and unsupported-identification results.
- Added extended-numbering and section-name index validation.
- Added validated virtual-address to file-offset mapping for file-backed `PT_LOAD` segments.
- Refreshed `PS5_ELF_INVENTORY.json` with parser version 5 metadata. All 40 input hashes and executable segment hashes match the previous inventory.
- Added synthetic regressions. `python -m unittest tools.tests.test_binary_audit` passes 45 tests.
- Strata completed the ELF ident review and the narrow entry-mapping review. A broader review exceeded its input-token budget and was quarantined.
- Codex compared the entry-mapping report with the test file and corrected its unsupported coverage claim.
- Commit `b953fd295` is pushed to `research/ps5-firmware`.

## Next

1. Investigate zero Ghidra functions in the 34 PUP candidates with one bounded positive control. Do not repeat the batch.
2. Resume the PS5 and Nagi queues independently. Do not combine branches.

Keep original firmware and candidate extracts under local scratch. Do not process key material, bypass protection, or perform hardware writes.
