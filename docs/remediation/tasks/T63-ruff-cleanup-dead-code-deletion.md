# T63 · ruff selection pinned and clean; dead modules removed

Phase 4 · effort S · depends on: T05 · spec: C4.4

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

Dependencies are minimal by design: Phase 1 cards unblock everything; Phase 2 cards (relabel/delete) need only T01; Phase 3 wrappers need T01–T04 and, where noted, T06/T34.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Review (2026-09-28, `origin/main` `cb5c3ea`): partly done; Starship leftovers split to T90

- **Done.** The `nrpys` gitlink and the root `rules/` and `envs/` went in T05 (`3977359`). `etl.py:9` imports `Any` (F821 is 0). `find_parser_for_tool` matches exactly (T16, `parsers/__init__.py:53-67`).
- **Open.** `src/funsuite_bgc_np/consolidator.py` is a 22-line facade with no importers (listed at `README.md:91`). `scripts/run_step1_etl.py` still exists and exposes `--starship-cutoff`; it is referenced at `README.md:87,541,544`, `docs/data_management_plan.md:38` and `tests/test_workflow_patterns.py:737-740` (a test that reads the script and goes with it). `ConsensusMiningStrategy` has no production caller (`workflow/scripts/factory.py:160-161,203-204`, `tests/test_workflow_patterns.py:83-89`).
- **Ruff 0.16.7** (`conda run -n funsuite-bgc-np`): `--select F,E9,B src workflow tests` gives 31 findings (12 B905, 11 F401, 4 B007, 4 F841). In `src`/`workflow` only: F401 at `cli.py:6`, `merger.py:29`, `parsers/corefinder.py:5-6`, `server/app.py:14-15`; F841 `app.py:403`; B007 `etl.py:873`; B905 in `bgc_mac_map.py`, `icsbgc.py:860`, `step2_structure_predictor.py`. The CI blocking subset (`E9,F63,F7,F82`) passes.
- **The old Verify was unreachable.** "`ruff check src workflow tests` clean" is CI's advisory step (`ci.yml:47-49`), which with no config runs ruff's default rules: 144 findings (47 BLE001, 18 S110, 11 F401, …). CI can only turn blocking on a pinned selection.
- **Moved to T90:** the inert Starship-element code T77 handed over (`RawStarship`, `link_starship_elements`, `starship_cutoff`, `mobilome_elements`). It crosses the data contract and about 15 files.

## Task card

**T63 · ruff selection pinned and clean; dead modules removed** — S · spec C4.4 · depends T05
Files: `pyproject.toml` (`[tool.ruff]`: `target-version`, and `[tool.ruff.lint] select = ["E9", "F", "B", "PLE"]`), `.github/workflows/ci.yml` (the ruff step blocks on that selection), the files ruff flags in `src`/`workflow`/`tests`, `src/funsuite_bgc_np/consolidator.py` (delete), `scripts/run_step1_etl.py` (delete), `tests/test_workflow_patterns.py` (drop the script test; drop `ConsensusMiningStrategy` tests if the strategy goes), `workflow/scripts/factory.py` (delete `ConsensusMiningStrategy` or wire it; record the choice), `README.md` (`:87,91,541,544`), `docs/data_management_plan.md:38`, `CLAUDE.md` (the ruff/CI paragraph: "no ruff config", "advisory until T63").
Do: pin the selection, fix every finding in it (B905: pass `strict=` deliberately, never blindly), make CI block on it. The 47 BLE001 blind excepts are not part of this card, but they bear on the "no silent fallback" rule: list them in the report as a candidate follow-up card.
Verify: `ruff check src workflow tests` clean under the pinned config; `python -m pytest -m "not integration" -q`; `snakemake -n --configfile .tests/integration/config/config.yaml`.
Commit: `chore: pin the ruff selection, fix its findings and remove dead modules`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
