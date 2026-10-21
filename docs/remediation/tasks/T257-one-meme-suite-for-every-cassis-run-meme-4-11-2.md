# T257 · One MEME Suite for every CASSIS run: MEME 4.11.2

**Status:** done (t257-one-meme-suite-4-11-2, this commit; meme.yaml pinned to MEME 4.11.2 build 9 (osx-64 built in a scratch prefix and run, linux-64 solved), pre-flight/health verify `meme -version` == 4.11.2 and `fimo --version` in [4.11.2, 5); standalone cassis.pl on the six demo anchors of NC_007199.1, 4.12.0 (base) against 4.11.2 (branch): predictions, chosen clusters, parsed borders and all MEME motifs identical, FIMO differs only in the last printed digit of 74 p/q-values; ICSBGC on NC_007198.1 (anchor AFUA_5G02660), 4.12.0 (base t261) against 4.11.2 (branch), measured to the end: summary TSV/JSON, cluster GBK/GFF/FNA, all_predictions.csv, the chosen locus (685,654-700,845, AFUA_5G02610 to AFUA_5G02670) and all 250 MEME motifs identical, and equal to the 4.12.0 demo, FIMO differs only in the last printed digit of 10 p-values; antiSMASH 8.0.4's own CASSIS check_prereqs passes on the 4.11.2 env; pytest 4172 passed (full run) and 685 on the touched test files after the last test was added, ruff 0, snakefmt clean, snakemake -n 13 jobs, npm test 993 pass / 0 fail / 18 skipped, build ok; NOT verified: the named env was not rebuilt, linux-64 not built)

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 1 · effort M · depends on: T254 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** Before T258 (antiSMASH `--cassis` needs it) and T260.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **Answer of 2026-10-19 (decision 39).** Differences between MEME 4.11.2 and 4.12.0 in `cassis.pl` and ICSBGC borders are accepted in advance; list them in the Outcome and stop only if a region or a BGC is lost.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

antiSMASH 8.0.4's CASSIS pre-requisite check requires MEME **exactly 4.11.2** (`antismash/detection/cassis/__init__.py`: `expected_memesuite_version = (4, 11, 2)`; its own test expects "Incompatible MEME version, expected 4.11.2 but found 5.5.2") and FIMO ≥ 4.11.2; the antiSMASH env has no MEME today. The repository's `funsuite-meme` env (for `cassis.pl`, used by standalone CASSIS and by ICSBGC) pins MEME **4.12.0** with an `icu=58` workaround. `cassis.pl` parses both FIMO header formats: `# motif_id` (4.12) and `#pattern name` (4.11) (`third_party/cassis/cassis.pl` L1528–1537). bioconda builds `meme 4.11.2` for Python 3.11 / Perl 5.32 (build `_9`, libxml2 2.13) on linux-64 and osx-64 (none for osx-arm64; osx-64 runs under Rosetta 2, as the antiSMASH env already does).

## Task card

**T257 · Re-pin the funsuite-meme env to MEME 4.11.2 and make it the only MEME** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `workflow/envs/meme.yaml` (`meme=4.11.2`, drop the `icu=58` pin if the solve no longer needs it), `src/funsuite_bgc_np/setup_envs.py` / `setup_tools.py` (health: `meme -version` == 4.11.2, `fimo --version` ≥ 4.11.2), `src/funsuite_bgc_np/cassis.py` (the version check), `tests/test_cassis.py`, `tests/test_setup.py`, `CLAUDE.md` (`FUNSUITE_MEME_DIR` row), `docs/third_party_licenses.md`, `docs/bgc_mining.md`.

Do:
0. Solve and build the env in a scratch prefix on osx-64 (Rosetta) and linux-64; record the build string.
1. Real data, base against branch: standalone `funsuite cassis` on the demo anchors and `funsuite icsbgc` on a genome with PF05141 anchors, MEME 4.12.0 against 4.11.2: compare `<anchor>_all_predictions.csv` and the chosen borders. Identical → proceed; different → list every difference and ASK before merging.
2. `FUNSUITE_MEME_DIR` stays the one variable; T258 passes the same `bin/` to antiSMASH.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite setup --check-only --tools cassis    # reports MEME 4.11.2
```

Done when: one MEME (4.11.2) is installed and verified, `cassis.pl` and ICSBGC give the same borders as with 4.12.0 or the user accepted the listed differences.

Commit: `build(meme): pin the one MEME Suite to 4.11.2 so antiSMASH and cassis.pl share it`

## Outcome

**What changed.** `workflow/envs/meme.yaml` pins `meme=4.11.2=py311pl5321*_9` (conda-forge + bioconda, no `defaults`, no `icu=58`: build 9 links conda-forge's libxml2 2.13). `cassis.py`: `MEME_SUPPORTED_VERSION = "4.11.2"`, `FIMO_VERSION_RANGE` ([4.11.2, 5)), `MEME_VERSION_FLAGS`, `MEME_ENV_FILE` / `MEME_ENV_NAME` / `MEME_DIR_VAR`, `meme_suite_versions` (runs `meme -version` / `fimo --version` through `run_process` + `TimeLimit.probe`) and `meme_suite_version_problems` (MEME exactly 4.11.2 as antiSMASH 8.0.4 compares it, FIMO in the range; each problem names the binary, the version and the remedy); `verify_cassis_dependencies` (cassis and icsbgc pre-flight) refuses any other MEME; the run manifest records `tool_version.fimo` beside `meme`. `setup_tools._check_cassis_stack` (health of cassis and icsbgc, the onstart gate, the web launcher's availability) records `status["versions"]` and refuses another MEME; `_print_health` prints the versions it verified (`✓ cassis: ready (meme 4.11.2, fimo 4.11.2)`). `FUNSUITE_MEME_DIR` stays the one variable; T258 can hand the same `bin/` to antiSMASH (`--executable-paths meme=<bin>/meme,fimo=<bin>/fimo`) and reuse `find_meme_binaries` / `meme_suite_versions` / `meme_suite_version_problems`.

**Step 0, the env.** bioconda `meme 4.11.2` build 9 for Python 3.11 / Perl 5.32: osx-64 `py311pl5321he8cd670_9` (created in a scratch prefix with `CONDA_SUBDIR=osx-64`, 19 s: libxml2 2.13.9, libxslt 1.1.43, perl 5.32.1, python 3.11.17, every package from conda-forge or bioconda; `meme` links only libxml2, `fimo` libxml2 + libxslt; `meme -version`, `fimo --version` and `fimo -version` print `4.11.2`), linux-64 `py311pl5321h26e5ae5_9` (solved with `CONDA_SUBDIR=linux-64 CONDA_OVERRIDE_GLIBC=2.28`, dry run: icu 75.1 comes in through libxml2, not pinned). antiSMASH 8.0.4's own `antismash.detection.cassis.check_prereqs` (run in `funsuite-antismash` with `--cassis --executable-paths`) returns `[]` on the new env and `Incompatible MEME version, expected 4.11.2 but found 4.12.0` on the existing `funsuite-meme`.

**Step 1, 4.12.0 against 4.11.2 (decision 39: differences accepted, stop only on a lost region or BGC).** `funsuite cassis` on Af293 chromosome 6 (`data/genomes/NC_007199.1`, copied to scratch), the six anchors of the 2026-09-30 demo, `--cpus 3`, the 4.12.0 named env with the base code and the 4.11.2 scratch env with the branch code (anchor `AFUA_6G09660` with the base code for both):

| anchor | `_all_predictions.csv` | reported cluster dirs | MEME motifs (width, sites, E, regex) | FIMO searches with a printed difference |
| --- | --- | --- | --- | --- |
| AFUA_6G03480 | identical | identical (`AFUA_6G03470_to_AFUA_6G03510`, `AFUA_6G03480_to_AFUA_6G03480`) | 250/250 identical | 47 of 181 |
| AFUA_6G07240 | identical | identical (`AFUA_6G07190_to_AFUA_6G07240`) | 250/250 | 1 of 136 |
| AFUA_6G08560 | identical | identical (2 dirs) | 250/250 | 3 of 166 |
| AFUA_6G09610 | identical | identical (`AFUA_6G09420_to_AFUA_6G09670`) | 250/250 | 2 of 167 |
| AFUA_6G09660 | identical | identical (`AFUA_6G09630_to_AFUA_6G09785`) | 250/250 | 2 of 220 |
| AFUA_6G12050 | identical | identical (`AFUA_6G12000_to_AFUA_6G12150`) | 250/250 | 3 of 85 |

`CASSISParser` reads the same 8 clusters from both trees (7 for the five-anchor run, 1 for AFUA_6G09660) with identical records and borders (e.g. 2,346,513-2,406,212 for gliotoxin) and identical notes. The 4.12.0 predictions also equal the demo's 4.12.0 run at 10 CPUs. **Every difference found:** FIMO 4.11.2 reports the same sites with the same scores in every search, but prints the p-value of 63 site hits and the q-value of 11 others differently in the last digit (`5.39e-05` / `5.38e-05`, `0.0867` / `0.0866`), and its `fimo.txt` has the 4.11 header (`#pattern name`, which `cassis.pl` reads) and names the MEME motif `1` instead of its consensus; through the lowest p-value per promoter this changes 57 rows of `bs_per_promoter_fimo.csv`, never a binding-site count, so no prediction, border or cluster changes. No region and no BGC is lost. The committed fixture `tests/fixtures/cassis/` (MEME 4.12.0 from source, 2026-09-23) is reproduced byte for byte by the 4.11.2 run (README row added). Run time: 2,922 s (4.12.0) and 2,917 s (4.11.2) for five anchors.

**ICSBGC, 4.12.0 against 4.11.2 (follow-up of 2026-10-20, measured to the end).** `funsuite icsbgc` on Af293 chromosome 5 (`NC_007198.1` extracted from `GCF_000002655.1.gbff`: 1,367 CDS, 1,407 gene features written for `cassis.pl`; one PF05141 anchor, `AFUA_5G02660`), `--cpus 3`, the two runs side by side from scratch directories: the base code (`t261-input-files-give-identity-only`) with the named 4.12.0 `funsuite-meme`, the branch code with the scratch 4.11.2 build. Identical in both: the summary TSV and JSON, the cluster GenBank, GFF3 and FASTA, `funsuite_icsbgc_run.json`, `annotation.tsv`, `genome.fasta`, the promoter files, `AFUA_5G02660_all_predictions.csv` (83 predictions), the two reported cluster directories (`AFUA_5G02610_to_AFUA_5G02690`, `AFUA_5G02660_to_AFUA_5G02670`), the locus ICSBGC chose (`ics_cluster_01`, NC_007198.1:685,654-700,845, `AFUA_5G02610` to `AFUA_5G02670`, 8 genes, motif `+0_-3`, score 0.36), the locus `ICSBGCParser` reads, the two clusters `CASSISParser` reads from `boundaries/`, and all 250 MEME motifs. **Every difference:** FIMO found the same 43,273 site hits with the same scores in all 200 searches and prints 10 p-values differently in the last digit (`4.59e-06` / `4.58e-06`, `5.77e-05` / `5.76e-05`; no q-value differs) in 5 of them (`+3_-0`, `+6_-9` to `+6_-12`), which changes the lowest-p-value column of 10 rows of `bs_per_promoter_fimo.csv`, never a binding-site count; `NC_007198.1_cassis_runs.json` records `meme` 4.11.2 and `fimo` 4.11.2 in place of `meme` 4.12.0. Both runs also equal the 4.12.0 demo of 2026-09-30 (`~/funsuite-demo/results-full/NC_007198.1/icsbgc`, 10 CPUs) in every output but `num_cpus` and the `notes: []` the newer manifest writes. No region and no BGC is lost. Run time 673 s for each version (run at the same time, 3 CPUs each, under Rosetta 2).

**Not verified.** The named env `funsuite-meme` was not rebuilt (protocol): `funsuite setup --tools cassis` rebuilds it (its recorded fingerprint `1e3dfcc…` differs from the new spec's `5afd8e4…`, `_rebuild_reason` says so). linux-64 was solved, not built or run. Not run on a native Linux host.

**Deployment.** After the merge, on this host `funsuite setup --tools cassis` (about 20-60 s for the env; the CASSIS clone is reused) rebuilds `funsuite-meme` at 4.11.2 for osx-64; until then the `cassis` / `icsbgc` pre-flight, `--check-only` and the web launcher report "is MEME 4.12.0, but CASSIS runs with MEME 4.11.2 exactly", and `icsbgc` in the default tool list stops at pre-flight.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
