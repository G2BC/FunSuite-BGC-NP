# T767 · A gene the family-domain choice put in place gets its miniprot support

**Status:** done (t767-family-choice-genes-get-their-miniprot-support, this commit, off t766-gene-prediction-genes-per-tool 9e0426ea; unit tier 13,522 passed and 2 failed (the two Ctrl-C tests of `test_starbase_batch.py`, which pass alone), ruff 0, `npm test` 3,334 passed and 0 failed, `npm run build` ok; the new support computed again on the kept miniprot files of SSB000429.1 without running a tool; no Snakemake dry run: no workflow file or config key changed; nothing run live with the real tools)

**Feature:** Gene Prediction (Step 0)

Gene Prediction · effort S · depends on: T766 (the page's per-tool counts), T570 (the family-domain choice), T559 (the combination), T566 (the projection) · the user, 2026-11-08 ("yes" to a follow-up card)

## The gap (found by T766)

`PredictedGene.support.protein_alignments_intact` counts the intact miniprot alignments that support a kept gene (`funsuite-heuristic:gene-prediction-support`, the rescue's `supports` rule). A gene the family-domain choice put in place (`curation` `family_domain_choice`; `strategies._family_extra`) recorded only `predictors_agreeing`, so T766's "N supported" for miniprot (`gene_prediction/genes_per_tool.py`) missed it. On SSB000429.1 the starfish YR gene `g00010` is such a gene: 55 of 80 were counted.

## What changed

- One producer function for the three counts of every kept gene (`strategies._support_of`, over `rescue.assess`; `_assessment_of` makes the assessment of a model the combination never held): the consensus, the rescue and a host model were already assessed; **a projection** recorded `references` and no lesion count, and **the family-domain choice** (a host model, a projection, a repaired projection or a predictor's model the combination had not kept) recorded no alignment count. A projected model keeps its `references` when they are more than the run's own list (the NCBI fallback is a separate miniprot search of the same step), a repaired projection counts at least the alignment it was made from.
- When miniprot did not answer, the two alignment counts are `None` (not recorded), not `0` (this was `0` for every kept gene and `0` in the host curation's and the rescue's records); the family-domain choice's curation record now carries `intact_alignments` like the rescue's and the projection's.
- Gene Prediction policy 1.19.0 -> 1.20.0 (recorded values change); the web goldens `genePrediction.report.json` / `.summary.json` regenerated for the version only.
- Docs: `docs/gene_prediction.md` (the support rule, §4.11 and §7), `docs/data_dictionary.md` §14 (`PredictedGeneSupport`, `genes_supported`), `docs/features_and_rules.md` (GP-10, GP-17), `CHANGELOG.md`, `CLAUDE.md`. T766's wording "exactly the gene's CDS structure" was wrong (the rule is the rescue's `supports`: the same frame, every intron inside both spans shared, at least half of the shorter CDS) and is corrected.

## Outcome

**Verified on SSB000429.1 without running a tool** (`/Users/alexandre/funsuite-batch/starbase-curated-ebc-v0.2/results/SSB000429.1/b_step0_gene_prediction/`, read only; the report is policy 1.18.0): the 80 kept genes were assessed with the fixed function against the run's own kept miniprot evidence (`raw/miniprot/alignments.gff` parsed by `parse_alignments`, classes from `evidence/miniprot_alignments.tsv`: 6,073 alignments, 2,775 intact, 1,626 lesion-called). The 63 genes of the consensus, the rescue and the single-source path reproduce their recorded `protein_alignments_intact` and `protein_alignments_lesion` exactly (39 + 17 + 7 of 63), so the reconstruction is the producer's. The changes:

- `g00010` (541-2193, the starfish YR gene, `family_domain_choice`): intact `null` -> 17, lesion `null` -> 59. **Miniprot "supported" goes from 55 to 56 of 80.**
- The 16 `homology_projected` genes gain a lesion count (it was `null`); intact is unchanged for 15, and `g00710` goes 1 -> 3 (its `references` is 1, the run's list holds 3 alignments that support it).
- `predictors_agreeing` is unchanged for all 80.

**Paths checked.** Already made by `rescue.assess`: the consensus, the rescue, a host model the curation protected. Made now by the same function: a projection (it recorded `references` only, no lesion count), a model the family-domain choice put in place (a host model, a projection, a repaired projection or a predictor's model the combination had not kept: no alignment count). Not changed: a single-predictor strategy runs no miniprot and records only `predictors_agreeing` (1). The values that stay by design: `references` for a projected model when it is more than the run's list (the NCBI fallback's alignments are a separate miniprot search), and 1 for a repaired projection.

**Decisions made inside the card.** (1) The intact count of a projected gene is the larger of its `references` and the run's own count by `supports` (not the sum); it changes the recorded value of one gene on SSB000429.1. (2) A run in which miniprot did not answer records `null` for both alignment counts, not `0` (it recorded `0` before, also in the host curation's and the rescue's `intact_alignments`). (3) The family-domain choice's curation record carries `intact_alignments`. (4) Policy 1.19.0 -> 1.20.0. (5) T766 said "an alignment of exactly the gene's CDS structure"; the rule is `supports` (same frame, every intron inside both spans shared, at least half of the shorter CDS), and T766's words are corrected.

**Not changed.** A report on disk keeps its recorded counts (the page shows 55 for SSB000429.1 until `funsuite gene-prediction` runs again); `genes_per_tool` rule version 1 (the counting rule did not change, its inputs did).

Tests: `tests/test_gene_prediction_support.py` (15: the helpers on a host model, a projection, a repaired projection, a predictor's model and miniprot not answering; the whole path in `run_combined_strategy` / `finish_step` on T566's synthetic scene, with and without the family-domain choice, and with a failed miniprot; 4 mutants of the producer (a family gene without a count, references only, no lesion count for a projection, `0` for a miniprot that did not answer) beside the unmutated run), `tests/test_related_species_projection.py` (the projected winner's count is the gene's support: 2 and 1), the regenerated `web/src/tests/genePrediction.*.json` (the version only).
