# PS5 and PSP interface boundary note

## Scope

Two declared sources were read. They are `docs/research/psp-loader-boundaries.md` and `docs/research/ps5-elf-type-crosscheck.md`.
No firmware bytes were read. No hardware access occurred.
No keys, signatures or protected payload contents are discussed here.

## Layer 1. Documented format handling

This is what the declared sources state about file format handling.

### BC-250 PSP shim, `bc250_fw_locate()`

Evidence is `driver/shim/bc250_psp.c` and `driver/shim/include/amdgpu_ucode.h`.

- Minimum file size equals `sizeof(struct gfx_firmware_header_v1_0)`. Out-of-range IDs and NULL pointers are rejected.
- `size_bytes` must equal the caller-supplied `file_size`. The shim checks this instead of trusting the caller.
- The order `header_size_bytes <= ucode_array_offset_bytes <= file_size` is checked.
- `ucode_size_bytes` must be nonzero. It must also be at most `file_size - array_offset`.
- RLC_G is accepted only when `header_version_major == 2`, `minor == 0`, and `header_size_bytes >= sizeof(struct rlc_firmware_header_v2_0)`.
- Later RLC minor versions are rejected. Partial loading is not performed.
- `crc32`, `ip_version_*`, `ucode_version` and `ucode_feature_version` are not checked.
- MEC jump tables require gfx header `major == 1`. Bounds are `jt_size != 0`, `jt_size <= ucode_size/4`, and `jt_offset <= ucode_size/4 - jt_size`.
- CP_MEC1 and CP_MEC2 use `array_offset` with size `ucode_size - jt_size*4`.
- CP_MEC1_JT and CP_MEC2_JT use `array_offset + jt_offset*4` with size `jt_size*4`.
- SDMA0, SDMA1, CE, PFP, ME and RLC_G use the whole `ucode_size` at `array_offset`.
- The header slice defines only common, gfx v1.0, rlc v2.0 and sdma v1.0 structures.
- `le32_to_cpu` and `le16_to_cpu` are identity macros.

### Public SCE ELF tooling

- `elf_type` returns the raw little-endian u16 at offset 0x10. No branch on 0xfe10 or 0xfe18 appears in the fetched file.
- OpenOrbis defines `ET_SCE_EXEC_ASLR = 0xFE10` and `ET_SCE_DYNAMIC = 0xFE18`.
- shadPS4 defines `ET_SCE_EXEC = 0xfe00`, `ET_SCE_DYNEXEC = 0xfe10` and `ET_SCE_DYNAMIC = 0xfe18`.
- shadPS4 `IsElfFile` accepts 0xfe00, 0xfe10 and 0xfe18. It also requires x86-64 and specific OS ABI fields.
- shadPS4 `GetMachine` accepts only `EM_X86_64`.
- pkg-to-anyps5 defines `SELF_MAGIC_PS4` and `SELF_MAGIC_PS5`. It defines `PT_SCE_VERSION = 0x6fff_ff01`.
- The same tool states that it rejects encrypted or compressed SELF segments. It zeroes `e_shoff`, `e_shentsize`, `e_shnum` and `e_shstrndx`.

## Layer 2. PS5 platform behavior

This is what the sources do not establish.

- The numeric pair 0xFE10 and 0xFE18 appears in three public tools. That is a shared convention, not a platform rule.
- The pkg-to-anyps5 comment calls 0xFE10 a main executable and 0xFE18 a module. It is a comment, not enforced code.
- OpenOrbis calls 0xFE10 an ASLR exec type. shadPS4 calls it a DYNEXEC type. The gap blocks a semantic conclusion.
- The OpenOrbis file is titled `PS4Constants.go`. It states no PS5 scope.
- shadPS4 is a PS4 emulator implementation. Its mappings do not describe a Sony loader.
- No official loader specification appears in either declared source.

## Local candidate counts

- The refreshed inventory states 40 rows. 34 are PUP candidates and six are `kdata1001.bin` candidates.
- The 34 PUP rows hold 12 values of 0xFE10 and 22 values of 0xFE18. 12 + 22 = 34.
- Each PUP candidate has one bounded executable PT_LOAD segment. All 34 segment hashes are unique.
- Twelve entry points are nonzero and map into executable segments. The other 22 entry fields are zero.
- These are value matches. They do not establish component roles.

## Boundary separation

| Claim | Source type | Status |
|---|---|---|
| Header size and offset bounds are checked | Shim code note | Documented format handling |
| MEC split offsets are defined for gfx v1.0 | Shim code note | Documented format handling |
| CRC32 is not checked | Shim code note | Documented gap |
| 0xFE10 and 0xFE18 are SCE ELF values | Public tool constants | Documented format handling |
| PS5 microcode uses the gfx common header | Hypothesis | Not established |
| PS5 PSP ring semantics match `psp_v11_0_8.c` | Hypothesis | Not established |
| e_type identifies a component role | Inference | Not established |
| PS5 RLC headers are v2.0 | Hypothesis | Not established |

## Unanswered interface requirements

1. Container framing. Whether PS5 microcode uses the gfx common header or a PSP TA container.
2. Header version acceptance. Which gfx major and minor values the shim must accept for PS5 files.
3. RLC header shape. Whether PS5 RLC headers are v2.0 or a later minor with restore-list, IRAM or DRAM images.
4. PSP IP compatibility. Whether the PS5 PSP matches the imported `psp_v11_0_8.c` ring and wait semantics.
5. Jump table semantics. Whether PS5 firmware carries MEC jump tables with v1.0 behavior.
6. Integrity field handling. Whether `crc32` must be checked before transfer.
7. Endianness guarantee. Whether PS5-sourced blobs are guaranteed little-endian.
8. Segment table shape. Whether PS5 microcode exposes one PT_LOAD segment or several.
9. Section header policy. Whether the shim must preserve fields that `unwrap` zeroes.
10. Machine and ABI gating. The shim does not check machine or OS ABI fields. shadPS4 does.
11. Magic handling. `SELF_MAGIC_PS4` and `SELF_MAGIC_PS5` are defined. No shim rule is stated.
12. Optional program types. `PT_SCE_VERSION` is defined. No shim handling rule is stated.
13. Non-plain segment policy. The shim has no stated rule for segments that a tool rejects.

## Limitations

- The declared sources are shim code notes and public tool constants. Neither is a Sony specification.
- The cited inventory files are not declared in this task. Their per-row values cannot be recomputed here.
- Every PS5 item above is a hypothesis. None is measured.
- This note stops at the interface boundary. It does not describe loader execution or payload content.
