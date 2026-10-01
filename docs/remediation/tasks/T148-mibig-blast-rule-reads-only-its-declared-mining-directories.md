# T148 · the `mibig_blast` rule parses every tool directory under the sample, not the mining tools it declares (found in T146)

Phase 4 · effort S · depends on: T146 (`funsuite consolidate --only` and the shared helpers, which this mirrors) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T146)

T133 made the `bigscape_clustering` rule and T146 the `bgc_consolidation` rule read only the mining directories they declare (`--only`). The third rule that reads the tools' predictions is `mibig_blast`: it declares `get_primary_mining_dirs` (the active mining tools' directories), and its script (`workflow/scripts/run_mibig_blast.py`, through `MibigBlastAdapter`) runs `funsuite mibig-blast results/<sample>`, whose `ConsolidationEngine.mibig_blast_sample` calls `extract_predictions(sample_dir, ...)` with no `only`. So a tool directory left under the sample by an earlier run (a leftover `icsbgc/` beside `tools.step1: [antismash, funbgcex, mibig_blast, consolidate]`) is searched against MIBiG as if it were a current result and its ranking is written into `results/<sample>/mibig_blast/<sample>_mibig_blast.{tsv,json}`. Verified in the code on 2026-09-30, not run.

A second effect appears with T146: consolidation reuses that summary only when it records the same search (same query proteins, database content and E-value, T98). With a leftover directory the rule's summary holds the leftover's query proteins and consolidation, which now leaves the directory out, no longer matches it, so it searches again (correct, only slower). Without a leftover the two agree and the summary is reused, as before.

## Task card

**T148 · The `mibig_blast` rule reads what it declares** — S · spec — · depends T146

Files: `src/funsuite_bgc_np/consolidation/etl.py` (`mibig_blast_sample(only=)`, passed on to `extract_predictions`, validated before the genome is loaded), `src/funsuite_bgc_np/cli.py` (`mibig-blast --only`, through `_only_argument` with the label `mibig-blast --only`), `workflow/scripts/adapters/mibig_blast.py` (`only_options`), `workflow/scripts/run_mibig_blast.py` (the rule passes `declared_subdirectories(sample_dir, smk.input)`; the standalone script takes `--only`), `tests/test_mibig_blast.py`, `tests/test_workflow_patterns.py` (`TestMibigBlastWiring`), `docs/step_01_bgc_mining.md` (the "no counterpart there yet, T148" sentence in §2.2), `config/README.md`, `README.md`.

Do:
1. `funsuite mibig-blast <sample> --only DIR[,DIR...]` with the meaning `funsuite consolidate --only` has (T146): only those directories are searched for tool outputs, a missing or outside directory is an error naming it before any work, no `--only` reads every directory as today.
2. The rule and adapter pass the rule's declared directories; the standalone `run_mibig_blast.py` takes `--only`.
3. Tests, as T146's: a tmp sample with `antismash/` and a leftover `icsbgc/` (real `extract_predictions`, the DIAMOND call replaced) searches only the first with `--only`, both without; every flag the adapter emits is accepted by the real `funsuite mibig-blast` parser; a wrong `--only` fails before the pre-flight.
4. Live check as T146's: the Snakemake `mibig_blast` rule on the Af293 sample with a leftover `icsbgc/` (real DIAMOND): base searches the 105 candidates, the branch 101; then `bgc_consolidation` reuses the rule's summary (`reused_from` set) instead of searching again.

Verify: the tests above; the live check; `ruff check src workflow tests`, `snakefmt --check workflow Snakefile`, `python -m pytest -m "not integration" -q`, `snakemake -n --configfile .tests/integration/config/config.yaml`.

Commit: `fix(mibig-blast): the mibig_blast rule searches only the mining directories it declares`
