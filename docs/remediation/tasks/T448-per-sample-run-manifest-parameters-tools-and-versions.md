# T448 · The per-sample run manifest: what was asked, with which parameters, tools, databases and environments

**Status:** done (t448-t651-run-manifest-and-step-commit, this commit; a CLI and a Snakemake consolidation record what they were asked in a web job's shape, the manifest's one `run` block copies parameters, tool labels, BGC Annotate's tool versions and step levels from the reports; unit tier + node tests green, the CLI path run for real on a tiny tree; the environments and databases are NOT recorded: card T745)

**Feature:** Reproducibility

Python · effort L · depends on: T645 (done), T623 / T624 (done) · take with T651 · audit rows C13, C14

## Why

The assessment of 2026-10-23 asked for one per-sample record of a run: input sha256, FunSuite commit, effective parameters, the tools a CLI or
Snakemake run asked for, tool and database versions and the resolved environments. Parts exist now: `results_manifest.json` lists the tree's files
with their sha256 and the FunSuite commit (`results_layout.build_manifest`, T623, T624, T645), `input_record.json` records the inputs (T623), and a web
job writes `metadata.parameters` (decision 21). Still missing:

- **What a CLI or Snakemake run asked for.** They write no job parameters, so the web says `not_in_report` for a tool a CLI run left out and cannot
  tell "not requested" from "requested and absent" (T431's gap, `utils/toolStates.ts`).
- **One table of tool and database versions** (each step records its own, in different places) and the environments that ran each step (prefix and
  the spec fingerprint `<prefix>/share/funsuite/env-spec.sha256`).
- The assessment's content-addressed reuse ("the cache key is a hash of input, parameters, versions and commit"): check first what BGC Annotate's
  `runner.cache_key_of` already holds before adding anything.

## Task

1. Audit what `results_manifest.json`, `input_record.json`, `metadata.parameters` and the step reports record today; write the gap in the card's Outcome.
2. Record what a CLI and a Snakemake run asked for, in the same shape as a web job's `metadata.parameters`, so `toolStates.ts` gives `not_requested`
   for them too.
3. A versions and environments section in the manifest, read from what the steps already record (never probed again at export).

## Verify

`python -m pytest -m "not integration" -q -k "manifest or provenance or parameters"` · `npm --prefix web test`

## Outcome

**The audit (item 1): what a run recorded before this card.**

| Where | Records | Gap |
| --- | --- | --- |
| `results_manifest.json` (`results_layout.build_manifest`, T623, T624, T645) | layout, every file with size and sha256, the FunSuite commit and dirty flag of the code that wrote it | nothing of what the run asked for, no tool versions |
| `a_input/input_record.json` (`write_input_record`, T623) | the input files (name, size, sha256) and the Step 0 hand-off | not parameters |
| `metadata.parameters` of the dataset (`pipeline_runner.job_parameters`, T126) | everything a **web job** ran with, every step | written by the web runner only: a CLI or Snakemake report had none, so `utils/toolStates.ts` could only say `not_in_report` for a mining tool the run left out |
| `metadata.tool_runs`, each BGC's `tool_predictions[].method`, `metadata.bigscape.method` | the labels (`upstream:<tool>@<version>`) of the BGC Mining tools | in the report only; nowhere gathered |
| `metadata.bgc_annotate.tool_runs` of the merged dataset (T432) | BGC Annotate's annotator, tool, `tool_version`, status | the databases (`AnnotationToolRun.databases`) stay in `bgc_annotate.json`, not in the dataset |
| `final_report` (T620) | step levels, the commit of the export | one commit for the whole tree |
| `provenance.py` (T645) | the code | the environments and databases are recorded by no step |

**What this card built.** (1) `run_record.py`: `command_parameters` and `ConsolidationEngine._command_parameters` write `metadata.parameters` from the consolidation, the one place `funsuite bgc-mining`, `funsuite consolidate` and the Snakemake rule `bgc_consolidation` share. It has the web job's shape and values for what the consolidation knows (`mining_tools`, `consolidation`, `mibig_blast`, `bigscape`, `corefinder`, `cpus`, `tool_methods`), `source` `funsuite-cli` or `funsuite-snakemake` (Snakemake's `run_logged_command` sets `FUNSUITE_RUN_ENTRY=snakemake`, the only workflow change; adapters never import the package, a test keeps the two spellings equal), a `basis` that says what the values are, no section for the later steps, and no `mining_tools` key when the command was not told its tools (a plain `funsuite consolidate`: the web keeps saying "cannot tell"). A web job replaces it with its own record. (2) `toolStates.ts` needed no change: it already read `bgc_mining.mining_tools` and the `run` flags whoever wrote them (`miningStates.test.mjs` over the records the real command writes, `miningStates.cli.records.json`). (3) The manifest's one `run` block (`build_manifest(run=)`, `run_record.run_block`, data dictionary §16.R): `parameters`, `tool_methods`, `annotators` (BGC Annotate's tool runs with versions) and `steps` (levels), copied from the merged report the export holds or BGC Mining's report, `null` where the dataset records nothing; written by `refresh_manifest`, `funsuite results manifest` and `migrate`; a manifest written before it loads and verifies unchanged. (4) BGC Annotate's `not_requested` reason reads a tools list only from a `funsuite-web` record (its sentence names a web job); `JobParameters` in `bgc.ts` takes the three sources and makes the later steps' sections optional.

**Not built (card T745).** The environment each tool ran in (prefix, `env-spec.sha256`) and the databases it read: no step records them, and the card forbids probing at export, so they need each step to record them at its pre-flight.
