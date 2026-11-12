# T783 · Gene Prediction: genes whose every model is weak and that occur on one Starship only

**Status:** done (branch t783-flag-single-source-gene-models; option A built and renamed `weak_gene_model` with the host-model rule, both as the user decided on 2026-11-12: GP-18, policy 1.21.0; verified by the unit tier, `npm --prefix web test` and a read-only replay on the kept 368-Starship batch: 6,723 of 25,294 kept genes flagged; not verified in a browser or by a fresh Gene Prediction run, see Outcome)

**Feature:** Gene Prediction · found by the read-only study of card T287 (Phase 0, 2026-11-11), which proposed this card

Python · effort S to M, depending on the option · depends on: T547 (Gene Prediction), T551 (the intact-model gate), T766 and T767 (per-gene
support) · spec: `docs/gene_prediction.md` §5-§7

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-11 on the kept EBC batch, base `aa160648`)

T287's Phase 0 counted the support of every gene of the 368 curated Starships (25,294 genes; the study's report is
`~/funsuite-batch/a11-study/phase0/phase0.md`). It calls a gene model **weak** when no intact protein alignment supports it and at most one
predictor proposed it, both read from Gene Prediction's own record (`PredictedGeneSupport.protein_alignments_intact` and
`predictors_agreeing`). No new tool was run.

| Pool of genes BGC Annotate leaves without a known function | Weak models |
|---|---|
| Dark (no named family, no informative reference) | 40.8 % |
| Carrying a transposable-element signature | 22.5 % |
| Carrying a named InterPro family | 12.7 % |

Across all genes of unknown role, 47 % rest on a single predictor, 44.6 % have no intact protein alignment, and 5,186 genes are flagged
`possible_truncation_at_lesion`.

**2,697 genes (2,662 clusters at 90 % identity) occur on one Starship only, and every model in their cluster is weak.** No other Starship and
no protein database supports them. They are candidate spurious gene models: an annotation step, a structure search included, cannot find
what such a protein does if it is not a protein.

What the pipeline does with them today:
- Gene Prediction keeps them: the intact-model gate (T551) requires an intact model, not support from a second source.
- BGC Annotate annotates them like any gene.
- The final output counts them with the other genes.

The study (T287, decision D3 of 2026-11-11) searches them and flags them on every row and count. That flag lives in the study only, not in
the pipeline.

## Decision needed

- **A. Flag and count, drop nothing.** Gene Prediction records a per-gene flag, for example `single_source_model`: no intact protein
  alignment and one predictor. It is derived from the support fields it already writes, so it is not a new measurement. BGC Annotate and the
  final output count the flagged genes apart: `genes.tsv` gets a column, `genome_summary.tsv` / `starship_summary.tsv` get a count, and the
  web shows the flag in a gene's evidence drawer. No gene is removed, and no role, level or name changes. "Occurs on one Starship only"
  cannot be computed per sample (a sample is one Starship), so it stays a batch-level number.
- **B. A, plus a stricter gate for these models.** A model with no protein support and a single predictor is kept only above a length or
  score floor. That floor would be measured first on a set with known genes (the curated Starships that have a host-genome annotation,
  T564/T587). It risks removing real orphan genes, which Starship cargo can carry.
- **C. Nothing in the pipeline.** The batch-level number stays in T287's study report.

Recommendation: **A.** It applies T287's D3 ("search and flag") to the pipeline, it is cheap, and it removes nothing. B needs a measured
floor, so it could follow A once the held-out benchmark (T441) exists.

## Decided (the user, 2026-11-12)

**A.** Gene Prediction flags a gene model with no intact protein alignment and one predictor, the final output and BGC Annotate count the
flagged genes apart, and nothing is removed or renamed. B and C are not built. T287's build (its G4 item 5, the same day: weak-model genes
are searched and flagged) reuses this flag for its weak-model rows, so the study's working definition and the pipeline's flag are one.

### The first report and the user's answer (2026-11-12, "follow both recommendations")

