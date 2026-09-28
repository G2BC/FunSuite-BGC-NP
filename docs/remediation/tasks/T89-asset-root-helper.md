# T89 · One asset-root helper honouring `FUNSUITE_<TOOL>_DIR`

Phase 4 · effort S · depends on: — (after T74 and T72, which remove or add asset dirs) · spec: C4.4 (split from T62, 2026-09-28)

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

## Background (measured 2026-09-28 at `cb5c3ea`)

Each tool has its own copy of the asset-root pattern, with two different defaults:
- `~/.funsuite/<tool>`: `icsbgc_assets_dir` (`icsbgc.py:162`), `starfish_assets_dir` (`starfish.py:243`), `cassis_assets_dir` (`cassis.py:506`).
- `third_party/<tool>`: `funbgcex_assets_dir` (`funbgcex.py:59`; T74 deletes it), `corefinder_assets_dir` (`corefinder.py:119`), `fbgm_assets_dir` (`fbgm.py:219`).
- No `FUNSUITE_<TOOL>_DIR` override at all: `bgc_annotation_root` (`bgc_mac_map.py:187-192`), the ClassyFire and NPClassifier caches (`classyfire.py:134-136`, `npclassifier.py:71-73`; the CLI has `--cache-dir`).
- Other variable names, which stay (documented in `CLAUDE.md`): `FUNSUITE_PFAM_PATH`/`PFAM_PATH` (`bigscape.py:197`), `FUNSUITE_BIGSCAPE_MIBIG` (`:248`), `FUNSUITE_MIBIG_DIR` (`mibig_blast.py:287`).

## Task card

**T89 · One asset-root helper** — S · spec C4.4
Files: `src/funsuite_bgc_np/setup_tools.py` (or a small new module without import cycles: `tool_asset_root(tool, default="third_party")`), `src/funsuite_bgc_np/{icsbgc,starfish,cassis,corefinder,fbgm,bgc_mac_map}.py`, `tests/test_tools.py`, `README.md` and `CLAUDE.md` (the `FUNSUITE_<TOOL>_DIR` list).
Do: every `<tool>_assets_dir()` becomes a call to the helper; keep each tool's current default location, so existing installs keep working (unifying `~/.funsuite` and `third_party` is a separate decision; record it, do not do it here); add `FUNSUITE_BGC_ANNOTATION_DIR` (or the name the helper derives) for `bgc_annotation_root`. No new lookup paths beyond the helper.
Verify: `python -m pytest tests/test_tools.py -q`; `python -m pytest -m "not integration" -q`; `funsuite setup --check-only` reports the same readiness as before on this host.
Commit: `refactor(setup): resolve every tool's asset root through one helper`

## Specification (from the audit report, Section C4.4)

- **C4.4 Configurability / dead code.** Single source for thresholds (config → CLI defaults, delete adapter fallbacks); `~/.funsuite/<tool>` roots via one helper honouring `FUNSUITE_<TOOL>_DIR`; honour `threads` in `mining_strategies.py`; timeouts on all subprocess calls; ruff cleanup (26 F401, 9 F821 `Any`, 3 F841, 2 B007, 1 B905; add `import Any` in `etl.py`); delete `consolidator.py` facade, `scripts/run_step1_etl.py`, the `nrpys` gitlink, root `rules/`, root `envs/`; fix exact-match `find_parser_for_tool`; web: use real BiG-SCAPE distances in `GcfNetworkGraph`, one novelty threshold, remove the bundled-JSON fallback and server substring sample matching (`app.py:483-517`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
