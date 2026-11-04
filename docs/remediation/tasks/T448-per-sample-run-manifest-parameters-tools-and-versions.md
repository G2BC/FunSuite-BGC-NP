# T448 · The per-sample run manifest: what was asked, with which parameters, tools, databases and environments

**Status:** todo (written in the board review of 2026-11-04, decision 77; the audit's T448, never imported)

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

*Written by the session that runs this card.*
