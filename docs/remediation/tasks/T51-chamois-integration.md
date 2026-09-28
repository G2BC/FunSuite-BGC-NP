# T51 · CHAMOIS

Phase 3 · effort M · depends on: T02,T04 · spec: C2.2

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

**T51 · CHAMOIS** — M · spec C2.2 · depends T02,T04 — env (`chamois-tool` 0.2.2), read upstream CLI docs first (flags unverified), adapter, rule, parser.

Reviewed 2026-09-28 against `origin/main` `cb5c3ea`: nothing exists yet (`grep -rni chamois` finds nothing outside this card).

Where it belongs: **Step 3**. CHAMOIS predicts ChemOnt (ClassyFire ontology) classes from the BGC sequence. Today Step 3 gets ChemOnt only from the Step 2 SMILES, through ClassyFire, so a BGC with no predicted structure has no class at all. The Step 3 rule (`workflow/rules/step_03_chemical_classification.smk`) runs in `bgc_mac_map.yaml`, so CHAMOIS is reached through `FUNSUITE_CHAMOIS_ENV` from its own env (the BiG-SCAPE / f-BGM pattern: `SetupStep(helpers=("chamois",))`), not imported in-process.

Files (line numbers as of `cb5c3ea`):
- new `src/funsuite_bgc_np/chamois.py` (env constants, runtime lookup, wrapper, parser recording `method: upstream:chamois@<version>`); new `workflow/envs/chamois.yaml`.
- `src/funsuite_bgc_np/setup_envs.py` (`TOOL_ENV_SPECS`), `src/funsuite_bgc_np/setup_tools.py` (`SetupStep`, `KNOWN_TOOLS`, health, and any model/HMM download in `bootstrap_chamois`: setup only).
- `src/funsuite_bgc_np/step3_chemical_classifier.py`: follow the BGC-MAC block (per-BGC GenBank from `_find_bgc_genbank`, `:235-290`, a warnings list, provenance) and keep ClassyFire's SMILES-based classes (`:454+`) as a separate producer.
- The data contract, all three together: `consolidation/models.py` (`ChemicalClassification`, `:309`) → `web/src/types/bgc.ts` → `docs/data_dictionary.md`, plus `web/src/tests/dataIngestion.test.mjs`.
- `src/funsuite_bgc_np/cli.py` (a `chamois` subcommand and a `classify` option), `config/config.yaml` + `config/README.md` (`step3.chamois`), `tests/test_chamois.py` with a real output fixture; `tests/test_setup.py` and `tests/test_workflow_patterns.py` (env lists).

The web stage card (`server/job_manager.py:36-44`, `web/src/pages/ProgressPage.tsx`) and the inspector display are a follow-up card: this one is already at the file budget.

Unverified, check upstream before coding: the `chamois-tool` 0.2.2 CLI flags and output format, its Python and dependency pins, and whether it downloads HMMs or weights on first run (any such download moves into `funsuite setup`).

Verify: `python -m pytest tests/test_chamois.py tests/test_step3.py tests/test_setup.py -q`; `python -m pytest -m "not integration" -q`; `npm --prefix web test`; a real `funsuite classify results/<sample>` with CHAMOIS enabled after `funsuite setup --tools chamois`.

Commit: `feat(chamois): integrate CHAMOIS`.

## Specification (from the audit report, Section C2.2)

- **C2.2 CHAMOIS — effort M.** `chamois-tool` 0.2.2 CLI in its own env; adapter + rule; flags unverified — read upstream docs before writing.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
