# SUP-016 — Oracle-driven engineering

Additive workstream for RC5 integration. Preserve existing RC5 priorities and gates; do not rewrite Nagi or import NVIDIA-specific code. This document proposes work, not completed tests.

## Work queue

| ID | Task | Acceptance |
| --- | --- | --- |
| SUP-016-A | Inventory current ABI, replay, binary and oracle gates | Record existing coverage and gaps; reuse existing runners. |
| SUP-016-B | WDK ABI oracle | Compile against pinned target WDK headers; verify relevant sizes, offsets, alignment, DDI signatures and interface version on supported architectures. Record header hashes and compiler version. |
| SUP-016-C | Bring-up verdict | Require requested stage completion, correct status, cleanup, resource balance and timeout handling. Missing, skipped or refused stages must not pass. |
| SUP-016-D | Negative controls | Mutate expected ABI, omit completion, inject resource leak and corrupt replay result; each corresponding gate must reject the defect. |
| SUP-016-E | KMD binary audit | Extend existing PE/COFF checks with applicable WDK import, section and code-generation rules; distinguish per-function stack estimates from full call-chain proof. |
| SUP-016-F | Mock and differential tests | Extend existing GFX/IH/PTE replay and SMU mocks; compare actual implementation output to independent AMD/WDK-derived expectations. Add deterministic fault injection. |
| SUP-016-G | Worker integration | Run focused offline gates for each change, full applicable regression suite before integration; preserve machine-readable evidence and resumable handoff. |

## Agent rules

- Investigate the exact contract before editing. Prefer WDK, AMDGPU and Mesa references with pinned revisions.
- Use small, independently reviewable changes and record baseline, hypothesis, implementation, commands, exit codes and artifacts.
- A real differential test must execute both the implementation and independent reference (or compare to a provenance-tracked captured reference). A calculated expectation alone is not proof of parity.
- Separate compile-only, model/replay, VM and physical hardware results. Missing references are blocked, not passed. Do not silently relax existing gates.
- Do not trigger GPU reset, driver installation, flashing or reboot as part of this offline workstream. Physical verification is a separate approved step.
- No NVIDIA register definitions, code or firmware imports. Repository-wide licensing is unclear; adopt concepts independently.
- Defer full GPU emulation, Rust rewrites and unrelated compute/video work. Keep RC5 integration on the critical path.

## References

Methodology reviewed at QuixiAI/nvdriver commit 4472b75ccd698fb96b6a3077d283e5a18cd63610:
- [Agent rules](https://github.com/QuixiAI/nvdriver/blob/4472b75ccd698fb96b6a3077d283e5a18cd63610/AGENTS.md)
- [ABI checks](https://github.com/QuixiAI/nvdriver/blob/4472b75ccd698fb96b6a3077d283e5a18cd63610/tools/check_compat_layout.py)
- [Bring-up verdict](https://github.com/QuixiAI/nvdriver/blob/4472b75ccd698fb96b6a3077d283e5a18cd63610/tools/bringup_verdict.py)
- [Binary audit](https://github.com/QuixiAI/nvdriver/blob/4472b75ccd698fb96b6a3077d283e5a18cd63610/tools/check_kernel_module.py)

Research caveat: nvdriver's mock_gv100_diff.py SW-method loop does not execute the original handlers and therefore cannot establish binary parity by itself.
