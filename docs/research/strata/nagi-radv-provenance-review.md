# RADV provenance review

## Source revision

- `docs/testing/mesa-radv-msvc-build-2026-11-27.md`: Mesa commit `05e6c9622e135ac2aeaf56ec70222642627e2162`, branch `amdgpu-wddm/radv-wddm2`. Patch SHA-256 `71f4ff87ac000b2e7adc615a915b394d0446e2bc73cf897c32eb19545821ed56`.
- `docs/research/strata/nagi-compiled-artifact-audit.md`: same commit, 63 modified and 15 untracked entries. Diff hash covers tracked files only.

## Architecture coverage

- Build report: x64 22,586,368 bytes, machine `8664`. x86 20,383,744 bytes, machine `14C`.
- Audit: AMD64 and x86 at the same sizes and hashes.

## Export evidence

- Build report: three names, including `vk_icdGetInstanceProcAddr`.
- Audit: names all three. Also lists Zink `OpenAdapter10` and `OpenAdapter10_2`.

## Unsupported links

- The docs omit the audited DLL paths. Exact size and SHA-256 matches establish byte identity between the reported outputs. They do not establish source-tree or build-recipe identity.
- The build report does not name the second and third exports.
- The audit covers the Zink DLL and `bc250kmd.unsigned.sys`. The build report covers only `vulkan_radeon.dll`.
- The two MSVC fixes sit outside the E33 patch. The recipe hash excludes untracked files. No hash covers the audited source state.
