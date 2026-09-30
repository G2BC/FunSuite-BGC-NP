# T145 · The Snakemake sample sheet is git-ignored and is silently replaced by "every genome under `data/genomes/`" when it is missing, empty or malformed (found in the end-to-end runs)

Phase 4 · effort S · depends on: T118 (`workflow/rules/common.smk`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, origin/main `878cf84`)

The pre-run audit of 2026-09-30 found that a bare default `snakemake` run on the maintainer's machine would have processed every genome it holds, including the whole 55 MB *Aspergillus fumigatus* Af293 GenBank file (hours: the 30-BGC genome's Steps 2 and 3 alone took about 2 h). The end-to-end runs avoided it by passing `--config samples=<a one-row sheet>`. Read today:

- **The default sheet is not in git.** `git ls-files config` lists only `config/README.md` and `config/config.yaml`; `.gitignore:71` ignores `*.tsv` (`CLAUDE.md`: such files need `git add -f`). `README.md:38` lists `config/samples.tsv` in the repository tree and `AGENTS.md` names it in the canonical layout, as if it shipped; `.tests/integration/config/samples.tsv` is tracked (force-added). A fresh clone has no default sheet.
- **A missing, empty or broken sheet becomes "process everything", in silence.** `workflow/rules/common.smk:8-24` reads `config["samples"]` (default `config/samples.tsv`); when the file is absent or empty, or `pandas.read_csv` raises for any reason (`except Exception: SAMPLES_DF = None`, so a sheet without a `sample_id` column or with a broken row is swallowed), it falls back to `glob_wildcards("data/genomes/{sample}/{genome_file}")`: every genome folder found becomes a sample. Nothing is printed, and neither `README.md` nor `config/README.md` mentions the fallback (a search for "auto-discover"/"every genome" finds nothing).
- **On the maintainer's machine** the untracked sheet lists 7 genomes (audit of 2026-09-30) and `data/genomes/` holds 8 folders; `snakemake --cores all` on the default config queues all of them.
- **A row whose `path` does not exist is not an error either.** `get_genome_input` (`common.smk:27-36`) falls back to `data/genomes/<sample>` when `Path(row["path"])` does not exist; a mistyped path can therefore run on different data than the sheet says, or fail later as a missing input.

## Task card

**T145 · Ship a sample-sheet example, refuse a broken sheet, and say what is being run** — S · spec —

Files: `workflow/rules/common.smk`, `config/samples.example.tsv` (new; `git add -f`, since `*.tsv` is ignored), `config/README.md`, `README.md`, `tests/test_workflow_patterns.py`.

Do:
1. Ship `config/samples.example.tsv` (columns `sample_id`, `path`, `format`, and the optional `organism`, `strain`, `taxonomy`, `tax_id` documented in `config/README.md:8`, one `genbank` row and one `fasta_gff` row) and tell readers to copy it to `config/samples.tsv` (README Snakemake section, `config/README.md` `samples`). Do not track `config/samples.tsv` itself: it is the user's own list and an untracked file of that name would make a checkout refuse.
2. At parse time, as the stale-`containers` check does (`common.smk:124-134`, a `WorkflowError`): a sheet that exists but cannot be read, is empty, or lacks `sample_id` or `path` stops the workflow naming the file and the problem; a row whose `path` does not exist stops it naming the sample and the path.
3. A workflow with no sheet at all keeps the discovery of `data/genomes/*`, but prints one line at parse time so a dry run shows it: "No sample sheet at <path>: processing every genome folder under data/genomes/: a, b, c". With a sheet, print "Samples (N): a, b, c (from <path>)".
4. Tests in `tests/test_workflow_patterns.py` for each case (parse the workflow in a temporary directory, as the container-key test does): missing sheet with discovery, malformed sheet, missing column, missing path, valid sheet.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_workflow_patterns.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
snakefmt --check workflow Snakefile
snakemake -n --configfile .tests/integration/config/config.yaml
# a malformed sheet stops at parse time, a dry run included (put targets, if any, before --configfile)
D=$(mktemp -d); printf 'name\tpath\nx\ty\n' > "$D/bad.tsv"
snakemake -n --configfile config/config.yaml --config samples="$D/bad.tsv"      # expected: WorkflowError naming bad.tsv and the missing sample_id column
snakemake -n --configfile config/config.yaml --config samples="$D/none.tsv"     # expected: the "No sample sheet ... processing every genome folder" line
```

Done when: a fresh clone has a sample-sheet example, a broken or empty sheet and a row with a missing path stop the workflow before any job with a message that names the file, and a run that discovers its samples says which ones.

Commit: `fix(workflow): refuse a broken sample sheet, print the samples being run, and ship config/samples.example.tsv`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
