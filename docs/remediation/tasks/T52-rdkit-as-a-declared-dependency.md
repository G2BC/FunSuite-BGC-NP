# T52 · RDKit dependency

Phase 3 · effort S · depends on: — · spec: C2.4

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

## Task card

**T52 · RDKit dependency** — S · spec C2.4 — add to `pyproject.toml` and step-3/4 envs; hard import in `bgc_mac_map.py:380-386`. Commit: `build: declare RDKit as a dependency`.

## Specification (from the audit report, Section C2.4)

- **C2.4 RDKit — effort S.** Add to `pyproject.toml` and the step-3/4 envs; make the `bgc_mac_map.py:380-386` import hard.

## Review (2026-09-28, `origin/main` `cb5c3ea`): closed, remainder folded into T85

The card is obsolete as written. T43 (commit `14d6bc5`) did what it asked:

- rdkit is declared in `pyproject.toml` (`bgcmac` extra, `rdkit>=2024.3`). The root `environment.yml` (`-e .[ml,bgcmac,structure,dev]`), `workflow/envs/bgc_mac_map.yaml` (Step 3 rule) and `workflow/envs/raichu.yaml` (Step 2) install it through that extra. `workflow/envs/classyfire.yaml` has conda `rdkit` (T39).
- The soft `try/except ImportError` at `bgc_mac_map.py:380-386` is gone. The import is lazy but hard (`canonical_smiles`), and rdkit is in `REQUIRED_PACKAGES` for the pre-flight. ClassyFire raises when rdkit is missing and checks it in `check_classyfire_health`.
- Do **not** add a conda rdkit to the Step 4 env: `admet_ai.yaml` needs the PyPI wheel, because chemprop's `cuik_molmaker` links against its dylibs.

What is left belongs to T85. When T85 drops the `bgcmac` extra from `environment.yml`, the root env loses rdkit. ClassyFire runs in-process in Step 3 from the root env (CLI and web runner), and its InChIKey code needs rdkit, so its pre-flight would fail there. T85's card now carries that item. T39 listed T52 as a dependency; T39 is done and got rdkit from the `bgcmac` extra.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
