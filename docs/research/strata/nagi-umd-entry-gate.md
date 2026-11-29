# UMD entry gate script and compiler helper

## Scope

- Sources read: `tools/build/test-umd-entry.ps1` and `tools/build/umd-compiler.ps1`.
- `tools/build/umd-compiler.ps1` was read only to the 12k character tool limit. Its final section is truncated.
- No test command was supplied, so no run result is claimed.

## Inputs of the gate script

- `-DxvkSource` is mandatory. It names the DXVK source tree.
- `-UmdPath` is mandatory. It names the user mode DLL under test.
- `-OutputDir` is optional. The default is `<root>\scratch\build\umd-entry-test`.
- `-VsInstall` is optional. It selects the Visual Studio installation.
- `-Arch` is optional. Accepted values are `x64` and `x86`. The default is `x64`.
- `-Compiler` is optional. Accepted values are `clang-cl` and `msvc`. The default is `clang-cl`.
- `-MsvcReason` is optional in the signature but required when `-Compiler msvc`.

## Supported target architectures

- `x64` maps to the target `x86_64-pc-windows-msvc`.
- `x86` maps to the target `i686-pc-windows-msvc`.
- Both are Windows MSVC ABI COFF targets.
- clang-cl builds add `-march=x86-64-v3` and `-mtune=znver2`.

## Compiler selection helper

- `Resolve-Bc250UmdCompiler` returns the compiler path and writes `compiler.json`.
- The clang-cl path is `toolchain\llvm-23.1.4-win64\bin\clang-cl.exe`.
- A missing clang-cl file throws.
- The version text must match `clang version 23.1.4`, or the helper throws.
- The `msvc` branch throws when `-MsvcReason` is blank.
- The `msvc` branch uses `-MsvcPath` when supplied, otherwise `cl.exe` from `Get-Command`.
- `compiler.json` records compiler, path, version, arch and msvc_reason.

## Compile and run sequence

1. Save the process environment.
2. Set `TEMP` and `TMP` to the output directory.
3. Import the Visual Studio developer environment for the chosen arch.
4. Resolve the compiler and write `compiler.json`.
5. Build the header root list from the WDK um and shared directories.
6. Add the DXVK `src`, `include\vulkan\include`, `include\spirv\include` and `subprojects\dxbc-spirv` roots.
7. Assemble the base flags `/nologo`, `/std:c++20`, `/EHsc`, `/W4`, `/WX`, `/MD`, `/DNOMINMAX`, `/DWIN32_LEAN_AND_MEAN` and `/DVK_USE_PLATFORM_WIN32_KHR`.
8. clang-cl receives the shell conversion plus `/imsvc` for each header root.
9. cl receives `/external:W0` plus `/external:I` for each header root.
10. Compile `driver\umd\dxvk\umd-entry-test.cpp` into `umd-entry-test.exe`.
11. A non zero compile exit code throws `UMD entry compilation failed`.
12. Copy `-UmdPath` to `<OutputDir>\loader\amdgpu_wddm_d3d11.dll`.
13. Run `umd-entry-test.exe` with that DLL path as its single argument.
14. A non zero run exit code throws `UMD entry test failed`.
15. Restore the process environment.

## Flag conversion detail

- `/GL`, `/FC` and `/d1trimfile:*` are removed for clang-cl.
- Include roots from `INCLUDE` become system headers through `/imsvc`.
- `-Wno-system-headers` and `-Wno-missing-field-initializers` are added.
- `-Werror=ignored-attributes` and `-Werror=ignored-qualifiers` are added.
- Each source root is mapped to `.` by `-ffile-prefix-map`.

## Reproducibility helper in the same file

- `Get-Bc250ReproducibleFlags` returns compile flags `/clang:-ffile-compilation-dir=.` and `/clang:-gno-codeview-command-line`.
- It returns the link flag `/pdbsourcepath:X:\bc250-build`.
- It returns empty sets for any compiler other than clang-cl.
- The entry gate script does not call this helper.

## Toolchain helpers in the same file

- `Resolve-Bc250Toolchain` prefers `-VsInstall`, then `BC250_VS_INSTALL`, then vswhere.
- It reads the default VC toolset version file and rejects a non numeric version.
- It requires `cl.exe`, `link.exe`, `vcruntime.h` and `libcmt.lib`.
- `Set-Bc250ToolEnvironment` sets `INCLUDE`, `LIB` and `PATH` from the SDK NuGet kits and the selected CRT.
- The entry gate script does not call either helper.

## Limitation

- The gate compiles `driver\umd\dxvk\umd-entry-test.cpp`.
- That file is not among the permitted sources, so the gate implementation is not inspected here.
- The script dot sources `tools/build\common.ps1`, which is also undeclared.
- `Get-Bc250Root`, `Save-ProcessEnvironment`, `Import-VsDevEnvironment` and `Invoke-Bc250UmdCompiler` are therefore unverified.
- No claim is made about which exports are present.
- No router behavior is inferred, and no export change is proposed.
