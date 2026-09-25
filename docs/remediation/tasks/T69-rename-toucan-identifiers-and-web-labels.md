# T69 · Rename the `toucan` identifiers to `pfamwin`; relabel the remaining web page

> **Dropped (2026-09-25).** The user removed the Pfam-window classifier (`toucan` / `funsuite-pfamwin`) from the whole system on branch `remove-toucan`, so none of the identifiers this card renames exists any more. Do not start this card. The text below is kept as the record of the plan.

Phase 2 · effort S · depends on: T20 · spec: C1.2 (split from T20)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field. Efforts: S < 1 day, M 1–3 days.

## Background

T20 relabelled the Step 1 Pfam-window engine as the FunSuite heuristic it is (`PfamWindowTool`, evidence `tool_name = "funsuite-pfamwin"`, `method: funsuite-heuristic:pfamwin`, outputs `<sample>_pfamwin_*`), deleted the bundled models and moved training to `funsuite setup`, which downloads the pinned `pos50neg50` corpus, trains with fixed seeds and records held-out metrics in `pfamwin_model_card.json`. To stay within its file budget it kept every lowercase `toucan` *identifier* (they pass the T20 verify grep, which is case-sensitive): the module, the CLI subcommands, the config key, the registry key, the Snakemake rule/env/adapter, the results directory `results/<sample>/toucan/`, the assets directory `~/.funsuite/toucan/` and `FUNSUITE_TOUCAN_DIR`. It also left the About page's tool card. Those identifiers still suggest the upstream tool is wired; this card removes them. The real upstream wrapper is T49 and must not be started here.

## Task card

**T69 · Rename the `toucan` identifiers to `pfamwin`; relabel the remaining web page** — S · spec C1.2 · depends T20
Files (identifiers): `src/funsuite_bgc_np/toucan.py` → `pfamwin.py` (`*_toucan*` functions, `toucan_assets_dir`, `FUNSUITE_TOUCAN_DIR` → `FUNSUITE_PFAMWIN_DIR`, `~/.funsuite/toucan` → `~/.funsuite/pfamwin`, registry key `"toucan"`, `resolve_tool_output_dir(..., "toucan")`), `src/funsuite_bgc_np/base.py` (`STEP_TOOL_ORDER`), `src/funsuite_bgc_np/cli.py` (`funsuite toucan` → `funsuite pfamwin`, `bootstrap-toucan` → `bootstrap-pfamwin`, `--tools` help, imports), `src/funsuite_bgc_np/setup_tools.py` (`KNOWN_TOOLS`, `check_tool_health`, `bootstrap_tool`, `setup_all_tools`, imports), `src/funsuite_bgc_np/mining.py`, `src/funsuite_bgc_np/server/job_manager.py` + `pipeline_runner.py` (card id, `mining_candidates`, `_map_tool_id`), `src/funsuite_bgc_np/consolidation/parsers/toucan.py` → `pfamwin.py` (drop `output_dir_names = ("toucan",)`), `consolidation/__init__.py`, `consolidation/parsers/__init__.py`, `consolidation/etl.py`, `workflow/Snakefile` (targets), `workflow/rules/common.smk`, `workflow/rules/step_01_bgc_mining.smk` (`toucan_mining` → `pfamwin_mining`, `results/{sample}/pfamwin`), `workflow/envs/toucan.yaml` → `pfamwin.yaml`, `workflow/scripts/adapters/toucan.py` → `pfamwin.py` + `adapters/__init__.py` + `workflow/scripts/factory.py` + `run_mining_tool.py` help, `config/config.yaml` + `config/README.md` + `.tests/integration/config/config.yaml` (`toucan:` block and `step1` entry), `web/src/pages/HomePage.tsx` + `ProgressPage.tsx` (card id `toucan`), `web/src/utils/colorScales.ts` (`toucan` key), tests `tests/test_toucan.py` → `test_pfamwin.py`, `tests/test_tools.py`, `tests/test_workflow_patterns.py`, `tests/test_mining.py`, docs `README.md`, `docs/step_01_bgc_mining.md`, `docs/data_management_plan.md`, `.claude/skills/snakemake-workflow-best-practices/SKILL.md`, `CLAUDE.md`.
Files (web label still claiming the upstream tool): `web/src/pages/AboutPipelinePage.tsx:60-68` (tool card with a citation that is not even the upstream paper) — replace with the `funsuite-pfamwin` description from `README.md` § "Pfam-window classifier" and drop the citation card (it can return with T49); coordinate with T21.
Do: rename the tool id / subcommand / config key / results directory / assets directory / env var / rule / env / adapter / parser / tests to `pfamwin`, with no alias for the old names (T12 rule: unknown names fail loudly); users re-run `funsuite bootstrap-pfamwin` (or move `~/.funsuite/toucan` to `~/.funsuite/pfamwin`); existing `results/<sample>/toucan/` directories are not migrated.
Verify: `pytest tests/test_pfamwin.py tests/test_tools.py tests/test_consolidator.py tests/test_workflow_patterns.py tests/test_mining.py -q`; `snakemake -n --configfile .tests/integration/config/config.yaml`; `npm --prefix web test && npm --prefix web run build`; `grep -rni "toucan" src/ web/src/ workflow/ config/ docs/ README.md CLAUDE.md .claude/ | grep -v docs/remediation` → only the T49 notes in `src/funsuite_bgc_np/pfamwin.py` and `README.md`.
Done when: no identifier, option, file or UI string outside those notes contains `toucan`.
Commit: `refactor(pfamwin): rename the toucan identifiers to pfamwin and relabel the About page`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
