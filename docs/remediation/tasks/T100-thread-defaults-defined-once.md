# T100 · Every available core by default, defined once

Phase 4 · effort M · depends on: T88 · spec: C4.4 (split from T88, 2026-09-28); decided 2026-09-29 (board decision 17): use every available core

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Decision (user, 2026-09-29)

**Do not set arbitrary thread numbers; maximize the threads and cores used to cut execution time**, above all for the heavy tools: f-BGM, CoreFinder, BGC-MAC/MAP, antiSMASH, DIAMOND, BiG-SCAPE, InterProScan, `cassis.pl`/MEME, starfish, CHAMOIS' HMMER and ADMET-AI/Chemprop (board decision 17). This replaces the two questions the card used to ask (which default each tool gets, and whether to cap library threads): the answers are "all available cores" and "no cap below the job's allocation". Defaults resolve to all available cores:
- **CLI:** every `--cpus` / `--threads` default is the host's CPU count (`os.cpu_count()`, honouring cgroup and affinity limits where available).
- **Snakemake:** a rule's `threads` is `workflow.cores` (Snakemake caps it at `--cores`); heavy rules get all of them, light ones may stay small.
- **Web:** the job default is the host's CPU count and the launcher slider's maximum is the server's CPU count (T61 already caps a request at `os.cpu_count()`).
- **Library thread pools** (torch, BLAS, OpenMP, CHAMOIS `--jobs`) follow the job's allocation instead of being capped below it.
- **One definition**, no scattered literals.

Two constraints go with it, and the card must state them, not hide them. **Memory** is the trade-off: BGC-MAC/MAP peaked at 15–38 GB on a 32 GB Mac, so more threads must not raise one job's memory peak beyond what the job needs, and parallel independent jobs stay bounded by Snakemake's `--resources mem_mb`. **Results must not change with the thread count** (fixed seeds).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Background (measured 2026-09-28 on branch `t88-threads-and-timeouts`, re-checked 2026-09-29)

T88 made every thread count that Snakemake, the CLI or a web job gives reach the tool's own CPU option (antiSMASH `--cpus`, f-BGM `--n_thread_*`, `cassis.pl --num-cpus`, InterProScan `--max-workers`, starfish `-T`/`hmmsearch --cpu`, DIAMOND `--threads`, BiG-SCAPE `--cores`, including the BiG-SCAPE/DIAMOND runs inside consolidation, which were a fixed 4). What is left is where the defaults come from and the tools that never received a count:

- **Thread-count defaults are written in several places, with different values.** CLI `--cpus` defaults (`src/funsuite_bgc_np/cli.py`): `mine` 8, `antismash` 8, `fbgm` 1, `icsbgc` 1, `cassis` 1, `smips` 1, `starfish --threads` 4, `consolidate` 4, `bigscape` 4, `mibig-blast` 4; `--jobs` (CHAMOIS) and `--num-workers` (ADMET-AI) default to `None`, i.e. the upstream default. `config/config.yaml` `threads`: antismash 8, fbgm 4, funbgcex 2, icsbgc 2, cassis 2, smips 2, starfish 4, corefinder 1, mibig_blast 4, bigscape 4, consolidation 4, step2/step3/step4 2, and a `tools.threads: 4` block. The rule fallbacks (`config.get("<tool>", {}).get("threads", N)` in `workflow/rules/step_0{1,2,3,4}_*.smk`) repeat those values, except Steps 2–4 whose fallback is 4 while `config.yaml` says 2. The rule scripts' own CLI modes default to 1 or 4 (`run_bigscape.py`, `run_mibig_blast.py`, `run_mining_tool.py`, `run_consolidation.py --threads 4`), and the library signatures carry their own (`run_antismash(cpus=8)`, `consolidate_sample(mibig_threads=4)`, `run_and_integrate_bigscape(bigscape_cores=4)`, ...). The web server's default is 8 (`server/app.py`, `data.get("cpus", 8)`; `pipeline_runner.py`, `cpus: int = 8`; `web/src/pages/HomePage.tsx`, `useState(8)`), the launcher slider is fixed at 1–32, and the server's cap is `max_job_cpus()`, `os.cpu_count() or 1` (`server/app.py`, T61).
- **Steps 2–4, CoreFinder and FunBGCeX have no CPU-count option today.** RAIChU (in-process), the BGC-MAC/BGC-MAP batch driver, ADMET-AI's `admet_predict` (its `--num_workers` is data-loader workers, not compute threads) and the CoreFinder driver run torch/numpy with their library defaults (all cores), so a rule's `threads` only reserves cores for them: on a shared machine or a cluster they take more than reserved. FunBGCeX is fixed at `-w 1` (T74: with more workers FunBGCeX 1.0.1 drops a genome whose analysis crashes and reports "no BGC found"), which is a correctness limit, not a default to raise. CHAMOIS `--jobs` defaults to every CPU upstream.
- **Reproducibility.** BiG-SCAPE 2.0.3 already gives different edges near the cutoff on byte-identical input in two runs (T62 saw 41 and 42 edges at cutoff 0.7), so "results do not change with the thread count" cannot be checked for its edges by exact equality (see Verify).
- Memory: Step 3 (BGC-MAC/MAP) peaked at 15–38 GB on a 32 GB Mac, and `config.yaml` declares `mem_mb: 4000` for `step3`, which bounds nothing.

## Task card

**T100 · Every available core by default, defined once** — M · spec C4.4 · depends T88 · runs after T96

