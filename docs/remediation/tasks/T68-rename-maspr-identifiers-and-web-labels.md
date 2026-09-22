# T68 · Rename the `maspr` identifiers; relabel the remaining web pages

Phase 2 · effort S · depends on: T13 · spec: C1.6 (split from T13)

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

T13 relabelled the Step 2 A-domain engine as the FunSuite heuristic it is (`StachelhausNearestNeighbour`, `tool="Stachelhaus-NN"`, `method: funsuite-heuristic:stachelhaus-nn`), removed the dead ESM-2 loader and the `antiSMASH+MASPR` co-credit, and renamed the output file to `stachelhaus_nn_predictions.tsv`. To stay within its file budget it kept every lowercase `maspr` *identifier* (they pass the T13 verify grep, which is case-sensitive) and left the descriptive web pages untouched. Those identifiers still suggest MASPR is wired; this card removes them. The real MASPR wrapper is T37 and must not be started here.

## Task card

**T68 · Rename the `maspr` identifiers; relabel the remaining web pages** — S · spec C1.6 · depends T13
Files (identifiers): `src/funsuite_bgc_np/setup_tools.py` (`"maspr"` in `KNOWN_TOOLS`, `required_tools_for_step`, `check_tool_health`, `bootstrap_tool`, `setup_all_tools`; `bootstrap_maspr`), `src/funsuite_bgc_np/base.py` (`ToolRegistry` step 2), `src/funsuite_bgc_np/cli.py` (`--engine maspr`, `--tools maspr,raichu`, `--maspr-output`/`maspr_output`, `maspr_file`), `src/funsuite_bgc_np/step2_structure_predictor.py` (`maspr_file` parameters, `engine == "maspr"`), `src/funsuite_bgc_np/server/job_manager.py` + `pipeline_runner.py` (card id `maspr`), `web/src/pages/ProgressPage.tsx` (card id `maspr`), `workflow/scripts/strategies/structure_strategies.py` (`MasprStructureStrategy`, `name = "maspr"`) + `workflow/scripts/factory.py`, `config/config.yaml` + `config/README.md` + `.tests/integration/config/config.yaml` (`step2.engine` option), `src/funsuite_bgc_np/data/maspr/` → `data/stachelhaus_nn/`, tests `tests/test_tools.py`, `tests/test_step2.py`, `tests/test_workflow_patterns.py`, docs tables in `docs/step_01_bgc_mining.md` and `README.md`.
Files (web labels still claiming MASPR): `web/src/pages/HelpPage.tsx:140`, `web/src/pages/AboutPipelinePage.tsx:133-141` (MASPR tool card with citation), `:314`, `:471`, `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx:82` (comment).
Do: rename the tool id / engine option / CLI flag / parameters / strategy / data directory to `stachelhaus_nn` (flags: `--engine stachelhaus_nn`, `--specificity-file`), with no alias for the old names (T12 rule: unknown names fail loudly); in the web pages replace the MASPR claims with the Stachelhaus-NN description from `docs/step_02_structure_prediction.md` §4.2 and drop the MASPR citation card (it can return with T37); update `docs/step_02_structure_prediction.md` §4.2 last paragraph and `config/README.md` `step2.engine` accordingly.
Verify: `pytest tests/test_step2.py tests/test_tools.py tests/test_workflow_patterns.py -q`; `snakemake -n --configfile .tests/integration/config/config.yaml`; `npm --prefix web test && npm --prefix web run build`; `grep -rni "maspr" src/ web/src/ workflow/ config/ docs/ README.md | grep -v docs/remediation` → only the T37 placeholder note in `docs/step_02_structure_prediction.md` §4.2.
Done when: no identifier, option, file or UI string outside that note contains `maspr`.
Commit: `refactor(step2): rename the maspr identifiers to stachelhaus_nn and relabel the web pages`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
