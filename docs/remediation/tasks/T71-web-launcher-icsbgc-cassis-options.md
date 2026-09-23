# T71 · Web launcher: icsbgc boundary-calling options (MEME location, anchors-only toggle)

Phase 4 · effort S · depends on: T36, T70 · spec: C1.5 (split from T36)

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

## Task card

**T71 · Web launcher: icsbgc boundary-calling options** — S · spec C1.5 · depends T36, T70
Files: `src/funsuite_bgc_np/server/app.py` (accept the new fields; keep the upload allow-list and path checks), `src/funsuite_bgc_np/server/pipeline_runner.py` (forward `icsbgc_skip_cassis` to `discover_bgcs`; drop the CASSIS stack from the icsbgc pre-flight only when it is set, as `cli.py` does), `src/funsuite_bgc_np/server/job_manager.py`, `web/src/pages/HomePage.tsx` (an "anchor scan only (no cassis.pl)" toggle on the icsbgc card; reuse T70's MEME-location input for the default, delimiting mode), `web/src/pages/ProgressPage.tsx` (show `boundary_method` truthfully: delimited vs `not_computed`), `web/src/tests/frontendGuidelines.test.mjs`, `tests/test_server.py`, `README.md` § "Web platform", `docs/step_01_bgc_mining.md`.
Do: the toggle is explicit and off by default; a run without MEME and without the toggle still fails at pre-flight exactly as the CLI does (no silent skip); the summary/inspector never presents an anchor-only locus as a delimited cluster.
Verify: `pytest tests/test_server.py tests/test_icsbgc.py -q`; `npm --prefix web test && npm --prefix web run build`; launch `funsuite view --host 127.0.0.1` and start a run with icsbgc in both modes on a host where the pre-flight passes.
Done when: icsbgc can be started from the launcher in both modes, with a pre-flight matching the CLI's.
Commit: `feat(web): icsbgc boundary-calling options in the launcher`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
