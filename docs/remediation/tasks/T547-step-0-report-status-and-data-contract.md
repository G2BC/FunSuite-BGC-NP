# T547 · Step 0 report, step status and the data contract (`GenePredictionReport`)

**Status:** done (branch `t547-step0-report-status-contract`, this commit; unit tier 8300 passed, web 2078 passed and build green after the merge of origin/main; no producer writes the report yet, so the merge and the status run on reports built by hand; the web does not read the new keys yet)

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

**Built.**

- `consolidation/models.py`: `GenePredictionReport` (19 models with its parts: `GenePredictionInput`, `GenePredictionMember`, `GenePredictorRun`, `PredictedGene` with `GenePredictionSegment`, `PredictedGeneSource` and `PredictedGeneSupport`, `RejectedModel`, `LesionLocus`, `UnsupportedCandidate`, `EvidenceSetRecord`/`EvidenceFile`, `HostModelsRecord`/`HostPlacement`/`HostFetch`, `CurationRecord`, and the dataset's `GenePredictionSummary`/`GenePredictorSummary`), all `extra="forbid"`. The report checks what it can without a tool: the input is within `max_sequence_bp_used`, locus tags are unique, genes lie within the input and their segments span them, members and run records agree (an opted-out member has none), the flag `no_gene_predicted` and the recorded level agree with the genes.
- `step_status.gene_prediction_status` (unit: one tool run): `failed` when a required tool failed, every predictor failed, or none was asked (a required failed entry `predictors` says so, because `level_for_tools` alone would call a step with nothing asked `complete`); `degraded` when a member failed and the strategy still ran; `complete` otherwise. A member opted out at setup is `not_requested` with the reason "opted out at setup; it is not part of this run", never a failure. Only the `predictor` role counts as making something. Zero genes is complete and the sentence says so. The line is `✓ Step 0/5 complete — Gene Prediction: ...` (`status_line` and the reporter already counted Step 0 since T546).
- `gene_prediction/report.py`: `input_block(guard)`, `finalize_report(report)` (the one place the level and the flag are decided; T551 calls it last) and `gene_prediction_summary(report)`.
- `step_reports.GENE_PREDICTION_DIR/REPORT` (in `REPORT_DIRECTORIES`), `base.NON_MINING_RESULT_DIRS` gains `gene_prediction`.
- `server/pipeline_runner.merge_step_reports`: a Step 0 report is validated whole and its summary goes to `metadata.gene_prediction`, its level to `metadata.step_status.gene_prediction` (first among the steps); one that breaks the contract is a failure and none of it is merged; a tree without one merges exactly as before.
- Contract: `web/src/types/bgc.ts` (all entities and vocabularies, `StepStatusRecord` gains `gene_prediction`), `docs/data_dictionary.md` §14 (+ §0b `input.path` as provenance, §0c row, §13.E), `docs/gene_prediction.md` §7 (as built), `docs/pipeline_five_steps.md` §5.1, CLAUDE.md, README.
- Tests: `tests/test_gene_prediction_report.py` (50), `TestGenePredictionStatus` in `tests/test_step_status.py` (16: failed, degraded, complete, zero genes, opted out, no predictor asked, required supporting tool), `tests/gene_prediction_testkit.py` (invented reports; builds `web/src/tests/genePrediction.report.json`, four reports kept equal to the file by a test), `dataIngestion.test.mjs` (the 19 entities field by field in models.py, bgc.ts and the dictionary, the nine vocabularies, every key of the four golden reports; four mutants of the three places are caught). `test_report_names.py` and `test_consolidation.py` follow the two directory sets.

**Decisions taken inside the card (reversible, for the later cards to extend).** `evidence`, `host_models` and `curation` are typed from what T562, T564 and T565 list; those cards add their fields to the same three places. `PredictedGene` carries no `curation`/`host_source` (T565 adds them). Gene flags are a closed list (`ambiguous_residues`, `possible_truncation_at_lesion`); a new flag is added in the three places. The Step 0 policy version stays 1.0.0 (no rule changed).

**Not verified.** No command writes the report yet (T551), so `merge_step_reports` and the status run on reports from the testkit, not on a tool's output. The web renders nothing of Step 0 (T553); only types and tests changed there. No live run (the card needs no tool).
