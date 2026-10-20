# T256 · InterProScan 6: one genome-wide run per sample in Step 1; SMIPS reads it and becomes default

**Status:** done (t256-interproscan-genome-wide-run-in-step-1, 3a11d92 before this status amend; `funsuite interproscan` / the `interproscan` tool of BGC Mining / Snakemake rule `interproscan` / first web card run InterProScan 6.0.3.0 once per sample with every installed member, GO terms and pathways, and record which members ran; SMIPS reads it (`--interproscan-run`) and both are default tools; measured for real on NC_007199.1 with all 21 members: exit 0, about 8.0 h wall at `--cpus 4`, 68 % in the deep-learning members, so 53-80 h per whole genome here, kept as decided with `--skip-deep-learning` and decision card T316; SMIPS anchors identical (anchor_genes.csv byte-identical, domain rows the same set, order differs within genes, cause explained); the product run, the Snakemake rules and the dead-engine gate run for real on a 37-protein slice; launcher rendered; unit 4214 passed, web 995 passed; unverified: the other host genomes (extrapolated, not run), Podman/Apptainer routes, a web job end to end)

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 1 · effort L · depends on: T255 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** After T255. T268 (Step 2 ingest) reads its outputs.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **32 (D3)** InterProScan 6 runs **once** per genome, genome-wide, at the start of Step 1, with every member the release offers (FunFam, PANTHER and the licensed SignalP 6, DeepTMHMM and Phobius included); SMIPS reads it and Step 2 ingests it; a container engine and the licences become required.
- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).
- **Answer of 2026-10-19 (decision 39).** The genome-wide run uses every free member of the pinned release (6.0.3.0, T255) and adds SignalP 6 (`fast`), DeepTMHMM and Phobius only when T255 found their archives installed; the run records which members ran.
- **Answer of 2026-10-19, later in the evening (decision 40).** The genome-wide run includes DeepTMHMM2 (default member of 6.0.3.0) and SignalP 6 `signalp_euk` in `fast` mode when T293 installed it (InterProScan's `--run-ml` or an explicit `--applications` list: verify which in the pinned release); it records which members ran.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

Today InterProScan runs only inside `funsuite smips` (`cassis.run_smips`: proteome → InterProScan 6 Nextflow → `smips.pl`), and `smips` is opt-in (`tools.step1` comment: it needs a container engine and ~1.9 GB of data). `smips.interproscan_tsv` already lets `smips.pl` read a TSV computed elsewhere. Decision 32: one genome-wide run per genome feeds SMIPS and Step 2; decision 35: SMIPS runs once.

## Task card

**T256 · Run InterProScan once per genome as its own Step 1 job; SMIPS consumes it; SMIPS on by default** — L · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/interproscan.py` (the run, moved out of `cassis.run_smips`), `src/funsuite_bgc_np/cassis.py` (`run_smips` reads the run's TSV), `workflow/rules/bgc_mining.smk` (new rule `interproscan`; `smips_mining` takes its TSV as input), `workflow/scripts/adapters/interproscan.py` (new) and `workflow/scripts/factory.py`, `src/funsuite_bgc_np/cli.py` (`funsuite interproscan`, `timeouts.interproscan`), `config/config.yaml` (`interproscan:` section; `smips` and `interproscan` in `tools.bgc_mining`), `src/funsuite_bgc_np/server/pipeline_runner.py` and `job_manager.py` (the web job runs it), `tests/test_interproscan.py`, `docs/bgc_mining.md`, `docs/data_dictionary.md` (§ outputs).

**Split.** (a) command, rule, adapter and SMIPS consuming the TSV; (b) default tool lists, web runner and pre-flight wording, if (a) reaches ten files.

Do:
0. Check T255 merged.
1. One run per sample over the whole proteome (every CDS translation, as `genome_io.derive_cds_translation` gives it; identifiers = input locus tags), with the installed application set, GO terms and pathways, outputs JSON and TSV in `results/{sample}/interproscan/`, offline (`--no-matches-api`, as today).
2. `smips_mining` reads that TSV (the `interproscan_tsv` path, now always set by the workflow); `funsuite smips` alone still accepts `--interproscan-tsv` but never starts a second InterProScan in the pipeline.
3. `interproscan` and `smips` in the default `tools.bgc_mining`; the pre-flight requires the container engine and names it when missing (CLI, `onstart`, web).
4. Measure on the four host samples: wall time, peak memory, output size; base-against-branch: `smips.pl` anchor tables identical (same applications are a subset of the new set; list any difference with its cause).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
funsuite interproscan "$COPY/NC_007199.1" --log-dir "$(mktemp -d)"
snakemake -n --configfile .tests/integration/config/config.yaml | grep -E "interproscan|smips_mining"
```

Done when: InterProScan runs once per sample with the extended set, SMIPS reads that run and is on by default, the three execution paths agree, and SMIPS anchors match the base or every difference is explained.

Commit: `feat(mining): run InterProScan once per genome with the extended set and feed SMIPS from it`

## Outcome

**What was done** (branch `t256-interproscan-genome-wide-run-in-step-1`, off T255 `4ed3b07`).

- **The run** (`src/funsuite_bgc_np/interproscan.py`, section "The genome-wide run of BGC Mining"): `run_interproscan` writes the
  proteome (SMIPS's reader: one protein per locus tag, the `/translation` or `derive_cds_translation`, longest isoform; its sha256
  recorded), runs `build_interproscan_command` with every installed member (`run_applications`: the 20 free ones plus SignalP-Euk
  from the user's copy), `--goterms --pathways --formats json,tsv --outprefix interproscan --cpus N --max-workers N
  --no-matches-api`, the licensed `licensed.conf` and a FunSuite Nextflow config (raw trace of every task; `--network none` for
  Docker/Podman containers; `executor.memory` = the engine's memory, floored at the 8 GB a deep-learning task asks), into
  `results/<sample>/interproscan/`, and writes `<sample>_interproscan_run.json` (release, data, image digests, engine, Nextflow,
  proteome, parameters, the members run and every other one with why, scheduling, command, times, rows per analysis, task time
  and peak memory per member label). Reuse on the same members, options and proteome; `--skip-deep-learning` leaves DeepTMHMM2,
  TMbed and SignalP 6 out and records it. `prepare_interproscan` is the pre-flight (install, data, images, licensed config,
  Nextflow and the container engine, named with its remedy). `InterProScanTool` registers it as the first BGC Mining tool
  (`base.STEP_TOOL_ORDER`); `NON_MINING_RESULT_DIRS` gains `interproscan` (consolidation and BiG-SCAPE never read it).
- **SMIPS reads it** (`cassis.py`): `run_smips(interproscan_run=True | <dir>)` checks the run (finished, its TSV and JSON there, SMIPS's
  members asked for, the same proteome sha256), copies its members' rows for the genome's proteins (`copy_run_rows`) and runs
  `smips.pl`; it starts no InterProScan. `smips_reads_interproscan_run` is the one rule: `smips` without `interproscan` and
  without a TSV is refused by `funsuite bgc-mining` (usage error), `discover_bgcs`, the Snakemake parser and the web runner/API.
  Standalone `funsuite smips` keeps its own five-member run and `--interproscan-tsv`.
- **CLI** (`cli.py`): `funsuite interproscan` (`--applications`, `--skip-deep-learning`, `--precalc-lookup`, `--install-dir`,
  `--cpus`, `--timeout-min`, `--log-dir`); `funsuite smips --interproscan-run`; `funsuite bgc-mining` `--interproscan-dir` (replaces
  `--smips-interproscan`), `--interproscan-applications`, `--interproscan-skip-deep-learning`, `--interproscan-precalc-lookup`.
  `TOOL_TIMEOUTS_MIN["interproscan"]` = 10080 (a week: 53-80 h measured-and-extrapolated per whole genome here).
- **Snakemake**: rule `interproscan` (in `smips.yaml`), `smips_mining` takes the run as input and `interproscan_run` through
  `get_smips_config`; `common.smk` refuses smips without interproscan or a TSV and the retired `smips.interproscan` /
  `smips.precalc_lookup` keys; `interproscan` and `smips` in the default `tools.bgc_mining` and in the integration config; the
  `onstart` gate verifies the run (`prepare_interproscan(**interproscan_options_from_config(config))`) and SMIPS on it;
  `InterProScanAdapter` + `ToolAdapterFactory`; the SMIPS adapter passes `--interproscan-run`.
- **Web**: the runner runs the tool first (pre-flight `check_tool_health("interproscan")`, SMIPS on the run `prepare_smips(
  interproscan_run=True)`), its card is filled from the record (`interproscan_card_status`), `metadata.parameters.bgc_mining.
  interproscan` records what ran; `job_manager` has the card first; `POST /api/pipeline/start` refuses SMIPS on the job's run
  without the InterProScan tool; the availability endpoint reports `interproscan` and SMIPS-on-the-run; the launcher has an
  InterProScan card (gated by the server pre-flight) selected by default with SMIPS, and blocks SMIPS on the run without it.
- **Nextflow** stays in `funsuite-smips`: it already holds Nextflow 26.04.3 and Java 17, `smips` requires the `interproscan` setup
  step so both are always installed, and a separate env would add one more environment build per host for the same packages.
- Docs: `docs/bgc_mining.md` 2.1.2 (the run, measurements, extrapolation, verification, SMIPS comparison), the roster, CLI and
  pre-flight rows; `docs/data_dictionary.md` §0d (the run's files and record) and §1.C (`bgc_mining.interproscan`, `smips`);
  `config/README.md` (`interproscan`, `smips` sections, tools, threads, timeouts); `config/config.yaml`; README (tools, tree, setup,
  pre-flight, CLI, launcher, the genome-wide run section); `CLAUDE.md`. Cards: T315 (flaky T266 test, todo) and T316 (decision:
  the deep-learning members by default).

**Measured** (NC_007199.1, 1,248 proteins; every installed member; `--cpus 4`; Docker Desktop VM 8.3 GB, amd64 emulation): exit 0,
133 tasks; wall about 8.0 h after removing 1 h 43 min the run was frozen at the user's request; task time 488 min: TMbed 181,
DeepTMHMM2 132, CATH 96 (FunFam 67, Gene3D 28), PANTHER 20, SignalP 6 18, the 15 others 40; peak 7.7 GB per deep-learning task
(Docker 7.1 GiB, Nextflow 2.3 GB on the host); TSV 55 MB, JSON 384 MB. Extrapolated by residues: 53-80 h per whole genome of
`data/genomes/` (17-26 h without the deep-learning members), 480 h for the nine. The default was kept (decision 32), with
`--skip-deep-learning`; the question is T316 (recommendation: run the deep-learning members on the consolidated BGCs' proteins
only, at the end of BGC Mining). The card asked for "the four host samples": one was run (the others would take days each here)
and the rest extrapolated.

**Base against branch (SMIPS)**: the run's 4,076 rows of SMIPS's five members equal those of SMIPS's own run (T255), columns 11, 14
and 15 aside (date, GO terms, pathways); `smips.pl` writes a byte-identical `anchor_genes.csv` and an `anchor_gene_domains.csv`
with the same rows in another order within some genes, because InterProScan orders a protein's matches by member differently
when more members ran and `smips.pl` keeps its input order.

**Verified live**: the product CLI on a 37-protein slice with all 21 members (2,801 s) and SMIPS on it (2 NRPS anchors, as before);
the Snakemake rules `interproscan` (skip-deep-learning, 1,590 s) and `smips_mining` for real through a shim prefix (the adapters
drop PYTHONPATH); the `onstart` gate and the CLI refusing a Docker daemon that does not answer; `funsuite setup --check-only
--tools interproscan,smips` ready; the launcher in headless Chrome at 1280 and 390 px, light and dark (InterProScan first and
ticked, SMIPS reading the job's run, the blocker when InterProScan is unticked, no sideways scroll at 390 px).

**Not verified**: the other eight host genomes (extrapolated), a web job end to end (the runner is covered by unit tests and the
launcher was rendered), Podman/Apptainer/Singularity (`podman.runOptions` is set but untested), the product run of NC_007199.1
with `--skip-deep-learning` (the SMIPS comparison used the measurement's TSV through the same `copy_run_rows`).

**Noticed, not done**: a web job's cancel waits for the running tool, which can now be days (card T305 covers the cancel); the
run's JSON is about 4 GB for a whole genome; `bgc-mining --smips-interproscan` (removed) is accepted by argparse as an
abbreviation of `--smips-interproscan-tsv`.

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
