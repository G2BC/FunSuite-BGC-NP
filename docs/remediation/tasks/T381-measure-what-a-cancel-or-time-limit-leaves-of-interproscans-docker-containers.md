# T381 · Measure what a cancel or a time limit leaves of InterProScan's Docker containers

**Status:** done (t381-cancel-leaves-no-interproscan-container, <this commit>; measured live on this host with the worktree's code: 11 cancel / time-limit runs of `funsuite interproscan` through Docker, none left a container or a process; no code change; NOT run: a real web job or `funsuite bgc-annotate`, and Linux Docker/Podman/Apptainer, see Outcome)

**Feature:** BGC Annotate (Step 2), web and CLI · effort S · found by T305 (2026-10-21)

T305 makes a cancel of a web job terminate the `funsuite bgc-annotate` subprocess, which terminates the process group of
every tool it runs (InterProScan's Nextflow included) with `TERMINATE_GRACE_S` (10 s) before SIGKILL, as a time limit
already did. Nextflow's task wrapper (`.command.run`) traps TERM and runs `docker stop $NXF_BOXID` (Docker's default 10 s
stop timeout), and `docker rm $NXF_BOXID` on exit; the containers are started with `docker run -i` (no `--rm`). Whether a
container is left behind (running, or stopped and not removed) was not measured.

## Task

1. Run a web job (or `funsuite bgc-annotate`) on a small sample until InterProScan's containers run (`docker ps`), cancel
   it (or let `--timeout-min` expire), and record `docker ps -a --filter name=nxf-` at 5, 30 and 60 s.
2. If nothing is left, record it here and close. If a container is left, propose (do not build) the fix to the user:
   a longer grace for InterProScan's run, or an InterProScan-side cleanup; never a `docker kill` by name.

T305's prepared probe: `livejob.py` and `slice.py` in the session scratchpad `T305/` (slice 2,970,001-3,080,000 of
NC_007199.1 holds its Assembled NRPS).

## Outcome

**Nothing is left.** After a web-style cancel and after a time limit, InterProScan 6.0.3.0's Docker containers are stopped
AND removed by Nextflow's own task wrapper within about 4 s of the SIGTERM (the funsuite command's grace before SIGKILL is
10 s), and no Nextflow, `docker run` or `.command.run` process remains. No code change, no new card.

**How it was measured** (host: Docker Desktop 29.7.2, 8 GB VM, linux/amd64 under Rosetta; the worktree's code, asserted
by `__file__`; InterProScan 6.0.3.0 from T343's scratch install, so the fixed TreeGrafter script; Nextflow from
`funsuite-smips`; input the first 12 CDS of the gliotoxin 120 kb GenBank, 36,394 bp; a sampler logging every second the
`nxf-*` containers of the run (`docker inspect`, working directory inside the run directory) and the run's processes with
their process groups). The cancel is the web's own code: `funsuite interproscan` started in a session of its own as the
runner starts a step, and `ProcessStop(grace_s=FUNSUITE_COMMAND_GRACE_S).stop(CANCELLED_REASON, wait=False)`, which is
what `JobManager.cancel_job` calls. The time limit is `--timeout-min` expiring (`guard_process.expire`). An uncancelled
Pfam run takes 413 s, exits 0 and leaves no `nxf-*` container either (the baseline).

