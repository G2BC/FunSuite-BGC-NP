# T144 · `funsuite setup` says "not on PATH or not running" for a stopped Docker even when InterProScan is installed and its engine is recorded, and names no remedy (found in the end-to-end runs)

Phase 4 · effort S · depends on: T139 (`cassis.py`; run one after the other); before T131 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

The third end-to-end session noted that with Docker not running, the InterProScan engine is reported as "not on PATH or not running". The question was whether the message tells "docker not installed" from "daemon not running" and names the remedy. It does in one place and not in the other. Reproduced today **without stopping the user's Docker**, by pointing the client at a socket that does not exist (`DOCKER_HOST=unix:///nonexistent-funsuite-probe.sock`, the package's functions called from the worktree):

- `cassis.container_engine_problem("docker")` (`cassis.py:810-825`) answers `'docker info' failed: failed to connect to the docker API at unix:///nonexistent-funsuite-probe.sock; check if the path is correct and if the daemon is running: dial unix ...: connect: no such file or directory`, and `'docker' not found on PATH` when the binary is missing: the two cases are told apart.
- **The pre-flight path is adequate.** `--check-only`, every command's pre-flight and the launcher's availability go through `interproscan_container_problems` (`cassis.py:863-889`): "InterProScan runs its member tools in docker containers ('funsuite setup' pulled them with docker), but 'docker info' failed: <daemon error>. Start docker, or rerun 'funsuite setup' with another engine available." It names the recorded engine and the daemon error; the remedy is generic ("Start docker").
- **The install path is not.** `bootstrap_interproscan` (`cassis.py:1487-1493`), run by every `funsuite setup` and `funsuite setup --tools smips`, checks the recorded engine with `container_engine_problem`; when it fails it calls `detect_container_engine()` (`:828-833`), which discards each engine's own reason and returns `None`, and then prints `interproscan_no_engine_hint()` (`:836-845`): "none is usable here (docker, podman, apptainer, singularity: not on PATH or not running). Install or start one and rerun 'funsuite setup', ...". It does not say that Docker is the recorded engine and is only stopped, nor that the install on disk is intact ("InterProScan 6.0.2.2 already installed" is printed only once an engine is found), and it lists four engines with one shared reason. `open -a Docker` appears nowhere in `src`, `README.md` or `docs`.

## Task card

**T144 · Say which engine failed and why during setup, and name the remedy** — S · spec —

Files: `src/funsuite_bgc_np/cassis.py`, `tests/test_cassis.py` (`test_container_engine_problem_and_detection`, `:676-690`, is the pattern), `README.md` (the InterProScan/SMIPS install note), `docs/step_01_bgc_mining.md` (the SMIPS section).

Do:
1. A sibling of `detect_container_engine` returns each engine's `container_engine_problem` (or `None` for a usable one); `interproscan_no_engine_hint` lists them one per engine ("docker: 'docker info' failed: ... ; podman: 'podman' not found on PATH; ...") and, when an install record names an engine and the install is intact, says "InterProScan 6.0.2.2 is installed in <dir>; only the container engine is unreachable".
2. A remedy line by platform: macOS with `docker` on the PATH and a failed `docker info`: "start Docker Desktop (`open -a Docker`) and wait until `docker info` answers, then rerun"; Linux: "start the daemon (`sudo systemctl start docker`, or `systemctl --user start podman.socket`)". Add the same line to `interproscan_container_problems`'s message.
3. Tests: no engine on the PATH; docker present but its daemon down (the fake `docker` script of the existing test); a recorded engine that is down with an intact install; each message names its engine and, on macOS, `open -a Docker` (patch `sys.platform`).

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_cassis.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
# a dead daemon without stopping Docker: point the client at a socket that does not exist
DOCKER_HOST=unix:///nonexistent-probe.sock funsuite setup --check-only --tools smips
DOCKER_HOST=unix:///nonexistent-probe.sock funsuite setup --tools smips --skip-snakemake-envs   # install path: names docker, its error, and the remedy
```

Done when: both messages (pre-flight and install) name the engine that failed and its own reason, tell "not found" from "daemon not reachable", say the InterProScan install is intact when it is, and name the platform's remedy.

Commit: `fix(setup): name the failing container engine, its reason and the remedy when InterProScan cannot start one`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
