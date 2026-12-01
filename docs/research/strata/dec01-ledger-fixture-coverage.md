# Dec01 ledger fixture coverage

Source: tools/release/test-ledger-call.ps1

- The fixture asserts three forwarding cases in build-release.ps1.
- The flavour selection must pass the whole manifest to --sources and write its subset to a different --out.
- The commit check must pass the whole manifest to --sources in the provenance.py commits call.
- The ledger gate must pass the whole manifest to --release-sources in the check call.
- It also asserts exactly one resolution of release-sources.json, assigned to a variable, and no call missing its flag.
- The test parses the caller but never executes the ledger checker. Add a separate integration test for CLI flag acceptance.
