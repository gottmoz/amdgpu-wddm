# PS5 SMU evidence boundary

## Scope

This note separates public SMU source observations from PS5 evidence.
It lists documented interfaces and unidentified dump components.
No firmware match is inferred.
No firmware or hardware was accessed.

## Public SMU source observations

Source: `docs/research/bc250-smu-source-map.md`.

- The note is a historical M433 to M441 design note.
- It states that clock and voltage limits belong to that stage.
- It states that current limits require a fresh review of source, facts and evidence.
- It states that `driver/shim/bc250_smu.c` is the mailbox protocol layer.
- It states that this shim imports five AMD functions.
- It states that the shim uses generated MP1 offsets.
- It states that the shim has `caller-owner checks` and bounded response polls.
- It states that the shim performs no MMIO and no locking itself.
- It states that `driver/kmd/smu.c` is the intended native mailbox owner.
- It states that the native path has a kernel push lock, MMIO, time bindings, paired reads and stop handling.
- It states that hardware ownership transfer was still open at the recorded stage.
- It states that `driver/shim/bc250_clock.c` wraps the imported AMD DPM edit function.
- It states that this wrapper adds a local policy and a readback.
- It states that clients receive a typed KMD escape.
- It states that raw SMU message forwarding is excluded.
- It states that automatic fallback to the older instrument is excluded.
- It states that host tests cover the protocol and the owner.
- It states that those tests do not establish hardware transport.
- It states that those tests do not establish production startup acceptance.
- It states that the note does not describe PS5 firmware.

These statements describe this driver only.

## PS5 evidence

Source: `docs/research/ps5-firmware-portability.md`.

- The unit is unavailable.
- No firmware image was flashed, installed, extracted, modified or published.
- `tools/firmware/cyan_skillfish2.json` pins eight public GPU microcode files.
- The pinned commit is `2b8daaf611fbade74f26a5b58ec1defe6a02f5e0` in linux-firmware.
- The eight names are CE, ME, MEC, MEC2, PFP, RLC, SDMA and SDMA1.
- The manifest states that it holds no PSP firmware.
- It states that it holds no SMU firmware, AGESA, VCN firmware or PS5 system image.
- The Linux reading states SMC version `0x00580600` for one boot.
- It states VCN firmware version zero for the same boot.
- The survey states that a zero in that report does not establish the state of a PS5.
- The file inventory states that no full PS5 or BC-250 firmware image was identified.
- The SPI chip-register snapshots and GPU ring dumps stay immutable.
- The header check states that all eight public files passed on 2026-11-25.
- It states that the stored CRC matched the bytes after the 32-byte common header.
- Those files remain outside Git.

### Pinned public projects

- The PS5 Linux loader at `badfe48` states a PS5 payload that prepares a custom Linux bootloader.
- The PS5 Linux patches at `c8fe83a` state PS5 specific GPU, clock and screen options.
- BC5 at `0792861` states a host-written system library route with no PS5 firmware dependency.
- BC5 ADR 0012 states that the PS5 boot chain cannot run on the board.
- The survey states that this is a project position, not a measurement.
- The VCN research at `4a91ceb` states a direct VCN firmware load path.
- It states that an SMU power-up reply rejects a prerequisite.
- The survey states that these are third-party observations on a different setup.
- `docs/hardware.md` forbids VCN MMIO reads and writes because prior access wedged a unit.

## Interfaces that are documented

| Interface | Documented elements | Source |
|---|---|---|
| `driver/shim/bc250_smu.c` | Five imported AMD functions, generated MP1 offsets, `caller-owner checks`, bounded response polls | Source map |
| `driver/kmd/smu.c` | Kernel push lock, MMIO, time bindings, paired reads, stop handling | Source map |
| `driver/shim/bc250_clock.c` | Local policy, readback around the AMD DPM edit function | Source map |
| Client escape | Typed KMD escape, no raw forwarding, no automatic fallback | Source map |
| PSP path | `driver/kmd/psp.c` and `driver/shim/bc250_psp.c` loading path | Portability survey |
| SMU path | `driver/kmd/smu.c` and `driver/shim/bc250_smu.c` | Portability survey |
| Microcode header | `common_firmware_header` parse, header and payload bounds | Portability survey |
| Header fields | Eight suffixes with header version, IP and microcode version | Portability survey |

## Interfaces that are not documented

- PS5 mailbox offsets are not documented.
- PS5 command IDs are not documented.
- PS5 response formats are not documented.
- PS5 DPM tables are not documented.
- PS5 startup order is not documented.
- Numeric SMU message values are absent from both declared sources.
- Permission bits for any segment are absent from both declared sources.

## Dump components that remain unidentified

- The workspace contains SPI chip-register snapshots.
- The workspace contains GPU ring dumps.
- Neither is mapped to a named firmware component.
- No dump component is identified as PSP, SMU, AGESA, VCN or a PS5 system image.
- The survey states that the inventory found no full firmware image for Ghidra comparison.
- SMC `0x00580600` is a version field, not a component map.
- VCN version zero is a version field, not a component map.
- The eight microcode files are identified by name, size and SHA-256 only.

## Boundary statement

- No firmware match is inferred from the shared CPU and GPU lineage.
- Lineage is stated as a lead for interface study only.
- Boot security, board initialization, memory layout, firmware services and peripherals are not established.
- The BC5 route is stated as software compatibility, not firmware portability.
- Any later comparison must start from pinned source and permitted static metadata.
- A hardware experiment is outside scope until offsets and responses are documented.

## Limitations

- Both declared sources are notes and surveys, not measurements.
- Neither source contains a PS5 firmware image.
- The cited JSON and evidence files are not declared in this task, so their counts cannot be recomputed.
- The declared sources do not state SMU message values or PS5 loader memory maps.
- The implementation boundary above is bounded to the two declared sources.
