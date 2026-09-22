# T02 · Preflight gates on real binaries/weights

Phase 1 · effort M · depends on: — · spec: C0.2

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

**T02 · Preflight gates on real binaries/weights** — M · spec C0.2
Files: `src/funsuite_bgc_np/setup_tools.py` (:243-333, :382, :451-486, :605-624), `src/funsuite_bgc_np/cli.py` (:1637, :1740, :1784), `src/funsuite_bgc_np/server/pipeline_runner.py`, `workflow/Snakefile` (:74-89), `src/funsuite_bgc_np/mining.py` (:453-478), `tests/test_tools.py`.
Do: `check_tool_health` sets `ready=False` when `status['binaries']` has a missing required binary (starfish, cnef; meme, fimo; diamond) or weights are absent (ESM-2 for maspr); add `classify`, `bioactivity`, `consolidate`, `maspr` to `known`; explicit `bootstrap_tool` branches for `maspr`/`raichu` (no `return True` fallthrough); call `ensure_tool_ready` from CLI steps 2–4 and the web runner before each step; replace `except ImportError: pass` in the Snakefile `onstart` and around miner registration with a recorded `tool_unavailable` status that fails `tools="all"`.
Verify: `pytest tests/test_tools.py -q`; `funsuite setup --check-only` on this host reports `ready=False` for starfish/cassis/smips/maspr; `snakemake -n --configfile .tests/integration/config/config.yaml`.
Done when: no tool reports ready without its real binary/weights.
Commit: `fix(setup): gate tool readiness on real binaries and weights`

## Specification (from the audit report, Section C0.2)

- **C0.2 Preflight gate.** `check_tool_health` must set `ready=False` when the real binary/package/weights are absent (`setup_tools.py:243-333`); add `classify`, `bioactivity`, `consolidate`, `maspr` to the known set (:605-624); give `bootstrap_tool` explicit `maspr`/`raichu` branches instead of `return True` (:451-486); call `ensure_tool_ready` from CLI steps 2–4 (`cli.py:1637/1740/1784`) and from `server/pipeline_runner.py`; remove `except ImportError: pass` around the Snakefile `onstart` (:88-89) and around tool registration (`mining.py:453-478`, replace with a recorded "tool unavailable" status that fails the run under `tools="all"`).

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
