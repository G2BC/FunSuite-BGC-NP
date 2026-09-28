# T90 · Retire the inert Starship-element code (single-genome scope)

Phase 4 · effort M · depends on: T77, T63 (T63 deletes `scripts/run_step1_etl.py` and its `--starship-cutoff`) · spec: C1.1 (amended, decision 7); split from T63, 2026-09-28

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

## Background

Decision 7 (2026-09-24): FunSuite runs starfish on one genome, so element boundaries, cargo and element-to-BGC links are never computed. T77 carried the candidate captains and the `funsuite-heuristic:captain-proximity` label into the data contract and left the element machinery inert, handing its deletion to T63 (`docs/remediation/README.md`, T77 row; `docs/data_dictionary.md:44,112`). T78 and T83 retired the web consumers. What remains, measured at `cb5c3ea`:
- `RawStarship`: `consolidation/parsers/base.py:90`, re-exported at `parsers/__init__.py:6,81` and `consolidation/__init__.py:65,98`, used at `etl.py:44,173,220-221` and `merger.py:32,61,121,239-248`; `StarfishParser.parse_starships` (`parsers/starfish.py:228-234`).
- `link_starship_elements`: `consolidation/consolidator.py:233`, exported at `consolidation/__init__.py:7,120` and `consolidator.py:7,19`, used at `merger.py:17,243`.
- `starship_cutoff`: `config/config.yaml:237`, `config/README.md:86`, `workflow/rules/step_01_bgc_mining.smk:230`, `workflow/scripts/run_consolidation.py:26,47,73,84,121`; as `starship_distance_cutoff`: `etl.py:74,79,970,986,993`, `merger.py:52,56,248`.
- `mobilome_elements` (`data_dictionary.md:44` assigns it to this deletion): `consolidation/models.py:289`, `web/src/types/bgc.ts:366-379,391`.
- Tests: `test_consolidator.py:32,61,606-704`, `test_consolidation.py:38,598-603`, `test_workflow_patterns.py:696-711`. Docs: `data_dictionary.md:44,112`, `step_01_bgc_mining.md:218`.

## Task card

**T90 · Retire the inert Starship-element code** — M · spec C1.1 (amended) · depends T77, T63
Files: `src/funsuite_bgc_np/consolidation/{parsers/base.py,parsers/__init__.py,parsers/starfish.py,__init__.py,consolidator.py,etl.py,merger.py,models.py}`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `config/config.yaml` + `config/README.md`, `workflow/rules/step_01_bgc_mining.smk`, `workflow/scripts/run_consolidation.py`, `tests/test_consolidator.py`, `tests/test_consolidation.py`, `tests/test_workflow_patterns.py`, `docs/step_01_bgc_mining.md`.
Do: delete the four items and their tests; the three schema places change together (models → `bgc.ts` → dictionary). An unknown `starship_cutoff` in a user config fails loudly (T12 rule), it is not silently ignored. `starfish_captains`, `nearest_captain` and the captain-proximity label stay untouched. This is over the file budget by nature (one coherent deletion); if it grows further, split the web type change off.
Verify: `grep -rn "RawStarship\|link_starship_elements\|starship_cutoff\|starship_distance_cutoff\|mobilome_elements" src workflow config web/src tests docs README.md | grep -v docs/remediation` is empty; `python -m pytest -m "not integration" -q`; `npm --prefix web test && npm --prefix web run build`; `snakemake -n --configfile .tests/integration/config/config.yaml`; a real consolidation of Af293 with the T31 starfish fixture still reports its 15 captains (T77 check).
Commit: `refactor(consolidation): retire the inert Starship-element code`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
