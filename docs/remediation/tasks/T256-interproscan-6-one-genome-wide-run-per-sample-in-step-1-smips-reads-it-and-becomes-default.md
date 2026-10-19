# T256 · InterProScan 6: one genome-wide run per sample in Step 1; SMIPS reads it and becomes default

**Status:** todo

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

(empty until the card is run)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
