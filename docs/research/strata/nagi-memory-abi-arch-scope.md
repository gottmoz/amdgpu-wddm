# Nagi memory allocation ABI architecture scope

## Scope

- Three sources were read in full.
- The gate script is `tools/build/test-umd-memory-allocation-abi.ps1`.
- The headers are `driver/umd/dxvk/engine-memory-allocation.h` and `driver/umd/dxvk/engine-abi.h`.
- The C++ test file is outside the permitted source types.

## Selected architecture behavior

- `-Arch` accepts only `x64` and `x86`.
- The default value is `x64`.
- One value is used for the whole run.
- That value reaches `Import-VsDevEnvironment` and `Get-Bc250HostTestFlags`.
- No loop over both architecture values appears in the script.
- `-Compiler` accepts `clang-cl` and `msvc`.
- `clang-cl` is the default compiler.
- The script passes `-MsvcReason` to `Resolve-Bc250UmdCompiler` without validating it here.
- `-MesaSource` is mandatory.
- `-OutputDir` defaults to `scratch\build\umd-memory-allocation-abi` under the resolved root.

## Files the script compiles

- The script compiles one translation unit.
- That file is `driver/umd/dxvk/engine-memory-allocation-abi-test.cpp`.
- The output binary is `memory-allocation-abi-test.exe` in the output directory.
- The script does not name `engine-memory-allocation.h` on the command line.
- Mesa roots are added as include search paths.
- Those roots are `<MesaSource>\include` and `<MesaSource>\src\amd\vulkan`.
- The script throws when `radv_bc250_memory.h` is absent from the Mesa source.
- Visible flags are `/nologo`, `/std:c++20`, `/EHsc`, `/W4`, `/WX`, `/MD`, `/DNOMINMAX` and `/DWIN32_LEAN_AND_MEAN`.
- `/WX` makes warnings fatal.
- The script runs the binary and throws on a non-zero exit code.
- The script comment states that `compiler.json` is written into the output directory.

## Does one invocation compare x86 with x64

- No.
- One invocation selects one architecture.
- It compiles one binary and runs it once.
- A cross-architecture comparison needs two invocations with different `-Arch` values.
- Each invocation resolves its own compiler and environment for its selected architecture.

## Header behavior recorded from the shell declaration

- `engine-memory-allocation.h` is a revision 1 copy of Mesa's `radv_bc250_memory.h`.
- The declared branch is `t38/bd309-memory-allocation-hosted`.
- The query name is `bc250GetMemoryAllocation`.
- The revision constant is `1`.
- `kMemoryAllocationCpuMapped` is `0x1`.
- The struct has five members and a 24 byte static assertion.
- The members are revision, size, allocation, flags and bytes.
- The header comment says the ICD answers the query through `vk_icdGetInstanceProcAddr` with a NULL instance.
- A missing query returns NULL, and the shell then offers engine resources as hints only.
- Documented results are `VK_SUCCESS`, `VK_ERROR_FEATURE_NOT_PRESENT` and `VK_ERROR_INITIALIZATION_FAILED`.

## Engine ABI requirement

- `engine-abi.h` sets `kRequiredEngineAbi` to `0x00010004`.
- That value is ABI 1.4.
- A static assertion requires major 1 and minor at least 4.
- `compatible_engine_abi` requires an equal major and a minor not below the shell value.
- The header includes `ddi/bc250_dxvk_engine.h`, which is not a declared source.
- The gate script does not name `engine-abi.h` in its compile command.

## Why the test requests Mesa sources

- The shell declaration is `engine-memory-allocation.h`.
- The script adds Mesa include roots and requires the Mesa source tree for its separate host test.
- The C++ test source is outside the permitted scope, so this review cannot verify which Mesa header it includes or the exact assertions.
- The script's Mesa requirement is not evidence that the production shell builds against Mesa headers.

## Limitations

- `engine-memory-allocation-abi-test.cpp` is not a permitted source.
- No field-level assertion of that test can be claimed.
- `common.ps1` and `umd-compiler.ps1` are dot sourced but undeclared.
- Helper behavior for environment import and flag building is unverified.
- No execution was performed, so runtime compatibility is not claimed.
- The declared sources show no architecture-specific layout assertion inside the gate script.
