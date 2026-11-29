# PS5 ELF type and mapping review

## Scope
Three declared sources were compared. No firmware bytes were read. No Sony loader behavior is claimed.

## e_type observations
- `docs/research/ps5-elf-type-crosscheck.md` reports the `0xfe10` and `0xfe18` pair from three upstream files.
- `pkg-to-anyps5/src/selfelf.rs` labels them main executable and module in a comment only.
- `OpenOrbis/create-fself/pkg/oelf/PS4Constants.go` names them `ET_SCE_EXEC_ASLR` and `ET_SCE_DYNAMIC`.
- `shadPS4` `src/core/loader/elf.h` maps `0xfe00`, `0xfe10` and `0xfe18`.
- `PS5_VERSION_COMPARISON.md` counts 12 values of `0xfe10` and 22 values of `0xfe18` across 34 PUP candidates.

## PT_LOAD permissions
- Both cross-check files state one bounded executable `PT_LOAD` segment per PUP candidate.
- `docs/research/strata-ps5-elf-mapping-crosscheck.md` records a permissions field. No source names the permission bits.

## Entry point mapping
- Twelve PUP entry values are nonzero and map inside their executable segment.
- Twenty-two entry values are zero. They map because all 34 segments start at virtual address zero.
- The version table shows 4 nonzero mapped entries per update, totaling 12.

## Limit
Permission values are absent from all three sources. Role assignment from `e_type` is unsupported.
