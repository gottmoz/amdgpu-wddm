# PS5 PUP stable entry review

## Scope

The Strata task read its two declared sources in full. A separate Codex review
later checked the PUP comparison JSON as described below. No component names
are assigned here.

## Position counts

The summary states 33 entries per version. It states 7 stable positions and 26 changed positions. The listed stable entries number 7. The arithmetic 7 plus 26 equals 33.

Stable indices are 0, 2, 9, 10, 12, 22 and 28. All fall inside the 0 to 32 range. The changed positions are not listed, so the 26 count cannot be enumerated from the declared source.

The comparison text says each update file has 33 recorded table entries. Seven positions match on size and SHA-256. The other 26 positions differ. Those three figures match the summary exactly.

## Equality scope mismatch

The summary declares identity fields id, size and sha256. The comparison text describes matching on size and SHA-256 only. The ID field is not mentioned there. The narrower wording is a documentation gap, not a numeric conflict.

## Source hash provenance

The summary names `PS5_PUP_ENTRY_COMPARISON.json` as the source and records SHA-256 `e1555d9b2753b38bf22a9cd453844882eea4141f6ea091d46dadc44718da64bb`. The Strata task did not declare that source, so its validation could not recompute the hash. The Codex review below recomputed it successfully.

The comparison text also cites `PS5_PUP_ENTRY_COMPARISON.json`,
`PS5_ELF_INVENTORY.json` and `PS5_SEGMENT_HASH_AUDIT.json`. These files were
outside the Strata task's declared source list. The Codex review read the PUP
comparison JSON for the digest and index comparison. It did not repeat the ELF
audit.

## Identity limits

Both sources state that entry hashes do not establish component identity. The summary adds that position equality uses index, ID, size and SHA-256. No declared source maps an entry hash to a named component. The version comparison repeats the same limit for segment hashes.

## Unresolved items

- The Strata task did not enumerate changed positions because the comparison
  JSON was outside its declared sources. The Codex review below lists them.
- The original PUP data provenance remains unverified even though the local source JSON hash was matched.
- The comparison text reports 40 rechecked extracts while its table covers 34 candidates. That gap concerns ELF candidates, not PUP table entries.

## Conclusion

The stable and changed counts are internally consistent. Seven stable plus 26 changed positions reconcile with 33 entries per version. The provenance hash and the identity limits are stated but not verifiable from the declared sources.

**Strata task limit:** its two declared sources did not include the comparison
JSON. The worker could not enumerate the 26 changed positions or check the
digest. The Codex review below resolves both local metadata checks.

## Codex review of source metadata

The source JSON is present in the checkout. Its SHA-256 recomputes to
`e1555d9b2753b38bf22a9cd453844882eea4141f6ea091d46dadc44718da64bb`, matching
the value declared by `PS5_PUP_STABLE_ENTRIES.json`. A deterministic comparison
of the 99 records confirms seven stable positions using both the recorded
size/SHA-256 method and the expanded ID/size/SHA-256 tuple:
`0, 2, 9, 10, 12, 22, 28`.

The 26 changed positions are `1, 3, 4, 5, 6, 7, 8, 11, 13, 14, 15, 16, 17,
18, 19, 20, 21, 23, 24, 25, 26, 27, 29, 30, 31, 32`. The hash check confirms
the local JSON matches its declared source digest. It does not establish the
provenance of the original PUP data.
