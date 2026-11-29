# PS5 memory-init evidence boundary

## Scope

Two declared sources were read. No firmware binary was read, hashed or copied. No hardware access occurred. No component identity is inferred.

## What the source map establishes

- `driver/kmd/atom_firmware.c` captures one ACPI table. It calls `AuxKlibInitialize`, `AuxKlibEnumerateSystemFirmwareTables` and `AuxKlibGetSystemFirmwareTable` with `BC250_ATOM_VFCT_ID`.
- The capture runs at `PASSIVE_LEVEL` and checks `KeGetCurrentIrql()`.
- Device identity comes from the PCI common header read through `DxgkCbReadDeviceSpace`. Bus, device and function are checked against `DevicePropertyBusNumber` and `DevicePropertyAddress`.
- Buffers come from `ExAllocatePool2` with tag `AfAB`. `AtomFirmwareRelease()` frees them.
- Failure maps to `STATUS_INSUFFICIENT_RESOURCES`, `context.Status` or `STATUS_DEVICE_CONFIGURATION_ERROR`.
- The file states plainly that nothing there writes, trains or initializes GPU or DRAM memory.
- The design note pins eight firmware binaries inside the signed driver package through `SourceDisksFiles` and `CopyFiles` at DIRID 13.
- Names and hashes live in `tools/firmware/cyan_skillfish2.json`. The public ZIP omits the binaries.
- Firmware files open from the `IoGetDriverDirectory(DriverDirectoryImage)` handle. No path override, registry override or fallback directory is accepted.
- Reparse, empty, oversized and short reads fail before firmware reaches the PSP. The read limit is 1 MiB per file.
- Host tests do not establish driver-load or deferred-install acceptance. BD-152 still needs lab install, repair and rollback checks.

## What the portability note establishes

- The local manifest pins eight GPU microcode files to linux-firmware commit `2b8daaf611fbade74f26a5b58ec1defe6a02f5e0`.
- The manifest holds no PSP firmware, SMU firmware, AGESA, VCN firmware or PS5 system image.
- The header check passed for all eight files on 2026-11-25. The stored CRC matched the bytes after the 32-byte common header.

| File suffix | Header | IP | Microcode version |
|---|---|---|---|
| CE | 1.0 | 10.1 | `0x25` |
| ME | 1.0 | 10.1 | `0x63` |
| MEC and MEC2 | 1.0 | 10.1 | `0x90` |
| PFP | 1.0 | 10.1 | `0x94` |
| RLC | 2.0 | 10.1 | `0x0d` |
| SDMA and SDMA1 | 1.0 | 5.0 | `0x34` |

- One Linux boot reports SMC `0x00580600` and VCN firmware version zero. The note states this does not establish a PS5 state.
- No AGESA or complete BIOS image was identified in the workspace.
- The older companion repository discusses a PS5 Linux loader VRAM reservation. The note labels those notes as prior art.
- BC5 ADR 0012 chooses host-written system libraries and no PS5 firmware dependency.
- VCN research reports a gated VCN path on a different setup. `docs/hardware.md` forbids VCN MMIO reads and writes.

## Supported platform differences

| Area | BC-250 local source | PS5 note | Difference that is supported |
|---|---|---|---|
| Memory bring-up | No MCLK or DRAM training appears in the two scoped files | No AGESA or BIOS image is identified | Neither side documents a memory-init routine |
| Firmware store | Eight binaries ship inside the signed driver package | The portability note cites the public Cyan Skillfish microcode manifest | The note does not establish what PS5 installs or loads |
| Firmware identity | Hashes are pinned in `cyan_skillfish2.json` | The note references that same local manifest and commit `2b8daaf` | A shared local reference list is not a PS5 firmware match |
| Load path | PSP path in `psp.c` and `bc250_psp.c` | PS5 Linux uses a console-specific loader | Both interfaces are documented, neither is proven compatible |
| System software route | Not addressed | BC5 runs host-written libraries | BC5 avoids a firmware port entirely |
| Trust chain | Header and payload bounds are checked before the PSP | PS5 loader behavior is outside the declared sources | Bound checks are local, PS5 acceptance is unknown |

## What the local dump does not establish

- No memory-init sequence, MCLK setting or DRAM training is present in either source.
- The origin of the VFCT table is not stated. The value of `BC250_ATOM_VFCT_ID` is not shown.
- The PS5 loader memory map is not read here. VRAM reservation claims stay prior art.
- SMC `0x00580600` and VCN version zero describe one boot only.
- The portability survey says its inventory did not identify a full PS5 or
  BC-250 firmware image for Ghidra comparison. This does not assert that no PS5
  PUP update files exist. This task did not inspect their containers.
- Shared CPU and GPU lineage does not establish boot security, board initialization, memory layout or firmware services.
- The SPI snapshots and GPU ring dumps are not identified as a full firmware image.

## Boundary statement

Any memory-init claim needs a declared source. Keep address and capacity claims tied to evidence. Do not read the VCN MMIO window.

## Limitation

The declared sources cover only two files and one survey page. Cited repositories and evidence paths were not opened. Memory-init behavior on either platform remains unverified.
