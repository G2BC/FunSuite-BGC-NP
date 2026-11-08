# T760 · The memory floor of a run with DeepTMHMM2 is doubled

**Status:** done (t760-deeptmhmm2-memory-floor-doubled, this commit; the six test files that pin the floor: 491 passed; the unit tier, ruff and the docs scans are in the pull request's local CI summary)

**Feature:** BGC Annotate

BGC Annotate · effort S · depends on: T482 (the floor), T657 (the native route reads the same number) · the user, 2026-11-08: "threshold was set from Af293's peak — double this threshold, at least. Many fungal genomes are bigger then Af293."

## What happened

A web job on *Rickiella edulis* (`Redulis_v2.2.1_nuclear_v6_final`, commit 6ba76212, Docker Desktop's "8 GB" VM: `MemTotal` 8,319,504,384 bytes = 7,934 MiB, arm64, the InterProScan images emulated) passed the pre-flight. T482's floor was 7,680 MiB, set from Af293's peak (7.4 GB = 6.9 GiB) plus about 0.5 GiB for the engine's processes. BGC Mining took 7 h 40 min. In BGC Annotate, `interproscan_ingest` ran one chunk of all 512 BGC proteins, and 95 minutes in, the DeepTMHMM2 task died. Nextflow printed only `Join mismatch for the following entries` and `A DataflowVariable can only be assigned once`. The chunk failed, then `localization`, `transcription_factors`, `catalytic_integrity`, `p450` and `virulence_families` failed for want of its run. BGC Annotate exited 1, and the web job stopped before Chemical Classification, 9.5 hours after it started.

The cause is in Docker Desktop's own VM log (`~/Library/Containers/com.docker.docker/Data/log/vm/init.log`, components `kmsg` and `oom-tracer`). At 05:49:12Z the VM ran out of memory as a whole (`global_oom`, `CONSTRAINT_NONE`). The kernel killed `python3.12` (pid 77011) with `anon-rss:7719088kB` and 242,962 pages in swap: 7.36 GiB resident and 0.93 GiB swapped, 8.3 GiB in all, with the VM's 1 GiB swap full. That process is DeepTMHMM2 in `interpro/deeptmhmm2:0.1.0-ffccb76`. The OOM report's process table lists no other container, so DeepTMHMM2 was not competing with another member. The scope's longest protein is 5,677 residues; 63 of the 514 exceed ESM-2's 1,022-token window and 3 exceed 3,000. So for this genome the floor admitted a VM too small for one DeepTMHMM2 task, and 8.3 GiB is a lower bound of the peak, not the peak.

## The decision

The user: double the threshold at least, because many fungal genomes are bigger than Af293. `TOOL_DEFAULTS["bgc_annotate"]["deeptmhmm2_min_engine_memory_mb"]` goes from 7,680 to **15,360 MiB**, exactly twice. It now refuses Docker Desktop's "8 GB" setting. The "16 GB" setting is expected to report about 15.9 GiB and pass, but that was not measured: changing the user's Docker settings was not part of the card.

## What changed

- `defaults.py`: the number and its comment (the measurement and the decision).
- `interproscan.py`:
  - `DEEPTMHMM2_MEASURED_MEMORY` is the one sentence both refusals (`engine_memory_problem`, `native_memory_problem`) give for the measured memory: Af293's 7.4 GB and *R. edulis*'s 8.3 GiB.
  - Both refusals now say "until it reports at least <floor> MiB" / "with at least <floor> MiB per DeepTMHMM2 task", not a hard-coded "8 GB or more".
  - `run_interproscan_on_proteins` reads the engine again when it starts. It now **refuses a run with DeepTMHMM2 below the floor before Nextflow starts** (`InterProScan was not started: <the pre-flight's sentence>`), because a web job's pre-flight ran hours earlier and the VM can be resized or restarted in between. Before, the run only printed "the engine's 7934 MiB are below the 8192 MiB a DeepTMHMM2 task asks ... Nextflow's executor is given 8192 MiB" and went on until the kernel killed the task.
  - The progress line of a raised executor no longer says "a DeepTMHMM2 task asks". Once the floor is above `LARGEST_TASK_MEMORY_MB`, only a run without DeepTMHMM2 can have its executor raised, so it now says "the largest task of the members can ask".
- Tests:
  - The `run_host` fixture of `test_interproscan.py` and the engine stand-in of `tests/annotation_interproscan_testkit.py` report 16 GiB, so their runs are ones the pre-flight admits.
  - The boundary table now says the "8 GB" VM and 7,680 MiB are refused and 15,360 MiB passes.
  - A new test: the pre-flight passes on 16 GiB, the engine reports the "8 GB" VM when the run starts, the run is refused and Nextflow is never called; a Pfam-only run on the same engine is not judged.
  - The run-record test covers both cases: a run above the floor (executor not raised), and a Pfam-only run on the "8 GB" VM (executor raised, said in the progress).
  - The pinned numbers of `test_interproscan_native.py`, `test_deeptmhmm2_switch.py`, `test_annotation_localization.py`, `test_annotation_tf.py` and `test_pipeline_runner.py` are updated.
- Docs: `bgc_annotate.md` §12 item 9, the T655 and T657 passages, `bgc_mining.md`, `linux_host.md`, `tool_notes.md`, `setup_assets.md`, `features_and_rules.md` BA-20, `CLAUDE.md` and `CHANGELOG.md`.

The floor is in no cache key. Reconciliation reads a named list of thresholds, and the run record's `engine_memory_required_mb` is provenance only. A cached tree's annotator chunks are therefore kept.

## Found, and done in their own cards (the user, 2026-11-08: "Problems to be addressed")

1. A failed chunk's evidence was deleted while the message said it was kept: **T761**.
2. DeepTMHMM2's own task asked 8 GiB, which Docker enforces as the container's limit: **T762**.
3. A web job stopped when BGC Annotate exited 1, although its report was valid and degraded: **T763**.
