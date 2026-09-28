# T71 · Web launcher: icsbgc anchor-scan-only toggle and truthful boundary display

Phase 4 · effort S · depends on: T36, T70 · spec: C1.5 (split from T36) · reviewed 2026-09-28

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

T36 made `funsuite icsbgc` delimit every PF05141 anchor with the upstream `cassis.pl` (the T32 wrapper) by default, so the tool's health gate (`check_tool_health("icsbgc")`, shared by the web runner's pre-flight) now requires the CASSIS stack: the `third_party/cassis` clone, `perl` with the modules `cassis.pl` imports, and `meme`/`fimo` (MEME Suite 4.12.0, `FUNSUITE_MEME_DIR`). The CLI has an explicit opt-out, `funsuite icsbgc --skip-cassis` (`funsuite mine --icsbgc-skip-cassis`, Snakemake `icsbgc.skip_cassis`), which drops that stack from the gate and leaves anchor-only loci with `boundary_method = not_computed`, and `--meme-bin-dir` for the MEME location. The web launcher (`server/pipeline_runner.py`, `server/app.py`, `web/src/pages/HomePage.tsx`) has neither input: its `icsbgc` card is selected by default, the job's pre-flight now requires MEME, and on a host without it the run fails loudly at pre-flight with no way to ask for the anchor scan alone. T36 stayed within its file budget and did not touch `web/` or `server/`.

## Review (2026-09-28, `origin/main` `cb5c3ea`)

Partly done by T70, and the card needed rewriting:
- **Done.** Since T70 the root-env web runner passes the icsbgc pre-flight through `FUNSUITE_CASSIS_ENV` and `FUNSUITE_MEME_DIR`. The wrapper side of the toggle exists: `_ICSBGC_KWARG_MAP` maps `icsbgc_skip_cassis` → `skip_cassis` (`icsbgc.py:1355-1377`), so `discover_bgcs` honours the kwarg once the runner passes it.
- **Dropped: the MEME-location input.** The T70 Resolution decided that MEME comes only from the server's `FUNSUITE_MEME_DIR`. `app.py:82-95` refuses `meme_dir` / `meme_bin_dir` / `cassis_meme_bin_dir` with 400. The Background's `--meme-bin-dir` sentence applies to the CLI only.
- **New: reuse bug.** `run_icsbgc` reuses any complete output before its own pre-flight, whatever the mode (`icsbgc.py:1213-1228`; `prepare_icsbgc` only runs at `:1231`). Re-running a sample in the other mode silently returns the previous mode's loci. This affects the CLI too.

## Task card

**T71 · Web launcher: icsbgc anchor-scan-only toggle** — S · spec C1.5 · depends T36, T70
Files (line numbers as of `cb5c3ea`):
- `src/funsuite_bgc_np/server/pipeline_runner.py`: add `icsbgc_skip_cassis` to `run_pipeline_worker` (`:410-425`), `launch_pipeline_async` (`:755-802`) and the `discover_bgcs` call (`:495-510`). With the toggle on, drop the CASSIS stack from the pre-flight (`step1_required` `:468-478` → `_preflight` `:337-354`) the way `cli.py:1871-1886` and `Snakefile:113-120` do. Add icsbgc to `launcher_tool_availability` (`:357-376`) with readiness for both modes: `check_tool_health("icsbgc")` vs `verify_icsbgc_dependencies(skip_cassis=True)` (`icsbgc.py:198-230`). Replace the generic "icsbgc mining execution finished" (`:525-529`) with the counts per `boundary_method` from `<sample>_ics_summary.json` (`icsbgc.py:1129,1154`).
- `src/funsuite_bgc_np/icsbgc.py:1213-1228`: record the mode with the output and rerun when the recorded mode differs from the requested one.
- `src/funsuite_bgc_np/server/app.py`: the start handler (≈`:500-595`) accepts the boolean; add `icsbgc_meme_bin_dir` to `LAUNCHER_PATH_FIELDS` (`:82-95`), since `icsbgc.py:1366` accepts that key.
- `web/src/services/api.ts:23-37` (`PipelineStartOptions`); `web/src/pages/HomePage.tsx` (icsbgc card `:116-119`, selected by default at `:165`; an "anchor scan only (no cassis.pl)" toggle, off by default; extend `toolBlocker` `:208-217` so the delimiting mode is blocked when it is not ready).
- `web/src/pages/ProgressPage.tsx` (icsbgc card `:85-90`) and `web/src/components/inspector/ToolConsensusMatrix.tsx:28-80`: show delimited vs `not_computed` truthfully. The evidence table shows tool coordinates with no `method` today, and it is where an anchor-only locus must never look like a delimited cluster.
- `web/src/tests/frontendGuidelines.test.mjs`, `tests/test_server.py`, `tests/test_icsbgc.py` (mode-mismatch rerun), `README.md` § "Web platform", `docs/step_01_bgc_mining.md`.
Do: the toggle is explicit and off by default. A run without the CASSIS stack and without the toggle still fails at pre-flight exactly as the CLI does (no silent skip). No MEME-location input.
Verify: `python -m pytest tests/test_server.py tests/test_icsbgc.py tests/test_pipeline_runner.py -q`; `npm --prefix web test && npm --prefix web run build`; launch `funsuite view --host 127.0.0.1 --port 8080 --no-browser` and start icsbgc runs in both modes on `data/genomes/NC_007199.1` (the pre-flight passes here since T70).
Done when: icsbgc can be started from the launcher in both modes, with a pre-flight matching the CLI's, and no view presents an anchor-only locus as delimited.
Commit: `feat(web): icsbgc anchor-scan-only toggle in the launcher`

This is at the file budget. If the `ToolConsensusMatrix` provenance display grows, split it into its own card.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