Files: `src/funsuite_bgc_np/defaults.py`, `src/funsuite_bgc_np/cli.py`, `src/funsuite_bgc_np/server/app.py` + `src/funsuite_bgc_np/server/pipeline_runner.py` (default and maximum `cpus`), `web/src/pages/HomePage.tsx` + `web/src/services/api.ts` (slider default and maximum from the server), `workflow/rules/step_0{1,2,3,4}_*.smk` (`threads`), `workflow/scripts/run_*.py` (standalone defaults), `config/config.yaml` + `config/README.md`, `src/funsuite_bgc_np/bgc_mac_map_driver.py` / `corefinder_driver.py` / `admet_ai.py` / `chamois.py` (library thread pools), `tests/test_workflow_patterns.py`, `tests/test_server.py`, `web/src/tests/frontendGuidelines.test.mjs` if the launcher changes. Over budget for one commit: split the web slider into its own card at the start if needed (protocol 2), keep the definition and the CLI/Snakemake side first.

Do:
1. **One definition.** A helper `available_cpus()` in `defaults.py` (a leaf module, like `TOOL_DEFAULTS`): the CPU count this process may use, from `os.sched_getaffinity(0)` where the platform has it, lowered by a cgroup CPU quota when one is set (cgroup v2 `cpu.max`, v1 `cpu.cfs_quota_us`), else `os.cpu_count()`; at least 1. The project targets Python 3.10, so `os.process_cpu_count()` (3.13) is not available. Everything below calls it; a test fails on a new thread-count literal in `cli.py`, the rules, the rule scripts and the web server.
2. **CLI.** Every `--cpus` / `--threads` default is `available_cpus()` (help shows it), including the standalone rule-script modes; the library signatures take `None` meaning "all available" (`run_antismash(cpus=None)`, `consolidate_sample(mibig_threads=None, bigscape_cores=None)`, ...) and resolve it in one place. An explicit value always wins.
3. **Snakemake.** `threads: workflow.cores` for the heavy rules (antismash, fbgm, corefinder, mibig_blast, bigscape, smips, starfish, icsbgc, cassis, consolidation, step2, step3, step4); Snakemake caps a rule's threads at `--cores`. A rule whose tool cannot use more than one core reserves what it can use: `funbgcex_mining` (fixed `-w 1`, T74) stays at a small reservation, otherwise it would block every other rule for nothing. The `threads:` keys of `config.yaml` become optional per-rule overrides (absent by default), the literal fallbacks in the `.smk` files go, and `config/README.md` says so. Record the classification of each rule (heavy, light, why) in `config/README.md`.
4. **Web.** The job default is `available_cpus()`; the launcher slider's default and maximum come from the server (a `cpus` field in `GET /api/health` or `GET /api/tools/availability`, not the hard-coded 8 and 32), and `max_job_cpus()` reads the same helper, so a request above it is still clamped (T61's message stays).
5. **Library thread pools follow the job's allocation.** `funsuite structure`, `classify` and `bioactivity` have no `--cpus` today (only `mine`, `antismash`, `fbgm`, `icsbgc`, `cassis`, `smips`, `consolidate`, `bigscape` and `mibig-blast` do, plus starfish's `--threads`), so they gain one, and so do the standalone commands that run these tools (`bgc-mac`, `bgc-map`, `admet-ai`, `chamois`, CoreFinder's); the rules pass their `threads`, and the default is `available_cpus()`. The BGC-MAC/MAP driver, the CoreFinder driver and the `admet_predict` subprocess get the job's thread count through `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and `torch.set_num_threads` (set in the driver's environment before the libraries load), CHAMOIS gets `--jobs <threads>`, and ADMET-AI's `--num_workers` is set only if a measurement shows it shortens the run without changing the output. Never a cap below the allocation; RAIChU (in-process) is measured before it is touched. A per-tool table of "how the count reaches the tool" goes into `config/README.md` next to the README paragraph "Threads reach the tool".
6. **Memory, stated and measured.** Run the heavy steps at 1 thread and at the new default, record each one's peak resident memory (`/usr/bin/time -l` on macOS, `-v` on Linux) and its wall time, and confirm that more threads do not raise the peak beyond what one job needs. Where a rule's declared `mem_mb` is below its measured peak (Step 3 declares 4000 MB against 15–38 GB), set the declared value from the measurement, so `--resources mem_mb=<RAM>` really bounds parallel jobs; document the flag in `config/README.md` and the README.
7. **Results must not change with the thread count.** Every stochastic step keeps its fixed seed. Compare the outputs at 1 thread and at N threads: byte-identical where the tool is deterministic; for torch reductions and BiG-SCAPE state the observed deviation (floating-point last digits, or the known near-cutoff edge differences) and that no reported class, call or count changes. Say which comparisons were made, never "unchanged" without one.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_workflow_patterns.py tests/test_server.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build            # if the launcher changed
# the chosen thread count on a tool's own command line, with the default and with an explicit value
funsuite antismash data/genomes/NC_007194.1 --output-dir "$(mktemp -d)" --log-dir "$(mktemp -d)"   # command line shows --cpus <all cores>
funsuite antismash data/genomes/NC_007194.1 --output-dir "$(mktemp -d)" --log-dir "$(mktemp -d)" --cpus 2
# memory and time at 1 thread vs the default on a heavy step (BGC-MAC/MAP through Step 3), peak RSS from /usr/bin/time
/usr/bin/time -l funsuite classify results/GCA_014839625.1 --cpus 1
/usr/bin/time -l funsuite classify results/GCA_014839625.1
```

(`funsuite classify --cpus` is added by item 5.) A real Snakemake run with `--cores` set shows the heavy rules' `threads` equal to it.

Done when: no thread-count literal is left outside `available_cpus()` and the documented overrides, every default resolves to all available cores on the CLI, in Snakemake and in the web, the library thread pools follow the allocation, the memory peaks and the results at 1 and N threads are recorded honestly, and the docs and the wiring test say so.

Commit: `refactor(config): default every thread count to all available cores, defined once`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
