# T349 · Annotation: a DAG edge before the steps that would read the annotation (decision card)

**Status:** done (decided 2026-10-21, decision 42: option A, keep as built; nothing to change)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S to M (the option chosen) · depends on: T280 (stacked below)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/pipeline_five_steps.md` §5 and
`docs/data_dictionary.md` §8.K.

## Decided (the user, 2026-10-21, decision 42)

- Option A: Chemical Classification and Bioactivity & Properties keep their inputs (decision 30 stands); the summaries reach
  the user through the merged dataset, the exports and the report, and `load_annotation_features` stays the documented reader
  for the day a consumer is specified (then C or B by a new decision, as the card's recommendation says).
- Card T368 (C223, decision 42) brings BGC Annotate's results into every output the user named (the web interface, the JSON, the
  dashboards, the ZIP download); with this answer it does not make Steps 4 and 5 read them.

## Why this card exists

T280 gave the steps after BGC Annotate one reader of its summaries, `load_annotation_features(sample_dir)`
(`src/funsuite_bgc_np/bgc_annotate/export.py`): typed rows (role, class, level, integrity ... per gene of each BGC), read
once, never waiting and never guessing (`not_available` when there is no report yet, `no_summary`, `stale`). No step
calls it, and none can today without making its results depend on the order the jobs ran in:

- **Chemical Structure (Step 3)** runs beside BGC Annotate (decision 30) and must not read it. Nothing changes there.
- **Chemical Classification (Step 4) and Bioactivity & Properties (Step 5)** keep their inputs (decision 30:
  `docs/pipeline_five_steps.md` §5). They have no edge to BGC Annotate:
  - in Snakemake, `chemical_classification` waits for `chemical_structure` only, so under `--cores N` it may run before
    or after `bgc_annotate` (decision 17 runs the two side-by-side rules of a sample one after the other, in an order
    Snakemake picks);
  - in a web job, Steps 4 and 5 run in the Chemical Structure branch (`_run_chemical_steps`) while BGC Annotate runs in
    its own thread (`_AnnotateBranch`, T266); the job joins them only to merge the reports at the end.

  A call of the reader there finds the summaries in one run and `not_available` in the next, so the same inputs would
  give two results: against the repository's reproducibility rule. That is why T280 wired no consumer.

What a consumer would gain is the user's call: for example, Chemical Classification could name a BGC's tailoring
profile (P450s, methyltransferases, the TC families of its transporters) beside its class, or skip a BGC whose core
genes are `degraded`. None of it is specified.

## Options

- **A. Keep the inputs (status quo).** No step after BGC Annotate reads it; the summaries reach the user through the
  merged dataset (the web), the exports (`bgc_annotate/exports/`) and the report. The reader stays the documented API
  for the day a consumer is specified.
- **B. Add the edge to Chemical Classification** (and so to Bioactivity & Properties, which follows it): the
  `chemical_classification` rule takes `results/{sample}/bgc_annotate/bgc_annotate.json` as an input; a web job starts
  Step 4 only when both branches have ended (Step 3 and BGC Annotate), so a BGC Annotate failure stops Steps 4 and 5;
  Step 4 then calls the reader and treats anything but `available` as an error. This amends decision 30 ("Steps 4 and 5
  keep their inputs") and lengthens a web job by BGC Annotate's run time when it is the slower branch (hours with
  InterProScan on every member, T316).
- **C. A separate, later step or command** that reads Steps 4 and 5's reports and BGC Annotate's summaries together
  (for example a "BGC dossier" export), with its own rule after both; Steps 4 and 5 unchanged.

Recommendation: **A** until a consumer is specified (what it reads and what it changes in its result); then **C** if
the consumer only combines results, **B** if it changes how a BGC is classified.

## Task

Record the answer in a `## Decided` section here. For B: the rule input, the web runner's join before Step 4
(`server/pipeline_runner.py`), the reader call and its error, `docs/pipeline_five_steps.md` §5, the spec (§2.5) and the
tests that pin today's absence (`tests/test_annotation_export.py::TestStepsThreeToFive`). For C: a new card for the step.
