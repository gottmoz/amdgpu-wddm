# Findings and open questions

## Verified observations

- The repository builds its KMD through `driver/kmd/build.ps1`. `-CompileOnly` compiles and links without catalog creation, signing, or deployment.
- The installed Windows kit has the 10.0.26100.0 kernel headers and libraries. The build used local directory junctions under `D:\BC250-Development\toolchain\nuget` to point at that installed kit. CI will use pinned NuGet packages instead.
- Strata's local API exposes model `qwen3.8-flash-next-q2_0`, a 131072-token context and OpenAI-compatible tool calls. Its server is an owned background instance under profile `launch-q2_0-128k`.
- Ghidra 12.1.4 is installed at `D:\Tools\ghidra_12.1.4_PUBLIC`. `analyzeHeadless.bat` successfully analyzed our unsigned KMD and deleted the temporary project. No PS5 image has been analyzed.
- Visual Studio 2022 Community and Visual Studio 18 BuildTools are installed. `vswhere` selects BuildTools 18.3.2 for the local build. Python 3.14.3, PowerShell 7.6.9 and Git 2.53.0 are available. LLVM tools are absent from PATH.
- The workspace scan found SPI chip-register dumps and GPU ring dumps under `evidence/`. It did not identify a complete PS5 or BC-250 firmware image suitable for Ghidra analysis.
- `tools/firmware/inspect_headers.py` verified header bounds and CRC for all eight manifest-pinned public microcode files. The formats are gfx 1.0, RLC 2.0 and SDMA 1.0. See `docs/research/ps5-firmware-portability.md` for versions and limits.
- `driver/shim/bc250_psp.c` checks bounds and the supported RLC layout before splitting MEC and jump-table payloads. It does not establish compatibility with a PS5 firmware container. See `docs/research/psp-loader-boundaries.md`.
- `driver/kmd/atom_firmware.c` captures an ACPI VFCT table. The scoped source review found no DRAM training in that file or in `docs/design/firmware-driver-store.md`. See `docs/research/bc250-memory-init-source-map.md`.
- `docs/design/startup-clock-ownership.md` is a historical M433 to M441 design note. Its numeric SMU policy is not the current operating limit. See `docs/research/bc250-smu-source-map.md` and `docs/hardware.md`.

## Hypotheses and research leads

- `docs/research/gfx1013-isa-leads-ps5-decoders.md` contains source leads for PS5 decoder work. It is a lead, not evidence that PS5 firmware can run on the BC-250.
- The feasibility of porting PS5 system software has not been established. Check boot chain, trust/signature requirements, firmware interfaces, GPU microcode and memory topology with primary sources and permitted static artifacts.

No new hardware fact is asserted here. Use `docs/facts/data/*.yaml` for measured claims.

## PS5 local dump analysis (2026-11-26)

- User-provided PUP files and `kdata1001.bin` are inventoried with SHA-256 in `PS5_DUMP_INVENTORY.json`. Acquisition provenance is unknown. Original files were not modified.
- The three named PUP files have 33 table entries each and no out-of-bounds entry. Seven corresponding entries have identical packed hashes across all three versions.
- Ghidra 12.1.4 imported 40 bounded ELF64 x86-64 files. It reported one function in each of six ELF candidates from `kdata1001.bin`, and zero functions in the 34 PUP-contained ELF candidates. This is a tool result, not a full component inventory.
- No full PUP entry SHA-256 matches public Cyan Skillfish microcode. Nested component identity remains unknown. No PSP, SMU, GPU microcode, memory-init or platform-init component is confirmed.
- Full report: `docs/research/ps5-dump-static-analysis.md`. Scratch inputs, hashes, projects and logs remain under `D:\BC250-Development\scratch\ps5-ghidra`.

## ELF parser refresh (2026-11-30)

- Parser version 5 audited the 40 existing bounded ELF extracts. It found no parser bounds errors.
- Every candidate is x86-64 and has one file-backed executable `PT_LOAD` segment. Every entry point maps to a file offset inside that segment.
- The audit found 22 raw `e_type` values of `0xfe18`, 12 of `0xfe10`, and six values of `ET_EXEC`.
- All 40 file hashes and executable segment hashes are distinct. The refreshed report preserves prior Ghidra function counts.
- The 34 PUP segment hashes exactly match the comparison report. No exact cross-version segment hashes match.
- The test suite passes 35 synthetic regressions. It does not establish Sony loader behavior or component identity.
- Strata's ident and entry-mapping reviews passed doclint. A broader follow-up exceeded its input-token limit and was quarantined.
- Codex cross-checked the entry-mapping note against the tests and revised its unsupported coverage claim.
