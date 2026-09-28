# T62 · Thresholds defined once (config → CLI, adapters, rules)

Phase 4 · effort M · depends on: — · spec: C4.4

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

## Review (2026-09-28, `origin/main` `cb5c3ea`): split into T62, T88, T89

Still valid; nothing is done. The CLI never loads `config.yaml` (it only names it in error strings, `cli.py:194,297`). `cli.py:643-666` pointed at the deleted starfish reimplementation's flags (T17). `reporting.py` still exists (`run_command` at `:158`). The C4.4 web items (bundled-JSON fallback, substring sample matching) were done by T07 (`f26ac7d`) and the exact-match lookup at `app.py:678-698`.

The four concerns of the original card touch far more than ten files, so they are split:
- **T62 (this card):** thresholds defined once.
- **T88:** threads honoured and a timeout on every subprocess call.
- **T89:** one asset-root helper honouring `FUNSUITE_<TOOL>_DIR`.

Where the same thresholds live today:
- CLI, each defined twice: f-BGM `top_ratio`/`n_submodel` in `mine` (`cli.py:458-471`) and `fbgm` (`:611-624`); the FunBGCeX gap/bgc_gap/min_length/num_checked/min_identity/additional_genes in `mine` (`:485-520`) and `funbgcex` (`:675-713`). Also icsbgc evalue `:766-769`, consolidate overlap `:1027-1036`, bigscape cutoff `:1428-1431`, mibig evalue `:1493-1500`.
- Adapter fallbacks: `workflow/scripts/adapters/bigscape.py:25` (0.30), `fbgm.py:28-29`, `icsbgc.py:33` (1e-4), `mibig_blast.py:25` (1e-5), `funbgcex.py:25`, `antismash.py:25`.
- Rule fallbacks: `workflow/rules/step_01_bgc_mining.smk:187,206,226,230`; `workflow/scripts/run_consolidation.py:24-26,71-73`.
- Library signatures: `bigscape.py:533,711`, `fbgm.py:639-641`, `funbgcex.py:313-316`, `icsbgc.py:105`, `consolidation/etl.py:72-74,104,505,968-974`, `consolidation/merger.py:50-52`, `consolidation/consolidator.py:45-46,238`.
- Missing from `config.yaml` (`:95-107`): the FunBGCeX numeric thresholds and f-BGM `pred_score_threshold`, so Snakemake cannot set them.
- The server repeats the `cpus` default of 8 (`app.py:504`, `pipeline_runner.py:416,760`).

## Task card

**T62 · Thresholds defined once** — M · spec C4.4
Files: new `src/funsuite_bgc_np/defaults.py` (one table of tool defaults, the single source), `src/funsuite_bgc_np/cli.py`, `workflow/scripts/adapters/{bigscape,fbgm,icsbgc,mibig_blast,funbgcex,antismash}.py`, `workflow/rules/step_01_bgc_mining.smk`, `workflow/scripts/run_consolidation.py`, `config/config.yaml` + `config/README.md`, `tests/test_workflow_patterns.py` (a test that every `config.yaml` threshold equals the table and every CLI default comes from it).
Do: CLI defaults, adapter fallbacks and rule fallbacks read the table; `config.yaml` states the same values and gains the missing FunBGCeX and f-BGM keys; library signatures keep their defaults only where they read the table. Leave `starship_cutoff` alone (T90 deletes it). Do not change any value: this is a refactor, and a changed default is a behaviour change to report separately.
Verify: `python -m pytest tests -q`; `python -m pytest -m "not integration" -q`; `funsuite fbgm --help`, `funsuite funbgcex --help` and `funsuite bigscape --help` show the table's values; `snakemake -n --configfile .tests/integration/config/config.yaml`.
Commit: `refactor(config): define tool thresholds once`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
