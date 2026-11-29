# Nagi package static gates

Scope: non-installing metadata checks in `tools/packagecheck/README.md` compared with `docs/research/strata/nagi-compiled-artifact-audit.md`. No package or runtime result is claimed.

## Declared gates

Source: `tools/packagecheck/README.md`, section "What is checked".

- INF `Signature`, `Class`, `ClassGuid`, `CatalogFile`, `DriverVer`, `PnpLockdown`.
- Hardware id `PCI\VEN_1002&DEV_13FE` is required. Extra ids warn.
- `AddService` must reach `ServiceBinary`, and that binary must be copied by `CopyFiles`.
- `CopyFiles` must match `[SourceDisksFiles]` and the directory. SHA-256 is recorded.
- `UserModeDriverName` must sit in the software key as `REG_MULTI_SZ` and name a copied DLL.
- PE checks cover machine, NATIVE subsystem for `.sys`, PE32+, `IMAGE_FILE_DLL`, link timestamp, certificate table, and CodeView PDB path.
- Exports must be `OpenAdapter`, `OpenAdapter10` and `OpenAdapter10_2`, undecorated.
- `--expect-commit` needs `BUILDINFO.json`. The `--expect-version` gate compares `DriverVer` with the requested version.
- Suite: `python -m unittest discover -s tools/packagecheck`.

## Coverage

- Evidence present: machine and subsystem, SHA-256 hashes, `OpenAdapter10` and `OpenAdapter10_2`, direct dependencies.
- Still missing: INF sections, service mapping, `CopyFiles` cross-check, `UserModeDriverName` key and type, catalog, signature, link timestamp, CodeView path, `BUILDINFO.json` commit.
- `OpenAdapter` is absent from the audited Zink DLL. `--load` is not exercised.

## Validation and limits

- `python -m unittest discover -s tools/packagecheck`: 44 tests passed, 6 skipped.
- The artifact audit does not report whether `--load` was used. The README names the suite command but not individual test cases.
