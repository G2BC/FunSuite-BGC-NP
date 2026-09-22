# T03 · Snakemake path executes

Phase 1 · effort M · depends on: — · spec: C0.3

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

**T03 · Snakemake path executes** — M · spec C0.3
Files: `workflow/scripts/run_consolidation.py:37,43`, `scripts/run_step1_etl.py:81`, `workflow/rules/common.smk:41-50`, `workflow/rules/step_01_bgc_mining.smk` (mibig_blast, bgc_consolidation), `workflow/rules/step_02_structure_prediction.smk`, `workflow/rules/step_04_bioactivity_and_properties.smk`, `workflow/scripts/adapters/base.py:54-99`, `workflow/envs/mibig_blast.yaml` (new), `tests/test_workflow_patterns.py`.
Do: `sample_results_dir=` → `sample_dir=`; forward `starship_distance_cutoff` explicitly; `get_sample_mining_dirs` includes corefinder/mibig_blast/bigscape; add `conda:` to the four rules; `_execute_command` builds `env` from the activated prefix (no outer `PATH` merge) and converts `FileNotFoundError` into "binary X not present in env Y"; add a test that every `.smk` rule's script/adapter pair exists.
Verify: `snakemake -n --configfile .tests/integration/config/config.yaml`; `snakefmt --check workflow Snakefile`; `pytest tests/test_workflow_patterns.py -q`.
Done when: dry run lists `bgc_consolidation` with correct inputs and no rule lacks `conda:`.
Commit: `fix(workflow): make the Snakemake consolidation and step rules executable`

## Specification (from the audit report, Section C0.3)

- **C0.3 Make the Snakemake path executable.** Either add `pip: [-e .]` (funsuite) to every `workflow/envs/*.yaml`, or (preferred, and what most per-tool items below assume) have each adapter call the tool binary directly with a shared flag-builder exported from the package module, so the rule's conda env is the env that runs the tool. Add `conda:` to `mibig_blast`, `bgc_consolidation`, step 2 and step 4 rules; fix `run_consolidation.py:37` (`sample_results_dir=` → `sample_dir=`) and the same bug in `scripts/run_step1_etl.py:81`; make `get_sample_mining_dirs` (`common.smk:41-50`) include corefinder/mibig_blast/bigscape; stop `adapters/base.py:60-62` leaking the outer `PATH` (build the subprocess env from the activated prefix only) and catch `FileNotFoundError` there with a "binary X not in env Y" message.

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
