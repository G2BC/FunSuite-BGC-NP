# T72 · The Stachelhaus-NN reference table is a truncation of the published one

Phase 2 · effort S · depends on: T37 · spec: C1.6 (split from T37)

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

## Task card

**T72 · Un-truncate the Stachelhaus-NN reference table** — S · spec C1.6 · depends T37
Files: `src/funsuite_bgc_np/step2_structure_predictor.py` (`STACHELHAUS_REFERENCE_TSV`,
`load_stachelhaus_reference`, `StachelhausNearestNeighbour`), `src/funsuite_bgc_np/setup_tools.py`
(the `stachelhaus_nn` health check), `src/funsuite_bgc_np/data/maspr/adomain_reference_data.tsv`,
`tests/test_step2.py`, `tests/test_tools.py`, `docs/step_02_structure_prediction.md`, `README.md`.

Do: decide between the two options the audit named and implement one.
- **(a) Read the clone.** Point the matcher at `third_party/maspr/adomain_context_training_data.tsv`
  when the MASPR clone is present, and make the bundled copy the fallback. Costs: the default
  engine gains a dependency on `funsuite setup` having cloned MASPR, which must then become part of
  the `stachelhaus_nn` pre-flight rather than a silent degradation.
- **(b) Re-vendor in full.** Replace the bundled file with all 2293 upstream rows (`git add -f`:
  `*.tsv` is git-ignored) and record its provenance (upstream commit, row count) next to it.
  Costs: ~4.6 MB in the repository.

Whichever is chosen: the row count is asserted in the tests (today `891` is hard-coded in
`tests/test_step2.py` and in the `funsuite setup` message), so update every place that states it,
and state in the docs which upstream commit the table comes from.

Verify: `pytest tests/test_step2.py tests/test_tools.py -q`; `funsuite setup --check-only` reports
`stachelhaus_nn` ready; run `funsuite structure <sample> --engine ensemble` before and after and
report how many A-domain calls changed.

Done when: the matcher searches the complete published reference set, or the repository states in
code and docs exactly which subset it searches and why.

Commit: `fix(step2): search the complete Stachelhaus reference table`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional
Commits message, and the status update in `docs/remediation/README.md`.
