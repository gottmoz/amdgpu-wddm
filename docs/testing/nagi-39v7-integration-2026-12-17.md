# Nagi 39v7 integration baseline (2026-12-17)

This development branch starts at upstream release v0.7.216.119-tester.39v7
(eaa04353f5a9383e7d8dd3d42bd37495c79b5d61). The existing RC5 and build-CI
branches remain intact. There were 452 release-side commits and 16 RC5-side
commits at comparison time; carrying over the RC5 tree wholesale is not the plan.

## Test matrix

| Check | Result | Scope |
| --- | --- | --- |
| Official archive SHA-256 and embedded manifest | 159/159 size and SHA-256 checks match; package identifies as 40.7.216.119 | Official ZIP only, no execution |
| Packagecheck before migration | 38 passed, 6 skipped | Offline fixtures |
| Malformed explicit BUILDINFO files array | Reproduced acceptance on 39v7; rejected after port of deddd150e | Missing and empty legacy hashes still warn |
| Packagecheck after migration | 39 passed, 6 skipped | Offline fixtures |
| Release checker | 27 passed | Offline fixtures |
| KMD PE gate | 7 passed | Offline fixtures |
| DDI table versions | 11 passed, 1 skipped | Includes inherited-slot-order negative control from 724d3b956 |

This is a source and package-validation baseline. No rebuilt graphics driver,
signed package, physical graphics run, firmware or boot changes are claimed.
The official archive hash checked was
adc2fb7597333f2bd23ff1f685cfa1f155933977d1290a8b0d6d5b97651ed2c9.

## Pinned Mesa source check

The exact release pins are staged on D:. Comparing
src/vulkan/util/vk_wddm2_dispatch_table_gen.py at each exact revision confirms
that the generated not-supported fallback is already declared
static NTSTATUS APIENTRY in all three trees:

- Hosted x86 and x64: 46464220f6110228b3e81b2a16d3031d1a21d1e6
- Standalone WoW64 x86: 22ca648dc0fd9e667be26d6506ad061bd249d733
- Standalone x64: 735969fe5b3e786038c6635252e1036dd63d68e7

The older E33 experiment lacks the qualifier in this release tree, but E33
is not the active source lane. RC5 b6022c919 should not be reapplied to the
released Mesa paths. This is a pinned-source conclusion; no binary ABI
or byte-for-byte rebuild claim is made.

## Next bounded work

1. Compile the exact hosted and standalone x86 lanes; use the x64 lanes as controls.
2. Select the smallest reproducible graphics-only build/host-test lane.
   Capture the exact tools, dependencies and outputs. Do not mix in RC5
   TheRock payload history, TPM or EFI changes.
3. Review any candidate in an isolated checkout. No install or reboot is
   needed for these host-side checks.
