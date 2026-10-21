# T381 · Measure what a cancel or a time limit leaves of InterProScan's Docker containers

**Status:** todo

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
