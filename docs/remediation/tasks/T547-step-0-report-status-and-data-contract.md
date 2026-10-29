# T547 · Step 0 report, step status and the data contract (`GenePredictionReport`)

**Status:** todo

**Feature:** Step 0 · Gene Prediction · lane Core, position 2

Python + TS types · effort M · depends on: T546 · spec `docs/gene_prediction.md` §7; `docs/data_dictionary.md` (new section)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

Step 0 must say what it ran and how far it got, in the shared contract that the CLI, the web and the merged dataset read:
models.py → bgc.ts → the data dictionary (CLAUDE.md "Data contract").

## Task

1. **Models** (`consolidation/models.py`, Pydantic v2):
   - `GenePredictionReport`, holding the input block, `max_sequence_bp_used`, `strategy`, `strategy_members`
     (installed, run, opted out), `policy_version`, `predictors: list[StepToolStatus + run facts]`, `genes: list[PredictedGene]`,
     `rejected: list[RejectedModel]`, `deferred_lesion_loci: list[LesionLocus]`, `evidence` (T562 provenance),
     `host_models` (T564), `curation: list[CurationRecord]` (T565), `unsupported_candidates`, `metadata` and `step_status`;
   - `PredictedGene`: locus_tag, start, end (1-based inclusive), strand (1/-1), segments, `codon_start`, `partial_5`,
     `partial_3`, `protein_key` (`bgc_annotate.md` §1.5), sources, support and flags;
   - every field is optional where an older report lacks it.
2. **Status** (`step_status.py`): the rule of spec §7 through `level_for_tools`.
   - `failed`: the strategy's required predictor failed, or no predictor answered.
   - `degraded`: a strategy member failed while models were produced. A member the user opted out of at setup (ANNEVO,
     T543 D3) is recorded as `opted_out`, not as a failure.
   - `complete` otherwise. Zero genes is complete, with the flag `no_gene_predicted`.
   - The end-of-step line is `✓ Step 0/5 complete — Gene Prediction: …`.
3. **Contract:** mirror the models in `web/src/types/bgc.ts` and in a new `docs/data_dictionary.md` section; extend
   `dataIngestion.test.mjs`'s entity list with `GenePredictionReport` and `PredictedGene`.
4. **Merge:** `merge_step_reports` carries Step 0's summary (strategy, predictor versions, gene count, status) when a Step 0
   report exists. A tree without one merges unchanged.

## Files

`src/funsuite_bgc_np/consolidation/models.py` · `src/funsuite_bgc_np/step_status.py` · `src/funsuite_bgc_np/step_reports.py` ·
`web/src/types/bgc.ts` · `web/src/tests/dataIngestion.test.mjs` · `docs/data_dictionary.md` · `docs/gene_prediction.md` §7 ·
`tests/test_gene_prediction_report.py` · `tests/test_step_status.py`

## Verify

```bash
python -m pytest tests/test_gene_prediction_report.py tests/test_step_status.py -q
npm --prefix web test
ruff check src workflow tests
```

## Acceptance

- A report written before this card loads unchanged (test with a stored pre-card tree).
- The three contract places agree (the node test).
- The status tests cover failed, degraded, complete and zero-gene.

Commit: `feat(gene-prediction): Step 0 report, status and data contract (T547)`

## Outcome

*Written by the session that runs this card.*
