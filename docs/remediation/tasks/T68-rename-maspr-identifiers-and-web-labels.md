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

T13 relabelled the Step 2 A-domain engine as the FunSuite heuristic it is (`StachelhausNearestNeighbour`, `tool="Stachelhaus-NN"`, `method: funsuite-heuristic:stachelhaus-nn`), removed the dead ESM-2 loader and the `antiSMASH+MASPR` co-credit, and renamed the output file to `stachelhaus_nn_predictions.tsv`. To stay within its file budget it kept every lowercase `maspr` *identifier* (they pass the T13 verify grep, which is case-sensitive) and left the descriptive web pages untouched. Those identifiers suggested MASPR was wired when it was not.

**Narrowed by T37 (2026-09-23) — read this before doing anything.** T37 wrapped the real upstream
MASPR predictor, so the name `maspr` is no longer free: it now means *upstream MASPR* everywhere.
The id was **split**, not renamed:

| Identifier | Means, since T37 |
| --- | --- |
| `stachelhaus_nn` | the FunSuite matcher (`check_tool_health("stachelhaus_nn")`, `bootstrap_stachelhaus_nn`, `required_tools_for_step(2)`) |
| `maspr` | the upstream MASPR wrapper (`check_maspr_health`, `bootstrap_maspr`, `--engine maspr`, `funsuite maspr`, `MasprStructureStrategy`, `ToolAdapterFactory["maspr"]`, `step2.engine: maspr`, `step2.maspr_*`, `FUNSUITE_MASPR_ENV`) |

**Do not rename anything in that second row** — renaming it would break the MASPR wrapper, its
pre-flight and its Snakemake gate. What is left for this card is only the spellings that still
name the *matcher* with MASPR's name, listed below.

## Task card

**T68 · Rename the `maspr` identifiers; relabel the remaining web pages** — S · spec C1.6 · depends T13, T37
Files (matcher spellings that still carry MASPR's name): `src/funsuite_bgc_np/data/maspr/` →
`data/stachelhaus_nn/` (with `STACHELHAUS_REFERENCE_TSV` in `src/funsuite_bgc_np/step2_structure_predictor.py`
and `src/funsuite_bgc_np/setup_tools.py`; coordinate with **T72**, which may replace that file
entirely), `src/funsuite_bgc_np/server/job_manager.py` + `web/src/pages/ProgressPage.tsx` (the
step-2 stage card whose id is `maspr` but whose name is the Stachelhaus-NN matcher — it should be
`stachelhaus_nn`, and a separate MASPR card may be added when the web launcher exposes the engine),
`src/funsuite_bgc_np/server/pipeline_runner.py` (the `update_tool_status(job_id, "maspr", ...)`
calls describing the matcher), `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx:82`
(comment naming MASPR for the harvester table).
Also rename the *external predictions file* flag and parameters, which are named after MASPR but
accept any producer: `--maspr-output` / `maspr_output` / `maspr_file` → `--specificity-file` /
`specificity_file` (`src/funsuite_bgc_np/cli.py`, `src/funsuite_bgc_np/step2_structure_predictor.py`,
`tests/test_step2.py`, `docs/step_02_structure_prediction.md` §5.6, `README.md`). Do **not** touch
`--maspr-env` / `--maspr-k` / `--maspr-flank` / `--maspr-startup-timeout` / `funsuite maspr`: those
are the upstream wrapper's.
Do: apply those renames with no alias for the old names (T12 rule: unknown names fail loudly), and
check the web pages describe the matcher and MASPR as the two distinct producers they now are
(`docs/step_02_structure_prediction.md` §4.2 and §4.3).
Verify: `pytest tests/test_step2.py tests/test_tools.py tests/test_workflow_patterns.py -q`; `snakemake -n --configfile .tests/integration/config/config.yaml`; `npm --prefix web test && npm --prefix web run build`; `grep -rni "maspr" src/ web/src/ workflow/ config/ docs/ README.md | grep -v docs/remediation` → every remaining hit names the upstream wrapper of §4.3, never the matcher.
Done when: no identifier, option, file or UI string names the Stachelhaus-NN matcher `maspr`, and every surviving `maspr` spelling belongs to the upstream MASPR wrapper.
Commit: `refactor(step2): name the Stachelhaus-NN matcher's own identifiers`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
