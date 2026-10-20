# T315 · Test: "BGC Annotate runs at the same time as Chemical Structure" is flaky under host load

**Status:** todo

**Feature:** BGC Annotate (Step 2) · tests only

Tests · effort S · depends on: T266 (stacked below) · no decision needed

**Order.** Any time after T266. Touches one test file; no product code unless the cause turns out to be in the runner.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists

During the orchestrator's rebase of T255 (2026-10-20, about 02:30), one full unit run (`python -m pytest -m "not integration" -q`) failed on

`tests/test_pipeline_runner.py::test_bgc_annotate_runs_at_the_same_time_as_chemical_structure_and_reaches_the_dataset`

(written by T266) while an antiSMASH job was loading the host. The same test then passed 5 times out of 5 alone and 4 out of 4 with its file. The failure output was not kept. A test that fails only under load assumes something about timing; a unit test must give the same answer on a loaded host and on CI.

## What is known (read 2026-10-20 on branch `t256-interproscan-genome-wide-run-in-step-1`, base T255 `4ed3b07`; check the line numbers again)

- The test makes the two branches of a web job (BGC Annotate's `funsuite bgc-annotate` subprocess and Chemical Structure's `funsuite chemical-structure` subprocess, both replaced by hooks) meet at `threading.Barrier(2, timeout=10)` (`tests/test_pipeline_runner.py`, around line 2688: "broken unless the two subprocesses run at the same time"). A barrier with a timeout is a time bound used as synchronisation: if the second branch reaches its hook more than 10 s after the first (a loaded host, a slow import, a slow BGC Mining stand-in), the barrier breaks, the hook raises `BrokenBarrierError`, the branch fails, and the job is not `completed`. This is the first suspect, **not verified** (the failing run's output was not kept).
- After the barrier each hook reads `job.running_stages` and the test asserts both read `["bgc-annotate", "chemical-structure"]`; check that both stages are set running strictly before either hook runs (`server/pipeline_runner.py`, `_AnnotateBranch` and the Chemical Structure branch, `set_stage_running`), so that no read can see one stage only.
- `_run_steps_3_and_4` and the `worker` fixture may hold other waits (`_wait_for_log`, polling loops with a deadline): list every one the test passes through.

## Task card

Files: `tests/test_pipeline_runner.py` (this test, `_run_steps_3_and_4`, the `worker` fixture and the helpers they call), `src/funsuite_bgc_np/server/pipeline_runner.py` (read only, unless the cause is there).

Do:

1. Reproduce: loop the test 50 times while a CPU-bound process runs on every core, or lower the barrier's timeout to 0.1 s on a scratch copy to show what a slow branch does. Keep the failing output.
2. Find every place where the test depends on timing (a timeout, a sleep, a poll with a deadline, an order of thread scheduling) and say which one failed.
3. Make the test deterministic: the two branches meet through events that do not expire (an `Event` set by each hook and waited on without a short timeout, with the job's own end as the bound), so the assertion that both stages ran at the same time stays, and no sleep is used as synchronisation. A safety bound may remain only as a hang guard far above any load (and fails with a message saying the other branch never started, not a `BrokenBarrierError`).
4. Run the test 50 times under the same load and the whole unit tier once.

Verify:

```bash
python -m pytest tests/test_pipeline_runner.py -m "not integration" -q
for i in $(seq 50); do python -m pytest tests/test_pipeline_runner.py -k same_time -q -p no:cacheprovider || break; done
python -m pytest -m "not integration" -q && ruff check src workflow tests
```

Done when: the test passes 50 times out of 50 on a host loaded on every core, the barrier (or whatever failed) no longer bounds the wait by a short time, and the test still fails when the two branches do not run at the same time (show it with a scratch mutant that runs them one after the other).

Commit: `test(web): make the side-by-side BGC Annotate test independent of host load`

## Outcome

(empty until the card is run)
