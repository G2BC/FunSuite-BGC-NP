# T73 · The `mibig_blast` rule env cannot find the KnownClusterBlast database

Phase 3 · effort S · depends on: T41 · spec: C3.2 (split from T41)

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

T41 made `find_mibig_database` (`src/funsuite_bgc_np/mibig_blast.py`) resolve the
KnownClusterBlast database the way antiSMASH does: `--mibig-dir`, then `FUNSUITE_MIBIG_DIR`, then
`~/.funsuite/mibig`, then antiSMASH's default `--databases` root, located with
`importlib.util.find_spec("antismash")`. Each may be the `knownclusterblast/<X.Y>` directory or an
antiSMASH database root (the newest version is taken). `funsuite mibig-blast --mibig-dir` also
exports `FUNSUITE_MIBIG_DIR` before its health gate (`_apply_mibig_dir` in `cli.py`).

`funsuite setup` installs the databases with `download-antismash-databases` and no directory, so
they land in antiSMASH's package directory **inside the root env** (`funsuite-bgc-np`). Two paths
therefore work out of the box: the CLI in the root env, and the `bgc_consolidation` rule (it runs
in the root env and calls the same search). The standalone `mibig_blast` rule does not: it runs in
`workflow/envs/mibig_blast.yaml` (`funsuite-mibig-blast`: diamond + biopython + funsuite, **no
antiSMASH**), where the last lookup finds nothing. Unless `FUNSUITE_MIBIG_DIR` happens to be set in
Snakemake's environment, its `ensure_tool_ready("mibig_blast")` fails the job. The `onstart`
pre-flight passes, because it runs in the root env.

**Update (branch `dedicated-tool-envs`, 2026-09-25).** antiSMASH left the root environment
for its own `funsuite-antismash` env, and its databases moved out of every environment:
`funsuite setup` downloads them into `third_party/antismash/databases` (or
`FUNSUITE_ANTISMASH_DIR`), and `find_mibig_database`'s last lookup is that root instead of
`find_spec("antismash")`. The `mibig_blast` rule env therefore finds the KnownClusterBlast
database `funsuite setup` installed with no variable set, which was this card's "Done when". What
remains is the explicit `mibig_blast.database_dir` config key (forwarded as `--mibig-dir`) and the
output-location bug below. Drop the "resolve a default in the root env at DAG time" step: the
root env has no antiSMASH any more, and the default lookup already works in every env.

The same shape was solved for MASPR (`step2.maspr_env`: exported in `onstart` for the gate and
passed to the rule as a flag) and for MEME (`cassis.meme_bin_dir` / `FUNSUITE_MEME_DIR`).

## Task card

**T73 · Forward the KnownClusterBlast database location into the `mibig_blast` rule** — S · spec C3.2 · depends T41
Files: `config/config.yaml` (`mibig_blast`), `config/README.md`, `workflow/Snakefile` (`onstart`),
`workflow/rules/step_01_bgc_mining.smk` (`rule mibig_blast`), `workflow/scripts/adapters/mibig_blast.py`,
`workflow/scripts/run_mibig_blast.py` (standalone CLI mode), `tests/test_workflow_patterns.py`,
`src/funsuite_bgc_np/cli.py` (`mibig-blast`), `src/funsuite_bgc_np/consolidation/etl.py`,
`docs/step_01_bgc_mining.md` §5.

Do:
- Add `mibig_blast.database_dir` (default empty): the KnownClusterBlast directory or antiSMASH
  `--databases` root, same meaning as `--mibig-dir` / `FUNSUITE_MIBIG_DIR`.
- When it is empty, resolve a default **in the root env** at DAG time (the Snakefile process has
  antiSMASH): `find_mibig_database()` there, using its version directory. Never download.
- Export it as `FUNSUITE_MIBIG_DIR` in `onstart` for the gate, pass it to the rule as a `params:`
  entry, and have `MibigBlastAdapter` forward it as `--mibig-dir`.
- If neither the key nor the root-env lookup yields a database, fail in `onstart` with the
  `funsuite setup` message, not in the job.
- Output location (found while verifying T41, 2026-09-24): `funsuite mibig-blast <sample>
  --output-dir <dir>` runs `ConsolidationEngine.consolidate_sample`, which writes the MIBiG summary
  to `<sample>/mibig_blast/` whatever `--output-dir` says (`consolidation/etl.py`, the
  `annotate_raw_bgcs_with_mibig(output_dir=sample_dir / "mibig_blast")` call) and also writes a
  full `consolidated/` set under the parent of `--output-dir`. In Snakemake the summary lands in
  the declared `results/{sample}/mibig_blast` by coincidence, but the `consolidated/` files are
  written outside the rule's declared output and collide with `bgc_consolidation`. Make the
  command write only the summary, to `--output-dir`.

Verify: `snakemake -n --configfile .tests/integration/config/config.yaml` (shows the forwarded
`--mibig-dir`); `pytest tests/test_workflow_patterns.py tests/test_mibig_blast.py -q`; a real
`snakemake results/<sample>/mibig_blast --use-conda --configfile ...` run in the
`funsuite-mibig-blast` env writes `<sample>_mibig_blast.json` with `data_version` set.

Done when: the `mibig_blast` rule finds the database installed by `funsuite setup` without any
manual environment variable, and a missing database fails the pre-flight.

Commit: `fix(workflow): forward the KnownClusterBlast database dir into the mibig_blast rule`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional
Commits message, and the status update in `docs/remediation/README.md`.
