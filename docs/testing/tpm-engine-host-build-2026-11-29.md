# TPM engine host build result

## Scope

This host-only build validates the TPM engine archive, its UEFI link probe, and its host test.
It does not access the physical TPM, install a driver, or modify firmware.

## Inputs

| Input | Identity |
| --- | --- |
| libtpms | `165c303ccc4784fb3d8cadbb3d71205641ba380b`, version 0.11.0 |
| OpenSSL | 3.5.9 archive, SHA-256 `603F5602E2EEF00D77FBD429D34DCD5822BB301757A1BC9CDB24C670F1EB859A` |
| llvm-mingw | 20261020 UCRT x86_64, archive SHA-256 `FD5462B7F5D93B2FF981FCD3F9C7E427E47F3203C64EA91C27BCC444EEBD74CD` |
| LLVM | Clang 23.1.4, commit `7a941dfb2877a0b8cf30323fefa85ad019e0b0f5` |
| Perl | Git for Windows Perl 5.38.2 with isolated CPAN modules |

The Perl preflight loaded `ExtUtils::MakeMaker`, `Pod::Usage`, `Pod::Text`, `Locale::Maketext::Simple`, and `IPC::Cmd`.
CMake 4.1.2 and Ninja 1.12.1 were available through Visual Studio Build Tools 2026.
Meson was absent from the active Python environment, and this build recipe does not use it.
Windows SDK 10.0.26100.0 was present, but the TPM engine recipe does not use the SDK or WDK.

## Build correction

The clean libtpms checkout contains `tpm_library.h.in` but no generated `tpm_library.h`.
The build script now reads the version from `configure.ac` and substitutes the three version fields.
It writes the generated header beneath the build output and leaves the source checkout clean.
The TPM sources use both direct and prefixed include names, so the build adds both include roots.
The script compares the full 40-character libtpms commit and rejects a mismatched pin before compilation.

## Result

The build script exited with code 0 from the clean pinned libtpms checkout.
Its archive symbol validation resolved all references and found no duplicate definitions.
The UEFI link probe used x86-64 COFF and measured 2,203,648 bytes with the engine.
The empty probe measured 2,048 bytes.

| Output | Size | SHA-256 |
| --- | ---: | --- |
| `tpm_engine.lib` | 9,246,976 bytes | `0E25BE76619752A9123FFD2284FA53BCCFA39C9B8AE1182EFA12F265EE381B65` |
| `size_probe.efi` | 2,205,696 bytes | `D6495647959A543430B069E34DF7D93143765BF565622BE88B83113D691D7DEC` |
| `size_probe_empty.efi` | 2,048 bytes | `EC9AC12DF8114F2BA27C9177211342259BDCF6AAF5F0670FAA8677978C7F9573` |
| `engine_test.exe` | 2,224,128 bytes | `59C9F0B49D5C057407A68598ED29B4F6FBB1C6A24B47C55E61CE7F1F536F9538` |

The host test passed with no failed assertions.
Three mutation cases returned the expected nonzero test result.
The outputs and complete build log remain outside Git under `scratch/sup010-tpm-engine-auto`.

## Limits

This result verifies host compilation, linking, and the host test only.
It does not establish TPM firmware behavior, UEFI boot behavior, or hardware compatibility.
