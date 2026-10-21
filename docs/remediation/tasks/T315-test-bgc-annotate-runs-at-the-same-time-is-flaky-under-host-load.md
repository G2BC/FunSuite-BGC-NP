# T315 · Test: "BGC Annotate runs at the same time as Chemical Structure" is flaky under host load

**Status:** done 2026-10-21 (`t315-side-by-side-test-independent-of-host-load`, this commit, off `origin/main` 5769ba7; the two branches meet through a condition that does not expire, a 120 s hang guard and the job's own switch bound the wait; also the cancel test's barrier and its post-barrier race; verified under 20 CPU-bound processes on 10 cores: 50/50 and 50/50 runs of both tests, the card's loop 50 in a row, the whole file 10/10, base and branch; the unit tier once idle 5038 passed; sequential mutants fail naming the branch that never started; not verified: the 2026-10-20 failure itself, whose output was not kept)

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

Done on branch `t315-side-by-side-test-independent-of-host-load` (off `origin/main` 5769ba7, which carries T316's fix of the
read of the running stages). One file: `tests/test_pipeline_runner.py`; no product code (the cause is in the test).

**Every timing dependence the test passes through** (base 5769ba7):

1. `threading.Barrier(2, action=..., timeout=10)`: a time bound used as the synchronisation. Measured on the author's host
   (10 cores), the time between the two branches reaching their stand-ins (a scratch copy that records it): idle
   0.08-0.16 ms (20 meetings); with 20 CPU-bound `yes` processes beside the test (load average 35-46, other sessions running
   too) median 0.57 ms, 95th percentile 18 ms, max 31 ms (60 meetings). The 10 s bound was never reached in these runs, but
   scaled down it breaks under load and only there: the base with the bound at 5 ms passed 20/20 idle and failed 3/20 under
   the load; at 0.1 s it passed 20/20 under the load. Every such failure is a `threading.BrokenBarrierError` in a stand-in,
   and the job fails with an **empty** error message (`str(BrokenBarrierError())` is `""`): `assert 'failed' ==
   'completed'` and nothing else, which is what a failing run would have shown. A Chemical Structure branch reaching its
   stand-in 11 s late (a scratch delay) fails both barrier tests on the base the same way.
2. The read of `job.running_stages` after the barrier (an order of thread scheduling): T316's fix, kept: the read is
   `while_both_run`, called by the second branch to arrive while the first still waits. Both stages are set running
   strictly before either branch starts (`server/pipeline_runner.py`: the two `set_stage_running` calls, then
   `annotate_thread.start()`, then the Chemical Structure branch in the worker's thread), so a read in the meeting cannot
   see one stage only.
3. Nothing else: `worker` and `_run_steps_3_and_4` hold no wait, sleep or deadline (`_wait_for_log` is not on this test's
   path); the runner's `annotate_thread.join()` has no timeout; `TimeLimit.start` only computes a deadline the stand-ins
   never read; the job manager's clock feeds durations, and the test asserts only the stages' keys and the BGC Annotate
   card's empty duration (a card of a stage timed as one, never timed on its own).

**Which one failed on 2026-10-20:** not determinable, the output was not kept. T316 measured (2) failing 5 of 6 times
under load on its base, while (1)'s bound sat about 300 times above the worst meeting measured here, so (2) is the likely
cause. On 5769ba7 (T316's fix in) the base passed both barrier tests 50/50 under the load and the whole file 10/10.

**The second barrier** (`test_a_cancel_while_both_run_lets_both_finish_and_starts_nothing_after_them`): the same time
bound, and a race of its own that this card also fixes: BGC Annotate's stand-in made the cancel after the barrier, racing
the Chemical Structure branch, which ends its step and reads the cancel (`_branch_ends_after`); when it gets there first,
Chemical Classification and Bioactivity & Properties start. Shown with a scratch mutant that schedules BGC Annotate's thread
0.2 s late after the barrier: the base fails (`written` holds steps 3 and 4); the same lateness after the meeting passes on
the branch, because the cancel is now made inside the meeting (`_SideBySide(cancel)`), before either branch goes on.

**The change.** `_SideBySide` (a `threading.Condition`) replaces both barriers: a stand-in calls `meet(step, reporter,
stop)` inside its subprocess and returns only once the other branch is inside its own; the second to arrive runs the
test's action (the read of the stages, or the cancel) while the first still waits. A slow branch is waited for. The wait
ends when the other arrives, at once when the job's switch (the `ProcessStop` both commands get) is thrown because a branch
failed before it arrived, or at `SIDE_BY_SIDE_HANG_GUARD_S` = 120 s, a hang guard about 3,900 times the worst meeting
measured. Every way of not meeting raises an `AssertionError` that names the branch that never started (or that had already
ended), kept in `problems`, which each test asserts first so the message is the test's failure. The switch has no event of
its own, so the waiting thread wakes every 50 ms to read it; the meeting itself is notified, and no outcome depends on that
period. The redundant local `import time` lines of the file went with the module-level import.

**Mutants on the branch** (scratch copies, never committed):

- BGC Annotate run to its end before Chemical Structure starts (`annotate_thread.join()` right after `start()`): both tests
  fail after 120 s each with "Chemical Structure never started while BGC Annotate ran (the test gave up after 120 s, a hang
  guard); BGC Annotate had ended before Chemical Structure started: the two branches did not run at the same time".
- Chemical Structure and the steps after it run before BGC Annotate's thread starts: both fail with "BGC Annotate never
  started while Chemical Structure ran (the test gave up after 120 s, a hang guard)".
- Chemical Structure's pre-flight refuses while BGC Annotate waits in its stand-in: fails in about 0.5 s with "Chemical
  Structure never started while BGC Annotate ran: the job was stopped first (Chemical Structure or a step after it failed)".
- Chemical Structure reaching its stand-in 30 s late: both tests pass (the base fails at 11 s).

**Verified.** Load: 20 `yes` processes on 10 cores, each ended by `alarm` after at most 900 s, their PIDs written to a file
and killed by PID (about 13 minutes of load in total). Under it: the two tests 50/50 runs on the branch (twice, before and
after the last edit of comments and assertion messages), the card's loop `-k same_time` 50 in a row, the whole file 10/10 on
the branch and 10/10 on the base. Idle: `python -m pytest -m "not integration" -q` 5038 passed, 80 deselected; `ruff check
src workflow tests` 0.

**Other time bounds in the file** (not on these two tests' path, left as they are): `_wait_for_log` (10 s, two tests),
`_pid` (10 s), `_gone` (5 s, the bound is the assertion: a stopped worker must be gone), the shell loop of
`test_a_bgc_annotate_failure_stops_chemical_structure_and_fails_the_job` (200 x 0.05 s), `_fake_raichu_env(wait_for=...)`
(10 s) and the T88 time-limit test (5 s). Each polls a condition that holds within milliseconds, fails naming what never
happened, and passed in every whole-file run under the load.
