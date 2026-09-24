# T82 · rule scripts run under Snakemake's `script:` preamble

Phase 1 · effort S · depends on: T03 · spec: C0.3 (the Snakemake path executes); found in T79

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Problem (found in T79)

The live check of T79 (`snakemake results/GCF_000002655.1/starfish --use-conda` in a linux/amd64 container, Snakemake 9.27.0) stopped before the adapter ran:

```
  File "/work/.snakemake/scripts/tmpobblc3lr.run_mining_tool.py", line 6
    from __future__ import annotations
SyntaxError: from __future__ imports must occur at the beginning of the file
```

`snakemake/script/__init__.py::PythonScript.write_script` writes its preamble (`######## snakemake preamble start ...`) and then the script source verbatim. `PY_PREAMBLE_RE`, which would find the `__future__` import, is marked `# TODO use this to find the right place for inserting the preamble` and is unused. Every rule script that starts with `from __future__ import annotations` therefore fails as soon as a job starts. That covers all seven `script:` targets of `workflow/rules/*.smk`: `run_mining_tool.py` (9 rules), `run_bigscape.py`, `run_mibig_blast.py`, `run_consolidation.py`, `run_structure_prediction.py`, `run_chemical_classification.py` and `run_bioactivity_prediction.py`. CI and the tests only dry-run the workflow (`snakemake -n`), which never executes a script, so the failure never surfaced. `factory.py`, the adapters and the strategies are imported as modules and are not affected.

With the import removed from `run_mining_tool.py` (scratch copy only), the same T79 command ran the starfish chain end to end: 15 candidate captains on Af293 in 64 s.

## Task card

**T82 · rule scripts run under Snakemake's `script:` preamble**: S · depends T03

Files: the seven `workflow/scripts/run_*.py` above, `tests/test_workflow_patterns.py`, `.claude/rules/backend.md` (one line), `README.md` (§ Rule wiring, one sentence).

Do:

1. Remove `from __future__ import annotations` from the seven rule scripts. Every rule env pins python >= 3.10, where PEP 585/604 annotations evaluate at run time. Check each script for forward references or other annotations that need the import, and quote them, or move the code into a module the script imports.
2. Keep dual-mode execution (Snakemake `script:` and standalone CLI) unchanged.
3. Guard it: a test compiles every `script:` target of `workflow/rules/*.smk` with a one-line statement prepended (what the Snakemake preamble does) and fails on a `SyntaxError`.
4. Add the rule to `.claude/rules/backend.md` and one sentence to README § Rule wiring.

Tests (unit tier): the preamble-compile test above, over the `script:` targets parsed from the rules. It fails on HEAD and passes after the change.

Verify:

```bash
python -m pytest tests/test_workflow_patterns.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests            # compare against the HEAD baseline
snakemake -n --configfile .tests/integration/config/config.yaml
# Live: execute one rule per script for real (not -n), e.g. the pure-Python ones on this host:
snakemake results/test_sample/toucan --use-conda --cores 2 --configfile .tests/integration/config/config.yaml
```

Done when: every `script:` target compiles behind a Snakemake preamble, a test keeps it that way, and at least one rule per script has executed for real.

Commit: `fix(workflow): let rule scripts run behind the Snakemake script preamble`
