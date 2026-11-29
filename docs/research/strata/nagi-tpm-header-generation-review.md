# Nagi TPM public-header generation review

## Scope
- Reviewed sources are the three URLs declared in the task.
- Each fetch stopped at the 12k byte tool limit.
- No test command was supplied. No build run result is claimed.
- This is a host build review. It does not establish physical TPM behavior.

## Pinned input identity
- `tools/efi/tpm/engine/build.ps1` declares `[string]$LibtpmsCommit = '165c303'` in its param block.
- The same file compares `git rev-parse --short=7 HEAD` with that value.
- It throws when the two differ.
- The pinned source is commit `165c303ccc4784fb3d8cadbb3d71205641ba380b`.
- The 7 digit guard matches that commit.
- The guard compares 7 hex digits, not 40.
- A different commit with the same 7 digit prefix would pass the guard.
- The same file rejects a dirty libtpms tree with `git status --porcelain`.

## Version substitution chain
- `configure.ac` line 6 states `AC_INIT([libtpms],[0.11.0])`.
- Lines 17 to 19 split `$PACKAGE_VERSION` with awk into major, minor and micro.
- For 0.11.0 that yields 0, 11 and 0.
- Lines 23 to 25 mark those three names with `AC_SUBST`.
- `include/libtpms/tpm_library.h.in` defines `TPM_LIBRARY_VER_MAJOR`, `TPM_LIBRARY_VER_MINOR` and `TPM_LIBRARY_VER_MICRO`.
- Those three defines read `@LIBTPMS_VER_MAJOR@`, `@LIBTPMS_VER_MINOR@` and `@LIBTPMS_VER_MICRO@`.
- The names on both sides match. The substitution chain is consistent.
- The resulting `TPM_LIBRARY_VERSION` is `(0 << 16) | (11 << 8) | 0`, which is 2816.
- Line 21 sets `LIBTPMS_VERSION_INFO` to `11:0:11`.
- That value feeds libtool. It does not reach the header.

## Include roots
- `tpm_library.h.in` includes `<stdint.h>`, `<sys/types.h>` and `"tpm_types.h"`.
- The quoted form resolves against the directory of the generated header.
- That directory is `include/libtpms`.
- A direct include of `tpm_library.h` needs `tpm_types.h` beside it.
- A prefixed include `<libtpms/tpm_library.h>` needs the parent of `include/libtpms` on the search path.
- The quoted include still resolves from the header directory.
- So the prefixed form works only when the header sits in a directory named libtpms.
- The fetched `build.ps1` excerpt ended before the relevant libtpms compiler arguments.
- This truncated excerpt cannot establish whether the build adds the required libtpms include roots.

## Missing paths
- The header generation section of `build.ps1` is past the 12k byte limit.
- The substitution command and the include roots are not in the fetched text.
- `configure.ac` is also truncated.
- Its `AC_CONFIG_FILES` section is not visible.
- The registration of `include/libtpms/tpm_library.h.in` as a generated file is not shown.
- `tpm_library.h.in` is truncated at `TPMLIB_SetState`.
- The remaining declarations are not visible.
- `tpm_types.h` is not in the declared sources.
- Its content and its own includes are not reviewed.

## Unsupported assumptions
- The template needs `<sys/types.h>`.
- The engine compiles with `-ffreestanding` and `-nostdlibinc`.
- That header must come from `tpm\crt\include`.
- No source in this task shows it there.
- `configure.ac` places `WITH_TPM2` and `USE_OPENSSL_CRYPTO_LIBRARY` in `config.h` through `AC_CONFIG_HEADERS`.
- `tpm_library.h.in` does not include `config.h`.
- A build that skips autotools must pass those macros by hand.
- `build.ps1` states that the libtpms checkout is read only.
- A generated header cannot be written into that checkout.
- The output directory must therefore carry the include root.
- The fetched `build.ps1` text does not show autotools being run.
- The version macros come from config.status.
- Without that step the `@...@` tokens stay unreplaced.

## Smallest next step
- Fetch the remainder of `build.ps1` past the 12k byte limit.
- Read the `AC_CONFIG_FILES` block of `configure.ac`.
- Read `include/libtpms/tpm_types.h` from the same pinned commit.

## Limitation
Only the three declared sources were read. Each was truncated at the tool limit.
No run result is claimed. This review covers host build inputs and header text only.
It does not establish physical TPM behavior.

## Codex review and follow-up validation

- This task reviewed branch `agent/strata-nagi` at commit `f6febc49dc4ba6ce80502fd8a1f7ac598380294a`.
- The seven-character source pin finding applied to that snapshot. A follow-up on `dev/upstream-nagi-rc5-integration` now checks the full 40-character commit. The change is commit `f3f299c89a7df2954b11ab5952060c480f1f8e59`.
- The RC5 integration branch stages the generated public header beneath the output directory and supplies direct and prefixed include roots. The complete host build against the pinned libtpms source exited 0. The host test passed. A mismatched full-commit negative control was rejected.
- These RC5 integration changes are on a separate branch. They are not present on the reviewed `agent/strata-nagi` snapshot.
- The original truncated fetch cannot support the claim that include roots were absent. No physical TPM behavior was tested.
