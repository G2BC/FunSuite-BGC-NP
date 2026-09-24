# T80 · Move SMIPS from InterProScan 5 to InterProScan 6 (installer, pre-flight, run, docs)

Phase 3 · effort L · depends on: T34, T35 · spec: C2.3 (amended) · opened 2026-09-24; supersedes T76

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. This card lists more than ~10 files because the version change touches every layer of one tool; it was done in one branch at the user's request.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status updated in `docs/remediation/README.md`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days.

## Background (2026-09-24)

T34 installed **InterProScan 5.78-109.0**, deliberately, as "the final release of InterProScan 5". Upstream now says: "InterProScan 5.78-109.0 is the final release of InterProScan 5. To annotate sequences with future InterPro releases, please upgrade to InterProScan 6" (https://interproscan-docs.readthedocs.io/en/v5/). InterProScan 6 powers the InterPro website, adds InterPro-N and replaces TMHMM with DeepTMHMM. SMIPS must follow it.

What InterProScan 6 is (read from the upstream repo at tag `6.0.2.2`, commit `d431542d`, and https://interproscan6.readthedocs.io/stable/):

- **A Nextflow pipeline, not a tarball.** `nextflow run ebi-pf-team/interproscan6 -r 6.0.2.2 -profile docker --datadir data --input <faa>`. It needs Nextflow >= 25.10.4 (`nextflowVersion = "!>=25.10.4"`) on Java 17–26, and a container engine (profiles `docker`, `podman`, `apptainer`, `singularity`). Each member tool runs in its own linux/amd64 image (`interpro/hmmer:3.3`, `interpro/pftools:3.2.12`, `interpro/smart:1.0`, …). There is no single pipeline image since 6.0.1, and no bioconda recipe (bioconda's `interproscan` is 5.59_91.0).
- **It downloads at run time.** "InterProScan 6 now automatically downloads any missing data files"; `--download` and `--offline` were removed in 6.0.0-beta. `FIND_DATABASES` downloads an application's data unless `<datadir>/<dir>/<version>/` is a directory, with the version taken from `interpro/<release>/databases.json`. Archives come from `https://ftp.ebi.ac.uk/pub/software/unix/iprscan/6/6.0/<db>/<db>-<version>.tar.gz` (+ `.md5`), unpacked with `tar -C <datadir> -zxf`. `--interpro latest` (the default) and the compatibility check fetch `6.0/versions.json`; `--skip-interpro-version-check` skips it. The Matches API is a network lookup; `--no-matches-api` disables it.
- **The TSV is compatible with `smips.pl`.** Same 15 columns, no header; column 10 is the match source instead of `T`. `smips.pl` reads columns 1, 7, 8, 12 and 13 and accepts 11–15 columns (lines 355–391).
- **Option changes.** `-appl` → `--applications` (case-insensitive, `-`/`_`/spaces ignored: `ProSitePatterns` resolves to `PROSITE-patterns`), `-dp` → `--no-matches-api`, `-cpu` → `--max-workers` (not `--cpus`), `-T` → `-work-dir`, `-o` → `--outdir` + `--outprefix`; no `-iprlookup` (entries always come from the data).

Consequences for FunSuite: T34's installer, pre-flight and command line are wrong for InterProScan 6. T76's container route, which wrapped the one InterProScan 5 image for the `smips_mining` rule, has no InterProScan 6 counterpart: Nextflow starts the member-tool containers itself, so the rule must run on its conda env and drive the host's engine.

## Task card

**T80 · InterProScan 6 for SMIPS** — L · spec C2.3 (amended) · depends T34, T35

Files:

- `src/funsuite_bgc_np/cassis.py` (pins, pre-flight, installer, command, provenance)
- `src/funsuite_bgc_np/setup_tools.py` (health keys, deferral)
- `src/funsuite_bgc_np/cli.py` (help, `--interproscan` export, applications to the pre-flight)
- `workflow/Snakefile` (`onstart`), `workflow/rules/common.smk`, `workflow/rules/step_01_bgc_mining.smk` (no `container:` for `smips_mining`)
- `workflow/envs/smips.yaml` (Nextflow + openjdk 17), `workflow/containers/interproscan.def` (deleted)
- `workflow/scripts/adapters/smips.py`, `workflow/scripts/factory.py` (docstrings)
- `config/config.yaml`, `.tests/integration/config/config.yaml`, `config/README.md`
- `tests/test_cassis.py`, `tests/test_tools.py`, `tests/test_workflow_patterns.py`
- `README.md`, `docs/step_01_bgc_mining.md`, `docs/remediation/README.md`, the T70 and T76 cards

Do:

1. **Pin** release 6.0.2.2 (commit `d431542d5583393669fba1c32dcdf1eac00c9d73`), InterPro data 110.0, the md5 and size of the six archives the SMIPS databases need (`interpro`, `prosite`, `superfamily`, `pfam`, `smart`, `ncbifam`), the application → data-dir table (`conf/applications.config`), and the application → image table (`modules/*/main.nf`).
2. **Installer** (`bootstrap_interproscan`, `funsuite setup`): pick the first usable engine; clone the pipeline at the tag and refuse another commit; check `versions.json` lists 110.0; download and md5-check the archives the pipeline would, unpack as `DOWNLOAD` does; pull the images (Apptainer/Singularity: into `containers/` under Nextflow's `SingularityCache.simpleName`); write `funsuite_install.json`. Without an engine, download nothing.
3. **Pre-flight** (`check_interproscan`): the pipeline release, exactly the directories `FIND_DATABASES` checks, every image present in the recorded engine, and `nextflow -version` offline (whose launcher checks Java). Refuse applications outside the installed set: their data would be downloaded at run time.
4. **Run**: `NXF_OFFLINE=true nextflow -log … run <install>/pipeline/main.nf -profile <engine> -work-dir … --input proteins.fasta --datadir <install>/data --interpro 110.0 --skip-interpro-version-check --applications … --formats tsv --outdir . --outprefix proteins.fasta --max-workers <n> --no-matches-api`; record release, commit, data and member-database versions, engine and Nextflow version in the manifest; reuse a directory only with the same releases.
5. **Workflow**: drop `smips` from `CONTAINERIZED_TOOLS`, its `container:` directive, its `containers:` entries and `interproscan.def`; `onstart` exports `smips.interproscan` and verifies `smips.applications` via `prepare_smips`.
6. **Docs** as listed.

Verify:

- `python -m pytest -m "not integration" -q`; `ruff check src workflow tests`; `snakefmt --check workflow Snakefile`; `snakemake -n --configfile .tests/integration/config/config.yaml`.
- Linux-64 dry-run solve of `workflow/envs/smips.yaml`.
- Live, on this macOS/arm64 host with Docker Desktop (amd64 emulation): `funsuite setup`'s InterProScan step for real, then `funsuite smips` for real in an env built from `smips.yaml`, then the real `smips.pl` on the InterProScan 6 TSV. Record size on disk and runtime in the README.

Done when: `funsuite setup` leaves an InterProScan 6 install that `funsuite smips` runs offline with no manual step, and every pre-flight names what is missing.

Out of scope: licensed analyses (DeepTMHMM, Phobius, SignalP) and InterPro-N (not distributed); member databases beyond the SMIPS set; the Apptainer/Singularity route is implemented from Nextflow's documented cache naming but unverified here (no Apptainer on this host).

Commit: `feat(smips): move InterProScan to release 6 (Nextflow pipeline, pinned data and images)`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
