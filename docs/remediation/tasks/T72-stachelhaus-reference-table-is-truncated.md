# T72 · The Stachelhaus-NN reference table is a truncation of the published one

Phase 2 · effort S · depends on: T37 · spec: C1.6 (split from T37) · reviewed 2026-09-28

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field. Efforts: S < 1 day, M 1–3 days.

## Background

The audit (C1.6) asked to "drop or fully re-vendor the truncated TSV" behind the Stachelhaus-NN
matcher. T13 relabelled the engine and T37 wrapped the real MASPR predictor, which clones upstream
at a pinned commit; that clone makes the original table available locally and turns the audit's
suspicion into a measured fact.

**Measured on 2026-09-23 (branch `t37-maspr-wrapper`):**

| File | Data rows |
| --- | --- |
| `src/funsuite_bgc_np/data/maspr/adomain_reference_data.tsv` (bundled, what the matcher searches) | 891 |
| `third_party/maspr/adomain_context_training_data.tsv` (upstream, pinned commit `bf975f7`) | 2293 |

The bundled file is **byte-identical to the first 892 lines of the upstream file** (header plus 891
data rows) — a `head`, not a filtered subset:

```bash
diff <(cat src/funsuite_bgc_np/data/maspr/adomain_reference_data.tsv) \
     <(head -n 892 third_party/maspr/adomain_context_training_data.tsv) && echo IDENTICAL
```

So `StachelhausNearestNeighbour` searches 39 % of the published A-domain records. Its exact-match
and minimum-Hamming-distance calls are therefore drawn from an arbitrary prefix of the reference
set, which is a silent quality loss in the **default `ensemble` engine** (the matcher is what fills
every A domain antiSMASH left unassigned). Nothing about this is visible in the output: the
`method` label is honest about the matcher being a FunSuite heuristic, but not about its reference
set being cut.

This is not a MASPR wrapper defect — MASPR itself (`--engine maspr`) never reads this file.

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Still open. The measurement holds: the bundled file has 892 lines (header + 891 rows, 720,963 bytes), the clone at `bf975f7` has 2294 lines (2293 rows, 1,881,475 bytes), and `diff` against `head -n 892` prints IDENTICAL. Every upstream row has the 21 fields the loader expects.

Corrections to the original card:
- Option (b) said "~4.6 MB". The full table is **1.9 MB**.
- The `funsuite setup` message does not hard-code 891: `setup_tools.py:1016-1017` prints `len(records)`. The hard-coded 891 is in `tests/test_step2.py:758,760`, `tests/test_tools.py:1086`, `step2_structure_predictor.py:32,452,503`, `docs/step_01_bgc_mining.md:405`, `docs/step_02_structure_prediction.md:141` and `README.md:333,998`.
- **Licence (new).** The MASPR repository declares no licence: there is no LICENSE file at `bf975f7`, its README has no licence statement, and the GitHub API reports `license: null` (checked 2026-09-28). Redistributing its data without a grant is the default all-rights-reserved case. That applies to the 891 rows FunSuite already ships, and option (b) would widen it. T65 (licensing) must record this whichever option is chosen.
- Option (a) would make `SetupStep("stachelhaus_nn")` (no `requires` today) depend on the heavy `maspr` step (clone, ESM-2, helper env, x86-64 `aden_predict`), so the default `ensemble` engine would need all of that.

## Task card

**T72 · Un-truncate the Stachelhaus-NN reference table** — S · spec C1.6 · depends T37
Files: `src/funsuite_bgc_np/step2_structure_predictor.py` (`STACHELHAUS_REFERENCE_TSV` at `:453-455`, `load_stachelhaus_reference`, `StachelhausNearestNeighbour`, the docstrings at `:32,452,503`), `src/funsuite_bgc_np/setup_tools.py` (`STACHELHAUS_REFERENCE_TSV` at `:259`, `bootstrap_stachelhaus_nn`, the `stachelhaus_nn` health check), `src/funsuite_bgc_np/data/maspr/adomain_reference_data.tsv`, `tests/test_step2.py`, `tests/test_tools.py`, `docs/step_01_bgc_mining.md`, `docs/step_02_structure_prediction.md`, `README.md`.

**Decided by the user on 2026-09-28: option (c), download at setup.** Options (a) (read the MASPR clone) and (b) (re-vendor all 2293 rows) are rejected: (a) would make the default engine depend on the heavy `maspr` setup step, and (b) would redistribute data from a repository that declares no licence.

Do:
- `bootstrap_stachelhaus_nn` downloads only `adomain_context_training_data.tsv` at the pinned commit into `third_party/stachelhaus_nn/`, resolved the way every tool's assets are: a `stachelhaus_nn_assets_dir()` like `cassis_assets_dir()` / `corefinder_assets_dir()` honouring `FUNSUITE_STACHELHAUS_NN_DIR`, or T89's `tool_asset_root("stachelhaus_nn")` if T89 has landed. Source and checksum, checked 2026-09-28 (the raw file and the local clone's `git show HEAD:` copy are identical):
  - URL: `https://raw.githubusercontent.com/abhinadduri/MASPR/bf975f77b379245e0a98dbe17079389da80dbe99/adomain_context_training_data.tsv`
  - sha256: `412e2879d9d92ecf40d08372176acc07b96927349e0cc129f63a7aeb3ed93b31` (2294 lines: header + 2293 rows, 1,881,475 bytes)
- Record both in code. A download whose checksum differs is deleted and fails setup loudly.
- The `stachelhaus_nn` health check requires that file with that checksum; the run never downloads (Mandatory Rule). `SetupStep("stachelhaus_nn")` gains no `requires` on `maspr`.
- Delete the bundled truncated copy and `src/funsuite_bgc_np/data/maspr/`, and drop it from any package-data or sdist include list in `pyproject.toml`.
- Assert the row count (2293) in the tests, update every place that states 891, and state in code and docs the upstream repository, commit and checksum, and that MASPR declares no licence (so FunSuite downloads the table for the user instead of shipping it).
- Tests must not need the network: use a small fixture table for the loader and a mocked download for the bootstrap (checksum match and mismatch).

Verify: `python -m pytest tests/test_step2.py tests/test_tools.py -q`; `python -m pytest -m "not integration" -q`; `funsuite setup --tools stachelhaus_nn` then `funsuite setup --check-only` reports `stachelhaus_nn` ready; run `funsuite structure <sample> --engine ensemble` before and after and report how many A-domain calls changed.

Done when: the matcher searches the complete published reference set, downloaded at setup with a verified checksum, and the repository no longer ships any part of it.

Order: do T72 **before** T68 and T65. T68 touches the same constants, tests and docs; T65 lists the shipped data files, and this card removes one.

Commit: `fix(step2): search the complete Stachelhaus reference table`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional
Commits message, and the status update in `docs/remediation/README.md`.
