# T68 · Name the Stachelhaus-NN matcher's own web identifiers

Phase 2 · effort S · depends on: T13, T37, T72 · spec: C1.6 (split from T13) · reviewed 2026-09-28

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

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Nothing has been renamed yet. Two changes to the scope:
- **The data directory moves to T72.** T72 decides whether `src/funsuite_bgc_np/data/maspr/` survives at all: the recommended option fetches the full table at setup and deletes the bundled one. So do T72 first; this card no longer touches `data/maspr/` or `STACHELHAUS_REFERENCE_TSV`.
- **The flag rename is optional and out of this card's budget.** `--maspr-output` / `maspr_output` / `maspr_file` appear in about 15 files (`cli.py:1138-1139,1224,2345-2346,2390,3049`; `step2_structure_predictor.py:40,1058,1200,1325,1456,1494,2557,2570,2752,2760,2994,3009,3063`; `workflow/scripts/factory.py:109`; `workflow/scripts/strategies/structure_strategies.py:19`; `workflow/scripts/adapters/maspr.py:17`; `config/README.md:95`; `web/src/pages/AboutPipelinePage.tsx:177`; `tests/test_step2.py`; `docs/step_02_structure_prediction.md` §4.3, §5.6, §5.8; `README.md:672-677,997`). Since T37 the flag's main documented producer is `funsuite maspr`'s own JSON, so the name is no longer misleading, and a rename without an alias breaks existing command lines. The internal parameter is already `precomputed_file`. Recommendation: drop it. If the user wants it, split it into its own card first.

## Task card

**T68 · Name the Stachelhaus-NN matcher's own web identifiers** — S · spec C1.6 · depends T13, T37, T72
Files (line numbers as of `cb5c3ea`):
- `src/funsuite_bgc_np/server/job_manager.py:32`: the Step 2 stage card whose id is `maspr` but whose name is the Stachelhaus-NN matcher becomes `stachelhaus_nn`. A separate MASPR card belongs to the launcher card that exposes `--engine maspr`, not to this one.
- `web/src/pages/ProgressPage.tsx:128` (same stage id).
- `src/funsuite_bgc_np/server/pipeline_runner.py:614,632` (`update_tool_status(job_id, "maspr", ...)` describing the matcher) and `:64` (the log classifier's `"maspr" in n`).
- `web/src/components/inspector/ChemicalDiscoveryCockpit.tsx:82` (comment "MASPR & Harvester").
- `src/funsuite_bgc_np/setup_tools.py:1012` (docstring: `check_tool_health("maspr")` should read `stachelhaus_nn`).
- `tests/test_server.py` / `tests/test_pipeline_runner.py`: pin the new stage id (no test pins it today); `web/src/tests/frontendGuidelines.test.mjs` if a static check fits.
- `docs/step_02_structure_prediction.md:143` (it says "renamed in T68"), §4.2 and §4.3.
Do: rename with no alias for the old id (T12 rule), and check that the web pages present the matcher and upstream MASPR as the two distinct producers they are. Do **not** touch any identifier that names the upstream wrapper: `check_maspr_health`, `bootstrap_maspr`, `--engine maspr`, `funsuite maspr`, `MasprStructureStrategy`, `ToolAdapterFactory["maspr"]`, `step2.engine: maspr`, `step2.maspr_*`, `FUNSUITE_MASPR_ENV`, `--maspr-env/-k/-flank/-startup-timeout`.
Verify: `python -m pytest tests/test_server.py tests/test_pipeline_runner.py tests/test_step2.py -q`; `npm --prefix web test && npm --prefix web run build`; `grep -rni "maspr" src/funsuite_bgc_np/server web/src` → every hit names the upstream wrapper or the `--maspr-output` flag, never the matcher; start a Step 2 web run and check the stage card label (or say it was not rendered).
Done when: no web stage id, status call or UI string names the Stachelhaus-NN matcher `maspr`.
Commit: `refactor(web): name the Stachelhaus-NN matcher's own stage id`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
