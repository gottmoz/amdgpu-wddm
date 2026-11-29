# PS5 parser rejection report term reconciliation

## Scope

The Strata task used only `PS5_ELF_REJECTION_REPORT.md` and
`PS5_VERSION_COMPARISON.md`. Its reconciliation quotes those reports. A separate
Codex review later checked structured metadata as listed below.

## Title versus body

The file name says rejection.
The report heading says "PS5 ELF candidate reassessment".
Neither document states a rejection count.
No candidate is described as rejected.
The recorded parser outcome is acceptance, not rejection.
The term "rejection" in the title is therefore unsupported by the body.

## Three distinct outcomes

| Outcome | Exact count in the declared reports | What the count does not mean |
|---|---:|---|
| Parser rejection | Not stated in either report | No rejected candidate is counted |
| Bounded candidate acceptance | 34 PUP candidates pass header, program table and segment boundary checks | Does not establish component identity |
| Zero Ghidra functions | 34 candidates retain zero functions | Cause is not identified |

## Parser rejection

The declared reports contain no rejection event.
The reports refresh 40 existing candidate extracts.
File sizes and SHA-256 values match the previous inventory.
No Ghidra import was repeated.
The audit used parser schema `bc250.firmware-audit/v1` and parser version 2.

## Bounded candidate acceptance

All 34 PUP candidates pass ELF header checks.
All 34 pass program table checks.
All 34 pass segment boundary checks.
Each candidate has one bounded executable `PT_LOAD` segment.
The 34 executable segment hashes are unique.
Exact SHA-256 comparison finds no identical executable segment across versions.

### Raw e_type counts

12 raw `e_type` values are `0xfe10`.
22 raw `e_type` values are `0xfe18`.
12 plus 22 equals 34.

### Entry point counts

12 nonzero entry points map to executable segments.
22 entry fields are zero.
12 plus 22 equals 34.

## Version summary reconciliation

| Update | PUP candidates | `e_type` 0xfe10 | `e_type` 0xfe18 | Nonzero mapped entries | Unique executable segments |
|---|---:|---:|---:|---:|---:|
| 11.00 | 10 | 4 | 6 | 4 | 10 |
| 11.20 | 10 | 4 | 6 | 4 | 10 |
| 11.40 | 14 | 4 | 10 | 4 | 14 |
| Total | 34 | 12 | 22 | 12 | 34 |

The version rows sum to the total in every column.
The totals match the report body counts.

## PUP table entry counts

Each update file has 33 recorded table entries.
Seven positions have identical size and SHA-256 values across all three versions.
The other 26 positions differ.
7 plus 26 equals 33.

## Gap between 40 extracts and 34 candidates

The reports refresh 40 extracts.
The reports analyze 34 PUP candidates.
Six extracts are not classified in either document.
No rejection count explains the difference.

## Zero Ghidra functions

All 34 candidates still have zero Ghidra functions.
The metadata does not identify the cause.
The report says to check saved import settings and warnings before any individual reimport.
Zero functions is separate from acceptance.
Acceptance does not imply that Ghidra produced functions.

## Identity limits

Both reports state that raw `e_type` values do not establish component identity.
Both reports state that segment hashes do not establish component identity.
Both reports state that entry IDs and hashes do not establish component identity.
No component identity is inferred here.

## Limit

The five JSON files were outside the Strata task's declared source list. The
Codex review below checks aggregate inventory, rejection and comparison counts.
It does not repeat the complete per-candidate audit.

## Codex review of structured metadata

The structured JSON reports support the recorded metadata relationships. This
review did not read the firmware binaries.

- `PS5_ELF_INVENTORY.json` has 40 rows: 10, 10 and 14 PUP candidates, plus six
  `kdata1001.bin` candidates.
- `PS5_ELF_REJECTION_REPORT.json` has 34 PUP rows. All 34 have valid bounds,
  one executable segment each, and unique executable-segment SHA-256 values.
- `PS5_SEGMENT_COMPARISON.json` contains 34 segments and zero cross-version
  matches.
- `PS5_PUP_ENTRY_COMPARISON.json` contains 99 entries, 33 per update version.

These checks support the numeric reconciliation. They do not identify any
component or explain Ghidra's zero-function result.
