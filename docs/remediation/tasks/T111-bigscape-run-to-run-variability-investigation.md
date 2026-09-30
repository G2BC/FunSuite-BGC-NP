# T111 · Investigation: BiG-SCAPE 2.0.3 gives different edges on byte-identical input; find out what can be fixed and record the rest (found in T62)

Phase 4 · effort M · depends on: T99, T105; after T100 (the `--cores` default) and T108 (`bigscape.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- Observed in T62/T64 (session notes; not re-run here): three runs of BiG-SCAPE 2.0.3 on the same staged Af293 input at one cutoff gave 41, 42 and 43 edges. `docs/step_01_bgc_mining.md:149` already says the run is "not run-to-run reproducible (family numbers, edge order and a few borderline edges change), which is why reuse rests on this record", but the counts and the cause are not documented, and `AGENTS.md` asks for a fixed seed on every stochastic step.
- What FunSuite passes: `bigscape.py:750-783` builds `python -m big_scape cluster -i ... -o ... -p ... --label ... --classify ... --gcf-cutoffs ... --include-gbk '*' --quiet [--cores N] [--no-trees] [--force-gbk] [--mix] [--include-singletons] [--reference-dir ...]`; no seed option, no `PYTHONHASHSEED` (the subprocess environment of `tool_envs.tool_subprocess_env` only puts the env's `bin/` first on `PATH`). `--cores` defaults to 4 (`:656`), and T100 changes that to every available core.
- What the installed source shows (`~/miniforge3/envs/funsuite-bigscape/lib/python3.11/site-packages/big_scape`, 2.0.3, read on 2026-09-29): no user-facing seed option in `cli/cli_common_options.py`; `random` is used only for temporary table names (`network/network.py:474`, `comparison/binning.py:42`, `genbank/gbk.py:54`); the connected-component start edge is picked with `LIMIT 1` and no `ORDER BY` (`network/network.py:310-383`, `get_random_edge`), which affects component numbering rather than membership; pairwise comparison runs in a `ProcessPoolExecutor` (`comparison/workflow.py:14`, batches by core count `:81-103`). Whether the edge differences near the cutoff come from batch/thread scheduling, from Python hash order of sets, or from floating-point accumulation is **not known**.

## Task card

**T111 · Find out why BiG-SCAPE's edges move, fix what upstream allows, record the rest** — M · spec — · depends T99, T105 (after T100, T108)

Files: `src/funsuite_bgc_np/bigscape.py`, `src/funsuite_bgc_np/tool_envs.py` (only if an environment variable is set), `tests/test_bigscape.py`, `docs/step_01_bgc_mining.md`, `config/README.md` (only if a config key appears), `docs/remediation/tasks/` (a note in this card's Reporting is enough; scratch scripts stay out of the repository).

Do (an investigation: measure first, change only what a measurement supports; never patch or wrap BiG-SCAPE's algorithm, only use options and environment it supports):
1. **Fix one input.** Stage the candidates of one real sample once (the Af293 staged input of T62, or `tests/fixtures/bigscape/`'s records) into a scratch directory and reuse those files for every run below; run each variant at least 5 times with a fresh output directory each time, in `~/miniforge3/envs/funsuite-bigscape` (`funsuite-bigscape`, SQLAlchemy 2.0.2; a run takes about 15 s on Af293). Never touch `results/` of the main checkout.
2. **Variants.** (a) the default; (b) `--cores 1`; (c) `PYTHONHASHSEED=0` with the default cores; (d) both; (e) any option that `python -m big_scape cluster --help` of 2.0.3 lists as affecting comparison order or extension (read the help and `cli_common_options.py` first; do not guess flag names).
3. **Compare canonically**: the edge set as unordered pairs of GenBank names with the distance rounded to 6 decimals, the families as a partition of the records (family numbers are labels, not results), the number of singletons. Report per variant: identical runs / N, and the edges that differ with their distances relative to the cutoff.
4. **Outcomes.** If a variant makes every run identical: set it in `run_bigscape` (environment variable or flag), add it to the cache key and the run manifest, record it in `metadata.bigscape` only if the contract already types it (T64's `BigscapeMetadata`; a new field means models.py, bgc.ts and the dictionary together), and pin it with a test on the command line. If none does: write into `docs/step_01_bgc_mining.md` exactly which quantities vary (with the numbers from step 3), which do not, and that upstream offers no seed; say the same in the run's manifest text that already records reuse. Either way, state the result for the threads question of T100 (results at 1 and N threads).
5. Do not "stabilise" the output by post-processing edges (dropping borderline edges, averaging runs): that would be inventing a result.

Verify: the scratch measurements above, reported as a table (variant, runs, identical, differing edges); then

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_bigscape.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
```

Done when: the cause of the run-to-run edge differences is identified or reported as unknown after the listed variants, any setting that removes it is applied and pinned, and the docs state what is and is not reproducible with the measured numbers.

Commit: `docs(bigscape): measure BiG-SCAPE's run-to-run variability; apply the setting that removes it` (or `fix(bigscape): ...` when a setting is applied)

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.

## Result (2026-09-30, branch `t111-bigscape-run-to-run-variability`)

The measurements, the table and the upstream file:line for every cause are in `docs/step_01_bgc_mining.md` (*Reproducibility of a run*). In short, and correcting the facts this card listed as "known":

- **Distances and edges moved because of Python's per-process string-hash seed, not because of the core count.** Upstream numbers its records by iterating a `set` of `GBK` objects hashed by a string; that sets the orientation of each compared pair, and the default `glocal` distance is asymmetric (LCS by `difflib.SequenceMatcher`, `comparison/lcs.py:41`). With a random seed 135 to 141 of 2011 pairs changed between runs (3 to 4 of 780 on T100's input) at 1, 4 and 10 cores alike; T100's two identical 1-core runs were chance. `PYTHONHASHSEED=0` removes it (variant (c) and (d) of the card): identical distances and edges at every core count, no cost, so `run_bigscape` sets it (cache key and manifest `environment`) and `--cores` stays every core.
- **`get_random_edge` (`LIMIT 1`) is dead code** in 2.0.3: components come from `DBAdjList` and `dfs`. `random` only names temporary tables. `ProcessPoolExecutor` scheduling changed neither a distance nor the `.network` edge order once the seed was fixed (measured at 1, 4 and 10 cores, 5 runs each).
- **The families are the residual**: `AffinityPropagation` is called without `random_state` (default `None` in the installed scikit-learn 1.9.1), so tie-breaking follows numpy's unseeded RNG. Seeding it needs a launcher around upstream's entry point, which this card forbids; measured and handed to T135.
- Option (e): `--alignment-mode global` makes the distances symmetric but is another computation (0 edges at 0.3 instead of 4); `--extend-strategy greedy` does not remove the variation (91 pairs). Neither is applied.
- Threads (T100's question): with the seed fixed the results are identical at 1, 4 and 10 cores; 59 s, 23 s and 16 s on the Af293 candidates (36 s and 9 s on the slices).
