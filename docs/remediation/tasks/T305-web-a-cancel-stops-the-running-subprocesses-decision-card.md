# T305 · Web: should a cancel stop the subprocesses that are running? (decision card)

**Status:** done (t305-cancel-terminates-running-steps, this commit; unit + mutant tests, ruff 0, pytest 5,132 pass, web test 1,075 pass / build ok; the live web cancel and the Docker container question were NOT run: quota, see Outcome)

**Feature:** BGC Annotate (Step 2), web

Web, phase 1 · effort S · depends on: T266 (its branch) · found by T266 (2026-10-19)

## Decided (the user, 2026-10-21, decision 42)

- Option A: a cancel throws the job's `ProcessStop`, so the BGC Annotate and Chemical Structure subprocesses are terminated at
  once and their cards say "Stopped: the job was cancelled"; an in-process step (BGC Mining's tools, Chemical Classification,
  Bioactivity & Properties) still ends first. The README's cancel sentence changes. The Task card (option A) applies.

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

- **Cancel throws the job's switch.** `Job.stop` (`server/job_manager.py`) is the job's one `ProcessStop` (grace
  `FUNSUITE_COMMAND_GRACE_S`, 30 s); the runner uses it for both branches. `cancel_job` marks the running cards of BGC
  Annotate and Chemical Structure `stopped` ("Stopped: the job was cancelled", new card status, `TOOL_STATUSES`), logs,
  and throws the switch with `CANCELLED_REASON` without waiting (`ProcessStop.stop(wait=False)`: the HTTP answer is
  immediate). The runner reads the reason: a `CommandStopped` for the cancel leaves the job `cancelled` (no failure),
  `_branch_ends_after` no longer takes the cancel for BGC Annotate's failure, and Chemical Structure is not started when
  the cancel came during its pre-flight. In-process steps (BGC Mining, Chemical Classification, Bioactivity &
  Properties) still end first.
- **Found and fixed: a terminated `funsuite` command left the tools of its worker threads running.** Measured before the
  change: SIGTERM to a `funsuite` process stopped a tool started from its main thread but NOT one started from a thread
  (BGC Annotate runs its annotators' tools in a thread pool), so a time limit or a stop left them running in sessions of
  their own. `reporting.stop_commands_on_sigterm` (held by `cli.main` for every command, and by `guard_process` in the
  main thread) now terminates every live command group from any thread, terminates a command started afterwards at
  once, then exits 143. `terminate_process_groups` signals all groups at once (the old stop was sequential).
- **Web:** `ToolTelemetry.status` gains `stopped`; `cardDetail` words it ("Stopped when the job ended" without a
  snippet). Neutral styling (no class change).
- **Verified:** ruff 0; `pytest -m "not integration"` 5,123 passed + 9 failures that were caused only by a
  `third_party` symlink in the worktree (made for the live server; the 2 files pass, 69/69, without it): 5,132 pass;
  runner/reporting tests rewritten/added (the old "lets both finish" test rewritten: both real subprocess groups'
  workers gone, cards `stopped`, nothing after them, job `cancelled`; cancel during an in-process step; cancel during
  the Chemical Structure pre-flight; `cancel_job` unit; branch unit; SIGTERM thread-pool teardown; parallel
  termination; non-blocking stop; `cli.main` handler); 12 mutants of the change each fail the tests. `npm --prefix web
  test` 1,075 pass, 0 fail, 18 skipped; `npm run build` ok.
- **NOT verified (quota ran out):** the live web job cancelled while BGC Annotate (InterProScan in Docker) and Chemical
  Structure run (environment and probe were prepared: slice 2,970,001-3,080,000 of NC_007199.1, shims, `livejob.py`);
  no headless render of the `stopped` cards. **What happens to InterProScan's Docker containers is not checked**:
  Nextflow's task wrapper traps TERM and runs `docker stop $NXF_BOXID` (10 s) and `docker rm` on exit; the funsuite
  command gives the Nextflow group 10 s before SIGKILL, so whether a container is left (stopped but not removed, or
  still running) on a cancel or a time limit must be measured; that is card T381's question if it shows a leftover.
