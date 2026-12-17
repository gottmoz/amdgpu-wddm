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

## Next bounded work

1. Compare the RC5 x86 WDDM2 Mesa change against the active 39v7 recipe and
   its pinned source. A difference in the old E33 experiment alone does not
   prove a release regression.
2. Select the smallest reproducible graphics-only build/host-test lane.
   Capture the exact tools, dependencies and outputs. Do not mix in RC5
   TheRock payload history, TPM or EFI changes.
3. Review any candidate in an isolated checkout. No install or reboot is
   needed for these host-side checks.