The first build named the flag `single_source_model` and flagged every gene with one predictor and no intact alignment, `curation` not read. The report recommended two changes; the user
answered "follow both recommendations":
1. **Rename the flag `weak_gene_model`**, the study's term, because `single_source_model` is easy to confuse with the rescue's `single_source` (the recommendation: a clearer word, for
   example the study's `weak_model`). Everything carries the new name: the constant and value, the models `Literal`, the types, the dictionary, the method label
   (`funsuite-heuristic:weak-gene-model`), the module (`weak_gene_model.py`), the columns (`genes.tsv` `weak_gene_model`, summaries `genes_weak_gene_model`), `metadata.weak_gene_model`, the
   `metadata.scope` count, the web reader and drawer, the tests and the batch script.
2. **A gene a host-genome model supports is not flagged** (the recommendation: one more condition on `curation`; the 35 flagged genes that a host model also confirmed or put in place were
   0.1 % of the batch and a host model is a second source). The flag is still read from the support the gene records plus its `curation`, no new measurement.

## Task card (option A)

Files:
- `src/funsuite_bgc_np/gene_prediction/gate.py` or `step.py`: where a kept gene's flags are written.
- `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` §14, `web/src/tests/dataIngestion.test.mjs`:
  the flag's word and the counts.
- `src/funsuite_bgc_np/final_output.py` and `final_genes.py`: the column and the counts.
- `docs/gene_prediction.md`, `docs/features_and_rules.md` (a GP- rule).
- `tests/test_gene_prediction_*.py`: real cut-down records, a flagged gene and an unflagged one.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests && npm --prefix web test`; a read-only replay on the kept
batch giving the flagged count per Starship.

Commit: `feat(gene-prediction): flag single-source gene models and count them`

## Outcome

Built as decided (option A, 2026-11-12), then renamed and given the host-model rule at the user's answer of the same day (above): Gene Prediction flags, the consolidation carries, BGC Annotate and the final output count, the web names; nothing is removed, no role, level, class or name changes, and "occurs on one Starship only" stays a batch-level number.

**The flag and its definition.** `weak_gene_model` (`src/funsuite_bgc_np/weak_gene_model.py`, `funsuite-heuristic:weak-gene-model`, rule version 1, Gene Prediction policy 1.21.0, rule GP-18; rule version and policy were not moved because the flag was never merged): `support.protein_alignments_intact == 0` and `support.predictors_agreeing == 1`, **both recorded**, and **no host-genome model behind the gene**. It is those facts read together by one function (`weak_gene_model(support, curation, host_source)`); it is no new measurement. The choices, each stated in `docs/gene_prediction.md` §4.11:
- *A `null` count is not assessed, not a zero* (the protein aligner did not answer; a single-predictor strategy; the 141 genes a family-domain choice put in place in a report written before policy 1.20.0): no flag.
- *Exactly one predictor, not "at most one".* A gene with `predictors_agreeing` 0 was proposed by no predictor: a host-genome model (`host_recovered`, `host_corrected`) or a projection, whose source is `curation` / `host_source` / `projected_from`. No flag.
- *A host model that supports the gene removes the flag.* The `curation` vocabulary (`CurationKind` in `consolidation/models.py`) was read value by value: `host_confirmed` (an intact lifted host model has exactly the gene's CDS structure; the prediction stays), `host_recovered` (the gene IS the host model, adopted where the consensus had none) and `host_corrected` (the gene IS the host model, put in place of a differently structured prediction) are host support, and so is `family_domain_choice` **with a `host_source`** (the family choice chose a host model: `host_source` is set only when the chosen model is the host's; the batch holds no such gene, the rule is derived-tested). Not host support: `host_model_conflict` (the host model has another structure and the protein evidence favoured the prediction, so the host model contradicts the gene; the gene carries a `host_source` all the same, which is why `host_source` alone is not the test; the batch has only conflict genes with an intact alignment, as the rule of the conflict implies, so none is flagged in practice), `host_model_defect` (a curation record of a host model that failed the gate; the step never gives it to a kept gene), `single_source` and `supported_rescue` (the rescue; no host model involved), `homology_projected` (a related species' protein, not the host genome) and `family_domain_choice` with no `host_source`. The set is `weak_gene_model.HOST_SUPPORTED_CURATIONS`, and a test keeps it equal to the host kinds `genes_per_tool` counts as a host model.
- *Not `single_source`.* The rescue's flag (T559: no other predictor's model overlaps) is another word with another meaning; a gene may carry both (2,276 genes of the batch carry `single_source`; 2,014 of them have no intact alignment and no host model and so carry both flags).

**Where it travels.** `step.predicted_gene` stamps it on `PredictedGene.flags` and writes `metadata.weak_gene_model`; the dataset's `gene_flags` counts it; a report written before it has it derived by `flags_of_gene` from the same facts. The consolidation puts Gene Prediction's flags on **every gene of a Gene Prediction input**, in a BGC or in `genes_outside_bgcs` (`GeneFeature.gene_prediction_flags`; `[]` recorded none, `null` not recorded, key left out of a dump when `null` so a genome input keeps its bytes; `etl.attach_gene_prediction_flags`). That field is what T287's annotator reads: `load_scope` carries it as `GeneInScope.gene_prediction_flags` and BGC Annotate counts the flagged genes in `metadata.scope.genes_weak_gene_model`; the merged report and the web read the same field. Final output: `genes.tsv` `weak_gene_model` (`yes` / `no` / empty) after `flags`, and `genes_weak_gene_model` in `genome_summary.tsv` and `starship_summary.tsv` (distinct genes; empty when no gene records its flags; `README.txt` says what they are). Web: a "Gene model" line (value "Weak") in a gene's evidence drawer (`geneModelFlag` of `utils/sequenceGenes.ts`, the one reader; `<RuleLink id="GP-18" />`; nothing drawn when there is no flag; no sentence), and the Gene Prediction page's flag counts word it.

**Live check (read-only, kept batch `~/funsuite-batch/starbase-curated-ebc-v0.2/results`, 368 trees, 25,294 kept genes; the code of this branch, `tests/benchmark/weak_gene_model_batch.py`, Gene Prediction report read through `ResultsLayout.locate`; nothing written into the batch).** **6,723 genes flagged (26.6 %)**, against 6,758 for the first build (the 35 genes that a host model also backed: 13 `host_confirmed`, 20 `host_recovered`, 2 `host_corrected`, all with one predictor and no intact alignment) and against 7,155 for T287's working definition (`weak`: alignment count 0 or not recorded, predictors agreeing 0 or 1, `~/funsuite-batch/a11-study/scripts/p2_census.py`; the same reports give the study table's own weak set exactly, `phase0/genes.tsv`: 7,155). 366 Starships have at least one flagged gene (the two without are SSB000129.1 and SSB000289.1, of 3 and 6 genes); per Starship min 0, median 9, max 215 (SSB0005306.1, of 390). The 432 genes the study counts and the flag does not: 256 genes no predictor proposed (196 `host_recovered`, 60 `host_corrected`), 35 genes with one predictor that a host model backs (above) and 141 `family_domain_choice` genes whose alignment count is not recorded (75 with 0 predictors, 66 with 1). Over the 20,847 `unknown` + `unknown_conserved` genes of the study: `weak` 6,644 (the 31.9 % of the study report), flagged 6,365. The per-Starship counts are in the scratchpad file `weak_gene_model_per_starship.tsv` (`/private/tmp/claude-501/-Users-alexandre-Documents-work-dev-FunSuite-BGC-NP/3c5b1514-a75d-46c4-9a15-283338d924d2/scratchpad/t783-work/weak_gene_model_per_starship.tsv`: sample, genes kept, genes flagged, share, study `weak`); regenerate it with `PYTHONPATH=src python tests/benchmark/weak_gene_model_batch.py ~/funsuite-batch/starbase-curated-ebc-v0.2/results --tsv OUT`. On two real kept trees the chain was also replayed in memory with the first build (their merged reports loaded into the model, flags attached from their Gene Prediction reports, `gene_rows` and the count read): SSB000003.1 5 of 26 genes, SSB000129.1 0 of 3 (no host-backed gene in either).

**Tests** (real cut-down records where they exist): `tests/test_weak_gene_model.py` (the rule over a table of supports and of every `curation` value; the 80 kept genes of the real SSB000429.1 report, 22 flagged against a plain counter; nine real genes of the kept batch for each host curation, `tests/fixtures/gene_prediction/real/host_curation_genes.json`, with the two shapes the batch does not hold, a conflict gene with no alignment and a family choice with a `host_source`, derived from them and said so; `finish_step` with each curation; the consolidation, BGC Annotate's scope, the server's merge with a same-sample control that shows no role, level, class, product or flag of BGC Annotate moves; the final output; the batch script; 11 mutants of the rule and of the host set), `web/src/tests/geneModelFlag.test.mjs` (the reader and the drawer rendered from the real SSB000756.1 dataset with the flag derived onto it), the T783 block of `frontendGuidelines.test.mjs` (16 mutants), `dataIngestion.test.mjs` (`GeneFeature` in models, types and dictionary), `genePrediction.test.mjs` (the flag words equal Python's). The web golden `genePrediction.report.json` / `.summary.json` moved with the policy version (1.20.0 to 1.21.0) and nothing else.

**Gates.** `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q`, the whole unit tier once at the end: 13,971 passed, 2 failed (16 min, other agents running): the two Ctrl-C tests of `tests/test_starbase_batch.py` (signal timing under load, the same two the first build's run failed; the whole file passes alone, 43 passed, and no file they read changed); `npm --prefix web ci && npm --prefix web test` 3,619 passed, 18 skipped, 0 failed; `npm --prefix web run build` ok. No workflow file changed, so snakefmt and `snakemake -n` were not run.

**Not verified.** The web drawer was rendered server-side from a real dataset but not in a browser; no fresh Gene Prediction run was made (the flag in a fresh report is tested through `finish_step`, and on the batch through the derivation, because the kept reports predate the flag: none of the 368 stores it); a `family_domain_choice` gene with a `host_source` and a `host_model_conflict` gene with no alignment do not occur in the batch, so those two cases are tested on derived records only; nothing was run under Snakemake or the web job (no workflow file changed).

**Noticed, not done.** The flag is not in Gene Prediction's GenBank / GFF3 or in the final GenBank / GFF3 (the decision names `genes.tsv` and the summaries).
