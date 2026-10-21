# T305 · Web: should a cancel stop the subprocesses that are running? (decision card)

**Status:** todo (decision needed: keep the cancel rule, or stop the running subprocesses at once)

**Feature:** BGC Annotate (Step 2), web

Web, phase 1 · effort S · depends on: T266 (its branch) · found by T266 (2026-10-19)

## Why this card exists

A web job's cancel (`POST /api/pipeline/stop`, `JobManager.cancel_job`) has always been cooperative: the step that is
running finishes and no other starts. T266 kept that rule when BGC Annotate joined the job beside Chemical Structure: in its
live check a cancel sent while both ran let `funsuite bgc-annotate` end (under a second, no annotator is built) and let
`funsuite chemical-structure` run 2 min 4 s more (BGC-MAP, 11 GiB), with the job already shown "cancelled" and both stages
"stopped" (their stage time stops at the cancel). Once the annotator cards land (eggNOG-mapper, DIAMOND, DeepLoc 2.1), BGC
Annotate may run for hours after a cancel, and a new job on the same sample would race it on the same directory.

T266 added `reporting.ProcessStop`, the switch that terminates both branches' subprocess groups when either fails. A cancel
could throw the same switch.

## Options

- **A (recommended):** a cancel throws the job's `ProcessStop`: the two subprocesses (BGC Annotate, Chemical Structure) are
  terminated at once, their cards say "Stopped: the job was cancelled", and an in-process step (BGC Mining's tools,
  Chemical Classification, Bioactivity & Properties) still ends first. The README's cancel sentence changes.
- **B:** keep the cooperative cancel as it is (documented by T266).

## Task card (after the decision)

Option A: `server/job_manager.py` keeps the job's stop switch (or the runner registers it), `cancel_job` throws it; tests in
`tests/test_pipeline_runner.py` with stand-in subprocesses (the T266 recipe: a process group whose worker pid must be gone);
README and `docs/pipeline_five_steps.md` §5.

Commit: `feat(web): a cancel stops the job's running subprocesses`

## Outcome

(empty until the card is run)
