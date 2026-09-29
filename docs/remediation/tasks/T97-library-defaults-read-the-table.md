# T97 · Library signatures read `TOOL_DEFAULTS` (split from T62)

Phase 4 · effort S · depends on: T62 · spec: C4.4

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why (from T62, 2026-09-28)

T62 added `src/funsuite_bgc_np/defaults.py` (`TOOL_DEFAULTS`), made `config/config.yaml`, every `funsuite` threshold flag, the six Step 1 adapters, the Step 1 rules and the rule scripts read it or pass only what is set. It stopped at the card budget before the package's own function signatures, which still repeat the values as literals. They matter: the web runner (`server/pipeline_runner.py` → `mining.discover_bgcs`) passes none of these thresholds, so a web job runs on exactly these literals. `tests/test_workflow_patterns.py::TestThresholdsDefinedOnce::test_library_defaults_equal_the_table` pins every one of them to the table meanwhile, so they cannot drift, but each is still a second copy.

Literal defaults left (line numbers at T62's commit):
- `fbgm.py`: `run_fbgm` (`pred_score_top_ratio=0.01`, `n_submodel=16`, `:639-641`) and `FBGMTool.run`, which pops the same values with literal fallbacks (`:861-863`).
- `funbgcex.py`: `run_funbgcex` (`mode="all"`, `gap=2500` … `additional_genes=0`, `:355-363`).
- `icsbgc.py`: `DEFAULT_EVALUE_THRESHOLD = 1e-4` (`:105`).
- `mibig_blast.py`: `KCB_EVALUE = 1e-5` (`:76`), antiSMASH's fixed value, the default of three functions. Decide whether it stays the upstream constant (then keep the pin) or reads the table.
- `bigscape.py`: `run_bigscape(cutoff=0.30, classify="category")` (`:583-584`) and `parse_bigscape_results(cutoff=0.30)` (`:761`).
- `consolidation/etl.py`: `ConsolidationEngine.__init__` (`min_overlap_bp=1`, `min_overlap_fraction=0.0`, `:72-73`), `consolidate_sample` / `mibig_blast_sample` (`mibig_evalue=1e-5`, `:102`, `:392`), `run_and_integrate_bigscape` (`bigscape_cutoff=0.30`, `bigscape_classify="category"`, `:565-566`), module `consolidate_sample` (overlap + `mibig_evalue`, `:1036-1041`).
- `consolidation/merger.py` (`ConsensusMerger.__init__`) and `consolidation/consolidator.py` (`sweep_consensus_windows`): the overlap pair.
- `mining.py`: `run_antismash(annotation_profile="comprehensive")`.

Related gaps T62 noticed and left:
- `consolidate_sample` receives `bigscape_cutoff` / `bigscape_classify` through `**kwargs`, which both `ConsolidationEngine.consolidate_sample` and `run_and_integrate_bigscape` also accept, so a misspelt keyword is swallowed silently. Name them explicitly in both signatures.
- `funsuite mine` has no `--icsbgc-evalue`: the icsbgc threshold is reachable from `funsuite icsbgc` and Snakemake only.

## Task card

Files: `src/funsuite_bgc_np/{fbgm,funbgcex,icsbgc,mibig_blast,bigscape,mining}.py`, `src/funsuite_bgc_np/consolidation/{etl,merger,consolidator}.py`, `tests/test_workflow_patterns.py`.
Do: each default above reads `TOOL_DEFAULTS` (import `from .defaults import TOOL_DEFAULTS`; `defaults.py` imports nothing from the package, so there is no cycle) or, where every caller passes the value, loses its default. Name `bigscape_cutoff` / `bigscape_classify` in the two consolidation signatures. Replace the pin test's literal list with a sentinel check (patch `TOOL_DEFAULTS`, as `test_cli_defaults_are_read_from_the_table` does; note that signature defaults are bound at import, so the check must read `inspect.signature` against the table or reload the module). No value changes.
Verify: `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `grep -nE "= ?(0\.30|1e-5|1e-4|2500|15000)\b" src/funsuite_bgc_np/{fbgm,funbgcex,icsbgc,bigscape}.py src/funsuite_bgc_np/consolidation/*.py` is empty (or each remaining hit is justified).
Commit: `refactor(config): library defaults read TOOL_DEFAULTS`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
