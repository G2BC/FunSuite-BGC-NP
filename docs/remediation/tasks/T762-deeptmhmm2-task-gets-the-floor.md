# T762 · Each DeepTMHMM2 task is given the floor for every attempt

**Status:** done (t760-deeptmhmm2-memory-floor-doubled, with T760, T761 and T763; `tests/test_interproscan.py`, `tests/test_interproscan_native.py`: 139 passed, ruff 0; Nextflow's behaviour checked live, below)

**Feature:** BGC Annotate

BGC Annotate · effort S · depends on: T482, T760 (the floor), T591 (the run config's `withName` selectors) · found by T760 · the user, 2026-11-08: "Problems to be addressed"

## The problem

Upstream asks `8.GB * task.attempt` for DeepTMHMM2 (`mem_high`, `conf/profiles/base.config`), and retries an exit of 130-145 up to 3 times. Nextflow passes a task's memory to Docker and Podman as the container's limit. A protein set whose DeepTMHMM2 needs more than 8 GiB (*R. edulis* passed 8.3 GiB, T760) is therefore killed at 8 GiB. Its second attempt asks 16,384 MiB, which the executor (the engine's memory) cannot start on a "16 GB" Docker Desktop VM (about 15.9 GiB). The doubled floor alone would not have saved the run.

## Checked live (Nextflow 26.04.3 of `funsuite-smips`, Docker Desktop, a 1-process scratch pipeline)

- A `withName: 'RUN_DEEPTMHMM2_.*' { memory = '15360 MB' }` beats the `mem_high` label: `task.memory` is 15 GB.
- The container is started with `docker run -i --cpu-shares 1024 --memory 15360m ...`.
- A second `process { withName: 'RUN_DEEPTMHMM2_.*' { beforeScript = ... } }` block (the native route's) is merged into the same task.

## What changed

- `interproscan.deeptmhmm2_task_memory_mb(applications, executor_memory)` gives the floor, `deeptmhmm2_min_engine_memory_mb()`, never more than the executor. It gives `None` without DeepTMHMM2, or when the engine's memory is unknown (Apptainer, Singularity); upstream's label then stands.
- `run_config_text(..., deeptmhmm2_memory=)` writes the selector into its `process {}` block (`DEEPTMHMM2_PROCESSES`).
- The run records `scheduling.deeptmhmm2_task_memory_mb` (data dictionary §0d; absent in a record written before) and says it in its progress.
- No cache key moves: the scheduling is never in one.

**Why the floor and not the whole engine** (the recommendation was "the engine's memory"): on Docker Desktop's "16 GB" VM the two are nearly the same. On a bigger engine, or natively on the EBC host (503 GB, twelve runs at once, each with its own executor), the whole executor would make every DeepTMHMM2 task of a run wait for every other member. With the floor, other members still run beside it.

Tests: a unit test of the function and the config line; the full-run golden asserts the selector and the record field. Docs: `bgc_annotate.md` §12 item 9, `data_dictionary.md` §0d, `CLAUDE.md`, `CHANGELOG.md`.
