# T133 · The `bigscape_clustering` rule reads mining directories it does not declare (found in T108)

Phase 4 · effort S · depends on: T108 (`bigscape.py`, `cli.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T108)

T108 made the `bigscape_clustering` rule's input a defined set: `funsuite bigscape <results/<sample>>` selects (`bigscape.select_bigscape_inputs`) every `.gbk` below the directory except those below the results directories of other steps and consolidation (`base.NON_MINING_RESULT_DIRS`) and antiSMASH's multi-region whole-record GenBank, copies them to `<output dir>/funsuite_input/` and gives BiG-SCAPE only that directory. Two gaps were recorded, not fixed:

- **The scope is "the sample directory", not "the rule's declared inputs".** The rule declares the active mining tools' directories (`get_primary_mining_dirs`), but `workflow/scripts/run_bigscape.py` passes `Path("results") / sample`, so the `.gbk` files of a mining tool that is no longer in `tools.step1` but whose directory is still on disk (an earlier run) are read too: a stale file read as a current result. Consolidation's `extract_predictions` has the same property for its parsers (any tool directory under the sample is read), so the decision is about both.
- **FunBGCeX writes every BGC GenBank twice** (`funbgcex/all_clusters/<organism>_BGCs/` and `funbgcex/results/<stem>_results/BGCs/`, byte-identical). BiG-SCAPE 2.0.3 drops byte-identical duplicates itself (`file_input/load_files.py: remove_duplicate_gbk`, by content hash), so the results are not doubled, but the manifest lists both copies (20 of the 26 inputs of a real NC_007199.1 run) and both are copied to `funsuite_input/`.

## Task card

**T133 · The rule reads what it declares** — S · spec — · depends T108

Files: `workflow/scripts/run_bigscape.py`, `workflow/scripts/adapters/bigscape.py`, `src/funsuite_bgc_np/cli.py` (`bigscape` command), `src/funsuite_bgc_np/bigscape.py` (`select_bigscape_inputs`), `workflow/rules/step_01_bgc_mining.smk` (only if the declared input changes), `tests/test_bigscape.py`, `tests/test_workflow_patterns.py`, `docs/step_01_bgc_mining.md`, `config/README.md`.

Do:
1. Let the command take the tool directories to read (for example repeated positional paths or `--only <tool>[,<tool>...]` under the sample), have the adapter pass the rule's declared `smk.input` directories, and select only below those; a sample directory given alone keeps today's behaviour.
2. Decide, and record in the docs, whether the two FunBGCeX copies should be read once (skip `all_clusters/` beside `results/<stem>_results/BGCs/`, or drop byte-identical files by hash before staging). Do not name upstream tool directories in the selection unless a fact about that tool's output is cited.
3. Decide whether `extract_predictions` should also be limited to the tools listed in `tools.step1` (it reads any tool directory present); if yes, that is its own change with its own test.

Verify: a test with a sample tree holding `antismash/` and a leftover `fbgm/` (not declared) reads only `antismash/`; the manifest of a real run (`funbgcex_mining` + `bigscape_clustering` on NC_007199.1, ~20 s) lists each FunBGCeX record once if item 2 says so; `ruff check src workflow tests`, `snakefmt --check workflow Snakefile`, `python -m pytest -m "not integration" -q`, `snakemake -n --configfile .tests/integration/config/config.yaml`.

Commit: `fix(bigscape): read only the mining directories the rule declares`
