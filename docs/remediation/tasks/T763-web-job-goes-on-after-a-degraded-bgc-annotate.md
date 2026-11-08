# T763 · A web job goes on after a degraded BGC Annotate

**Status:** done (t760-deeptmhmm2-memory-floor-doubled, with T760, T761 and T762; `tests/test_pipeline_runner.py` 195 passed, ruff 0)

**Feature:** Five steps

Five steps · effort S · depends on: T266 (the BGC Annotate branch), T452 (step status, exit codes), T602 (the join) · found by T760 · the user, 2026-11-08: "Problems to be addressed"

## The problem

`pipeline_runner._AnnotateBranch` raised on any non-zero exit of `funsuite bgc-annotate`. The command exits 1 when an annotator (or its exports) failed and its report says `degraded` (T452). On *R. edulis* the web job therefore stopped after 9.5 hours, although the report was valid: no join, no Chemical Classification, no Bioactivity & Properties, no merge, no final output.

## What changed

- Exit `BGC_ANNOTATE_DEGRADED_EXIT` (1) is read with the report, never alone, because an uncaught exception exits 1 too. When the report was written by this job (the existing file-signature check) and its `step_status.level` is `degraded`:
  - the branch goes on, its card `completed` with the failed annotators named (`bgc_annotate_card`, unchanged);
  - the stage is `degraded` (`complete_step`), and the completion dialog never words that as a success (T415, T452);
  - the job carries a warning: "BGC Annotate finished degraded (exit 1): N annotator(s) failed (...); the steps after it run on its report ...".
- Any other ending still fails the job, naming the exit: another exit status, no report, an earlier report, an unreadable one, or a level `failed` or not recorded.
- Steps 4 and 5 read BGC Annotate only through the join (its curated match), which a degraded report still gives.

**Snakemake is not changed, on purpose.** The rule still fails on exit 1 (`docs/pipeline_five_steps.md` §5.1: "Snakemake must not go on from a partly annotated report"). A rule that succeeded would not run again, so a later `snakemake` would never retry the failed annotators. A web job runs every step again each time, so nothing is left un-retried. The command's exit codes are unchanged.

Tests: a degraded exit 1 completes the job with Steps 4 and 5, the stage `degraded` and the warning; exit 1 with a level `failed`, with no level, or with no report still fails it. The existing exit-3 tests are unchanged. Docs: `pipeline_five_steps.md` §5, `CLAUDE.md`, `CHANGELOG.md`.
