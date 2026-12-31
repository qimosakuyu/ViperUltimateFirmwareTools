# Historical Release integrity notice — ViperUltimateFirmwareTools

- **Status:** HOLD — historical metadata conflict
- **Affected tag:** `v1.99.00-checksums-20261220`
- **Audit reference:** DENIA-GITHUB-REPAIR-ALL / R1 independent evidence, captured 2026-12-31
- **Scope:** metadata reconciliation only; no assertion that either candidate digest identifies a safe or valid firmware artifact.

## Recorded discrepancy

| Source location | Release body assertion | Attached evidence |
|---|---|---|
| Release body line 5 / Unlock | 2,573,524 B; SHA-256 `5d54cc95d3d9dc98eed1bfdee379d430d48c5ead8542928c98526f2876fb0a47` | Attached `SHA256SUMS_PACKAGES.txt` line 1 for `ViperUltimate_007B007A_Unlock_v1.99.00.exe`: `67bd219d9851e77b4a88a7a13609eeb11ac96319bba10c05318358bebf6cb1aa` |
| Release body line 6 / Rollback | 2,572,641 B; SHA-256 `ac5473ae497b626922082db811c44688f3eed7a1e9d6ba086967a31fd23cfc73` | Attached `SHA256SUMS_PACKAGES.txt` line 2 for `ViperUltimate_007B007A_Rollback_v1.07.00.exe`: `c30acade9faff52ddcb04b7c5927e6af26f7688203eb434454805475ecd607b3` |

## Required handling

1. The existing Release, tag, body, and attached assets are preserved unchanged. This notice does not rewrite history.
2. Do not treat the Release body digest as a valid asset checksum until the raw asset bytes and the complete checksum file have been independently re-fetched and hashed.
3. For entries where the attached evidence is a `SHA256SUMS_PACKAGES.txt` line, the right-hand value is the digest stated by that attached checksum file; it is **not** represented here as a directly computed executable digest.
4. Keep this tag on HOLD. Do not use this metadata discrepancy as proof that either binary is correct, flashable, recoverable, or safe.
5. A future corrected publication must use a new version/tag and include a fresh asset inventory, independently computed SHA-256 values, and an explicit supersession note. Do not overwrite or delete the historical Release.

## Evidence boundary

The values above reproduce the discrepancy recorded in the R1 evidence archive. They are not a fresh live re-fetch in this R2 commit. Before any release decision, independently re-read the current GitHub Release API response and download the exact raw assets to verify whether the conflict still exists.

