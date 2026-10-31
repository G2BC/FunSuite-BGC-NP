# T607 · Validation: leave-own-strain, -species and -genus-out evaluation of curated matching and transfer, and the predicted-vs-curated benchmark

**Status:** done (partial; branch `t607-curated-holdout-validation`, this commit; tasks 1, 2, 4, 5 built and unit-tested, run on Af293 only from kept DIAMOND tables with no tool run; REMAINS in card T619: task 3's five held-out genomes with the PI's truth sets, the D-C2 decision on adequate n and the PI's confirmation of the thresholds; the pack's id T596 was renumbered at import)

**Feature:** benchmark · curated pack 2026-10-30, lane Benchmark

Python · effort L + compute (Step 2 to 5 re-runs from cached Step 1) · depends on: T600–T604

## Why this card exists

Af293 is the source organism of most of its own references, so an S1 on Af293 measures retrieval, not transfer. The 16/21 S1 count is circular by construction. The labels' thresholds are provisional (decision 56) and must be calibrated where the answer is not in the reference set. Two further dependencies limit independence: f-BGM was trained on FunBGCs (2024-06-22 snapshot), and BGC-MAP on MIBiG 4.0.

## Task

1. Hold-out modes on the curated reference sets at query time (no rebuild of the search databases; filter the `ref_hit` rows and entries by taxid): `exclude_strain`, `exclude_species`, `exclude_genus`, recorded on the run.
2. Metrics per label and mode, with Wilson 95 % intervals:
   - S1 precision: an attached compound equals a truth compound of the cluster (InChIKey skeleton).
   - S2 precision: a truth compound or a congener, i.e. the same NPClassifier class and a recorded missing-gene explanation.
   - Recall per characterised cluster.
   - The rate of S3/S4 on clusters that have a truth compound.
3. Genomes: Af293 (with `tests/fixtures/af293/`, T459) plus the PI's held-out list; the candidates resolved on 2026-10-23 are A. nidulans FGSC A4, A. terreus NIH2624, P. rubens Wisconsin 54-1255, F. graminearum PH-1 and B. cinerea B05.10.
4. **Policy hook for D-C2**: if S2 precision under `exclude_species` is below 0.80, S2 reverts from `curated_analogue` to `analog_of`. This is a versioned policy change, not a silent switch.
5. Report the `curated_vs_predicted.tsv` summary (T602) per genome as the structure engine's accuracy on clusters with a known product.

## Acceptance

A versioned report (`docs/benchmarks/curated_match_<date>.md`) with every number traceable to a run id, and the threshold table either confirmed or revised by the PI.

## Outcome

- `bgc_annotate/curated_holdout.py` (pure): the modes `exclude_strain|species|genus` as sets of T437 taxon relations, the run's `holdout_record`, Wilson intervals, the metrics (S1/S2 precision, recall, S3/S4 rate) and `s2_claim_check` (reports D-C2's 0.80 condition, never changes the policy). `curated_match.decide_bgc` takes `excluded_relations` (default empty: production unchanged); the policy switch itself is the existing `TOOL_DEFAULTS["curated_match"]["s2_claim"]` + `rule_version`, changed only by a recorded decision.
- `tests/benchmark/curated_holdout_af293.py` (maintainer script, a script and not a `funsuite` command: it reads a kept tree and the ground-truth fixture, like T538's) and the report `docs/benchmarks/curated_match_2026-10-31.md` with its JSON.
- Af293-only result: S1 15 clusters with no hold-out, 0 under `exclude_species`; recall 0.71 to 0.07; S2 precision under `exclude_species` 1/2 (n too small to flip D-C2). Truth is a proxy (the cluster's own MIBiG entry compounds); not the PI's held-out set.
- Tests: `tests/test_curated_holdout.py` (modes, filter on a synthetic catalog, Wilson oracle, metrics, mutants).
