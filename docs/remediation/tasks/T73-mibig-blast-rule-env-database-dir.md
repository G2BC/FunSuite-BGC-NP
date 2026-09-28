# T73 · `funsuite mibig-blast` / the `mibig_blast` rule: write only the summary; forward the database dir

Phase 3 · effort S · depends on: T41 · spec: C3.2 (split from T41) · reviewed 2026-09-28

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

## Review (2026-09-28, `origin/main` `cb5c3ea`)

The Update above is right. The default lookup works in the rule env: `find_mibig_database` (`mibig_blast.py:267-304`) ends with `antismash_default_database_dir()` (`:220-226`) → `mining.antismash_database_dir()` (`mining.py:78-89`). A missing database already fails the `onstart` gate through `check_tool_health("mibig_blast")` (`setup_tools.py:713-737`). The second Background paragraph (antiSMASH in the root env, `find_spec`) is history. The DAG-time root-env lookup is gone from the Do list.

The **output bug is the main remaining defect**, and it is worse than first described:
- `cli.py:2281-2312` passes `output_dir=out_dir.parent if out_dir.name == "mibig_blast" else out_dir` (`:2298`) into a full `consolidate_sample`. That writes `<that>/consolidated/` (`etl.py:126-131`) and sends the summary to `sample_dir / "mibig_blast"` (`etl.py:239-247`, summary files at `mibig_blast.py:892,911`).
- In Snakemake, `results/{sample}/mibig_blast` therefore writes `results/{sample}/consolidated/`, the declared output of `bgc_consolidation`. With any other `--output-dir` the set lands in `<output-dir>/consolidated/`.
- MIBiG errors are swallowed as a warning (`etl.py:255-257`), so the command and the rule can exit 0 with no summary.

## Task card

**T73 · `mibig-blast` writes only its summary; forward the database dir** — S · spec C3.2 · depends T41
Files (line numbers as of `cb5c3ea`): `src/funsuite_bgc_np/cli.py` (`mibig-blast` dispatch `:2281-2312`; `_apply_mibig_dir` `:1793-1801`), `src/funsuite_bgc_np/consolidation/etl.py` (`:239-257`), `src/funsuite_bgc_np/mibig_blast.py` (only if the summary writer needs an explicit directory), `config/config.yaml` (`mibig_blast:` `:221-225`) + `config/README.md`, `.tests/integration/config/config.yaml` (`:91`), `workflow/Snakefile` (`onstart` `:100-176`), `workflow/rules/step_01_bgc_mining.smk` (`rule mibig_blast` `:173-189`), `workflow/scripts/adapters/mibig_blast.py` (`:25-39`) + `workflow/scripts/run_mibig_blast.py` (`main_cli` `:44-60`), `tests/test_mibig_blast.py`, `tests/test_workflow_patterns.py`, `docs/step_01_bgc_mining.md` (§5; `:228` names this card).
Do:
1. **Output.** `funsuite mibig-blast <sample> --output-dir <dir>` parses the raw BGCs, runs the MIBiG annotation and writes only the summary, into `<dir>`. No consensus merge, no `consolidated/` set: the same fix T45 made for `funsuite antismash` (`consolidate=False`).
2. **Failures.** A MIBiG error fails the command (non-zero exit) instead of a warning. Consolidation keeps its current behaviour only if a test shows it must.
3. **Database dir.** Add `mibig_blast.database_dir` (default empty: the `funsuite setup` location). When set, export it as `FUNSUITE_MIBIG_DIR` in `onstart` for the gate, pass it to the rule as a `params:` entry, and have `MibigBlastAdapter` and `run_mibig_blast.py` forward it as `--mibig-dir`. Never download.
Verify: `python -m pytest tests/test_mibig_blast.py tests/test_workflow_patterns.py -q`; `snakemake -n --configfile .tests/integration/config/config.yaml` (with and without the key); a real `funsuite mibig-blast results/<sample> --output-dir /tmp/mibig_out` writes `<sample>_mibig_blast.json` with `data_version` set and nothing else; a real `snakemake results/<sample>/mibig_blast --use-conda --configfile ...` leaves `results/<sample>/consolidated/` untouched.
Done when: the command and the rule write only the MIBiG summary to their declared output, a MIBiG failure fails them, and an explicit database dir reaches the rule env.
Commit: `fix(mibig): write only the KnownClusterBlast summary; forward the database dir`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional
Commits message, and the status update in `docs/remediation/README.md`.
