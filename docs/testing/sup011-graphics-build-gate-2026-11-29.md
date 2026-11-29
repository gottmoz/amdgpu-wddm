# SUP-011 graphics build gate - 2026-11-29

## Verified result

The tester.39 development manifest was checked without changing the official
manifest. Its first plan included 54 rows. All provenance and safety gates
passed after fetching the missing public DXVK base and the pinned
`dxbc-spirv` source commit. The plan correctly identified two additional DXVK
fix commits, BD-327 (`744e178a…`) and BD-330 (`b4604c27…`), which are not in the
pinned DXVK row at `4a6c0c02…`. Those rows were excluded from a separate
46-row graphics-core scratch manifest. No official release manifest or source
pin was changed.

The 46-row manifest's persisted plan gate report records PASS for commits,
publication, attribution, compiler, state history and containment. This is a
plan result only. It does not establish that compilation succeeded.

## Build attempt and blocker

An actual host-build invocation was made in a separate scratch output. The
release script refused to start compilation because its KMD rows require
`BC250_UMD_SOURCE` and `BC250_UMD_BUILD` for the exact Zink UMD source commit
`64c082d37c48de149cd90a1e9e308ee3250ee26f` and a configured build containing
`compile_commands.json`.

Existing configured Mesa builds point to other source revisions, so they are
not valid substitutes. No compilation started and no KMD artifact was
produced. Existing Mesa worktrees were left unchanged.

## Reproduction inputs

All files and builds below are local scratch data outside Git:

- `D:\BC250-Development\scratch\sup011-graphics-dev-manifest.json`
- `D:\BC250-Development\scratch\sup011-graphics-dev-plan-final\gates.json`
- `D:\BC250-Development\scratch\sup011-graphics-core-manifest.json`
- `D:\BC250-Development\scratch\sup011-graphics-core-plan2\gates.json`
- `D:\BC250-Development\scratch\sup011-graphics-core-build\release-report.json`
- DXVK checkout: `D:\BC250-Development\scratch\sup007-dxvk-pinned`
- Pinned `dxbc-spirv` checkout: `D:\BC250-Development\scratch\fork-sync-2026-09-30\engines\dxbc-spirv`

The official tester.39 manifest was not edited. The scratch core manifest
retains the applicable containment mappings for included rows and explicitly
omits the DXVK and D3D11 rows whose required DXVK fixes are absent from the
selected source pins.

## Next step

Prepare and configure Mesa at the exact Zink row commit, then confirm the
source HEAD and build database before retrying the gated build. Keep the
46-row development manifest separate from official release work. Resolve the
DXVK source/fix mismatch independently before restoring its excluded rows.

No hardware installation, firmware write or original firmware processing was
performed.