| run | what | containers running at the signal | SIGTERM to Nextflow (its log) | last container seen | funsuite |
|---|---|---|---|---|---|
| a1 | cancel, 45 s into a Pfam task | 1 | 08:52:58.4 | 08:53:00 | exit 143 after 3.2 s |
| a2 | cancel, 19 members (`--skip-deep-learning`, `--cpus 8`) | 1 (4 had run a few s before) | 09:02:21.0 | gone by +4 s | exit 143 after 3.2 s |
| a3 | SIGTERM to the funsuite group, 3 min into a 6-member run | 1 | 09:07:55 | 09:07:57 | exit 143 |
| a4 | cancel with 4 containers at once (same 19 members) | 4 (one was already exiting) | 09:20:34.2 | 09:20:36 | exit 143 after 3.8 s |
| r1, r2, r3 | cancel the instant the run's first `docker run` client appears, before its container exists | 0 (r1: the container appeared 1 s after the signal) | 09:09:00.5, 09:11:38.7, 09:15:48.1 | r1 09:09:02, r2 and r3 none | exit 143 after 3.5, 0.4, 0.4 s |
| b1, b2, b3 | `--timeout-min` 2.5, 2.5, 3 expires with a Pfam container running (b2 and b3 beside r2 and r3: two runs at once) | 1 | 08:57:42.2, 09:13:25.3, 09:18:04.9 | +2 s each | `ToolTimeoutError` |
| d1 | SIGTERM, then SIGKILL of the funsuite group 1.5 s later (what the server's `atexit` does after 2 s) | 1 | 09:25:51.8 | 09:25:53 | killed; the container went anyway |

The sampler lists `docker ps -a`, so a container that was stopped and kept would show as `exited`: none did after a
signal (the `exited` and `removing` samples of a2 and a4 are tasks that had ended by themselves a moment before, removed
at once). The driver also re-listed the run's running containers every 10 s up to +100 s (empty each time, 7 runs), and
`docker ps -a --filter name=nxf-` was empty 90 s after the time-limit runs and at the end of the whole session, but for
the one container c1 left on purpose (below, removed by its ID). `ps` showed none of the run's processes. The "SIGTERM"
column is Nextflow's own `Session aborted -- Cause: SIGTERM` line; the JVM is gone 0.1 to 1 s later (`Goodbye`).

**Why:** `.command.run` of each task traps TERM (`on_term`: `docker stop $NXF_BOXID`) and runs `docker rm $NXF_BOXID` on
exit (`on_exit`); `terminate_process_groups` signals the whole Nextflow group at once, so the JVM and every task wrapper
get the SIGTERM together, and the group stays "alive" for `terminate_process_groups`'s wait until the last `docker stop` /
`docker rm` has ended. Because the signal reaches the Nextflow group directly, it is also enough when the funsuite command
is killed 1.5 s later (d1): the SIGKILL fallback is the only thing that is then lost.

**The one case that leaves a container: a SIGKILL of Nextflow's group** (c1, forced by hand: `kill -KILL` of the JVM's
group 20 s into a Pfam task). The `docker run -i` client dies but the container is the daemon's: it ran on to the end of
its task five minutes later and stayed `Exited (0)`, never removed (no `--rm`). I removed it by its recorded ID. Nothing in
the cancel and time-limit paths sends that SIGKILL unless the Nextflow group is still alive 10 s after the SIGTERM, which
none of the runs came near (at most about 4 s with four containers at once). If it ever shows in practice, the way to close
it without a name pattern is a label on the run's containers (`docker.runOptions = '--label funsuite.run=<id>'` in
`funsuite_run.config`) and a removal by that label after the SIGKILL, or a longer grace for InterProScan's run; neither is
built, because the measured paths do not need them.

**Not verified:** a real web job or `funsuite bgc-annotate` (the same `run_process` and `ProcessStop` code, but the command
there runs InterProScan from a thread pool, which T305's unit tests cover with stand-ins); Podman, Apptainer and Docker on
Linux (they have their own task wrappers and container lifecycles); a host where `docker stop` of eight containers at
once takes longer than here (8 GB VM, one heavy task at a time, so at most four containers overlapped); the race between
`docker run` and the signal was sampled three times, not exhausted.

Recipe (session scratchpad `T381/`): `env.sh` (worktree code + scratch install), `sampler.sh`, `cancel_driver.py`,
`run_case.sh <label> cancel <s>|timeout <min>`, `hardkill.sh`, `summarize.py`, `collate.py`.
