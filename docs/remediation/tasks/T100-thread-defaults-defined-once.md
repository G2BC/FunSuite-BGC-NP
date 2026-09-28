# T100 · Thread-count defaults defined once; threads for the torch-based steps

Phase 4 · effort S · depends on: T88 · spec: C4.4 (split from T88, 2026-09-28)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (measured 2026-09-28 on branch `t88-threads-and-timeouts`)

T88 made every thread count that Snakemake, the CLI or a web job gives reach the tool's own CPU option (antiSMASH `--cpus`, f-BGM `--n_thread_*`, `cassis.pl --num-cpus`, InterProScan `--max-workers`, starfish `-T`/`hmmsearch --cpu`, DIAMOND `--threads`, BiG-SCAPE `--cores`, including the BiG-SCAPE/DIAMOND runs inside consolidation, which were a fixed 4). Two things were left because they need a decision, not a mechanical change:

- **Thread-count defaults are still written in several places, with different values.** CLI `--cpus` defaults (`src/funsuite_bgc_np/cli.py`): `mine` 8, `antismash` 8, `fbgm` 1, `icsbgc` 1, `cassis` 1, `smips` 1, `starfish --threads` 4, `consolidate` 4 (new in T88), `bigscape` 4, `mibig-blast` 4. `config/config.yaml` `threads`: antismash 8, fbgm 4, funbgcex 2, icsbgc 2, cassis 2, smips 2, starfish 4, corefinder 1, mibig_blast 4, bigscape 4, consolidation 4, step2/step3/step4 2. The rule fallbacks (`config.get("<tool>", {}).get("threads", N)` in `workflow/rules/*.smk`) repeat the config values, except Steps 2–4, whose fallback is 4 while `config.yaml` says 2. The web server's default is 8 (`server/app.py`, `run_pipeline_worker`), the rule scripts' CLI modes use 1 or 4, and the library signatures carry their own (`run_antismash(cpus=8)`, `consolidate_sample(mibig_threads=4)`, `run_and_integrate_bigscape(bigscape_cores=4)`, ...). T62 made thresholds single-source (`defaults.TOOL_DEFAULTS`) and left thread counts to T88; the T62/T88 pattern (table → config → CLI default → adapter passes the key only when set) would apply here too, but which value each tool should default to is a choice.
- **Steps 2–4 and CoreFinder have no CPU-count option.** RAIChU (in-process), the BGC-MAC/BGC-MAP batch driver, ADMET-AI's `admet_predict` (its `--num_workers` is data-loader workers, not compute threads) and the CoreFinder driver run torch/numpy with their library defaults (all cores). The rule's `threads` for them only reserves cores, so on a shared machine or a cluster they use more cores than reserved. Capping them (e.g. `OMP_NUM_THREADS`/`MKL_NUM_THREADS`/`torch.set_num_threads` in the driver environments, from the rule's `threads`) would honour the reservation but can make a run much slower than today on a workstation (Step 3 already takes ~1 h on a 30-BGC genome here).

## Task card

**T100 · Thread-count defaults defined once; threads for the torch-based steps** — S · spec C4.4
Files: `src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/cli.py`, `src/funsuite_bgc_np/server/app.py` + `server/pipeline_runner.py` (default `cpus`), `workflow/rules/step_0{1,2,3,4}_*.smk` (fallbacks), `config/config.yaml` + `config/README.md`, `src/funsuite_bgc_np/bgc_mac_map.py` / `corefinder.py` / `admet_ai.py` (only if the user chooses to cap library threads), `tests/test_workflow_patterns.py`.
Do: ask the user (1) which default thread count each tool gets (proposal: the `config.yaml` values, with the CLI and the web default taking them from one `TOOL_THREADS` table pinned to `config.yaml` by a test, and the rule fallbacks removed or read from the same table), and (2) whether the rule's `threads` should cap the torch/BLAS threads of Steps 2–4 and CoreFinder. Implement what is decided; never change a default silently.
Verify: `python -m pytest tests/test_workflow_patterns.py -q`; `python -m pytest -m "not integration" -q`; `snakemake -n --configfile .tests/integration/config/config.yaml`; a real run showing the chosen thread count on the tool's command line.
Commit: `refactor(config): define thread-count defaults once`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
