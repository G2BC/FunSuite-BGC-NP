# T619 · Validation: curated matching on the PI's held-out genomes (remainder of T607)

**Status:** todo (blocked on the PI's truth sets and the user's approval of the compute)

**Feature:** benchmark · curated pack 2026-10-30, lane Benchmark

Python · effort M + compute · depends on: T607 (the hold-out modes, metrics and script exist)

## Task

1. The PI supplies, per held-out genome (A. nidulans FGSC A4, A. terreus NIH2624, P. rubens Wisconsin 54-1255, F. graminearum PH-1, B. cinerea B05.10), the characterised clusters with their loci and compounds (InChIKeys); the user approves running Steps 1 to 2 (cached Step 1 where it exists) on them.
2. Run `tests/benchmark/curated_holdout_af293.py`'s method on each (generalise its genome taxid, truth loader and tree arguments), in the four modes, with the PI's congener rule in place of the MIBiG-class proxy (NPClassifier class, when run).
3. Decide D-C2 (S2 `curated_analogue` or `analog_of`) on the pooled n; confirm or revise the S1-S4 thresholds with the PI; record the decision in `TOOL_DEFAULTS["curated_match"]` and its `rule_version`.
4. Re-run on a current split-tree Af293 and add `curated_vs_predicted.tsv` per genome to `docs/benchmarks/`.

## Acceptance

A versioned `docs/benchmarks/curated_match_<date>.md` for the held-out genomes with every number traceable to a run id and the threshold table confirmed or revised by the PI.

## Board review (2026-11-04)

Still blocked on the PI's truth sets and compute. It matters for the S2 claim: `docs/benchmarks/curated_match_2026-10-31.md` measured S2 precision 1/2 under `exclude_species` against D-C2's revert floor of 0.80. Ask the PI for one held-out list that serves T441 and T619.
