# T783 · Gene Prediction: genes whose every model is weak and that occur on one Starship only

**Status:** done (branch t783-flag-single-source-gene-models; option A built: `single_source_model`, GP-18, policy 1.21.0; verified by the unit tier, `npm --prefix web test` and a read-only replay on the kept 368-Starship batch: 6,758 of 25,294 kept genes flagged; not verified in a browser or by a fresh Gene Prediction run, see Outcome)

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

Built as decided (option A, 2026-11-12): Gene Prediction flags, the consolidation carries, BGC Annotate and the final output count, the web names; nothing is removed, no role, level, class or name changes, and "occurs on one Starship only" stays a batch-level number.

**The flag and its definition.** `single_source_model` (`src/funsuite_bgc_np/single_source_model.py`, `funsuite-heuristic:single-source-gene-model`, rule version 1, Gene Prediction policy 1.21.0, rule GP-18): `support.protein_alignments_intact == 0` and `support.predictors_agreeing == 1`, **both recorded**. It is those two counts read together by one function; it is no new measurement. Three choices, each stated in `docs/gene_prediction.md` §4.11:
- *A `null` count is not assessed, not a zero* (the protein aligner did not answer; a single-predictor strategy; the 141 genes a family-domain choice put in place in a report written before policy 1.20.0): no flag.
- *Exactly one predictor, not "at most one".* A gene with `predictors_agreeing` 0 was proposed by no predictor: it is a host-genome model (`host_recovered`, `host_corrected`) or a projection, whose source is `curation` / `host_source` / `projected_from`. It is not a single-predictor model and carries no flag (256 genes of the batch have no predictor and no alignment, all host models). The flag does not read `curation`: 35 flagged genes also carry a host curation (`host_confirmed` 13, `host_corrected` 2, `host_recovered` 20), which sits beside the flag in the record.
- *Not `single_source`.* The rescue's flag (T559: no other predictor's model overlaps) is another word with another meaning; a gene may carry both (2,276 genes of the batch carry `single_source`; 2,014 of them have no intact alignment and so carry both flags, 262 have one and carry only the rescue's).

**Where it travels.** `step.predicted_gene` stamps it on `PredictedGene.flags` and writes `metadata.single_source_model`; the dataset's `gene_flags` counts it; a report written before it has it derived by `flags_of_gene` from the same two counts. The consolidation puts Gene Prediction's flags on **every gene of a Gene Prediction input**, in a BGC or in `genes_outside_bgcs` (`GeneFeature.gene_prediction_flags`; `[]` recorded none, `null` not recorded, key left out of a dump when `null` so a genome input keeps its bytes; `etl.attach_gene_prediction_flags`). That field is what T287's annotator reads: `load_scope` carries it as `GeneInScope.gene_prediction_flags` and BGC Annotate counts the flagged genes in `metadata.scope.genes_single_source_model`; the merged report and the web read the same field. Final output: `genes.tsv` `single_source_model` (`yes` / `no` / empty) after `flags`, and `genes_single_source_model` in `genome_summary.tsv` and `starship_summary.tsv` (distinct genes; empty when no gene records its flags; `README.txt` says what they are). Web: a "Gene model" line in a gene's evidence drawer (`geneModelFlag` of `utils/sequenceGenes.ts`, the one reader; `<RuleLink id="GP-18" />`; nothing drawn when there is no flag; no sentence), and the Gene Prediction page's flag counts word it.

**Live check (read-only, kept batch `~/funsuite-batch/starbase-curated-ebc-v0.2/results`, 368 trees, 25,294 kept genes; the code of this branch, `tests/benchmark/single_source_model_batch.py`, Gene Prediction report read through `ResultsLayout.locate`; nothing written into the batch).** 6,758 genes flagged (26.7 %): 366 Starships have at least one (the two without are SSB000129.1 and SSB000289.1, of 3 and 6 genes), per Starship min 0, median 9, max 215 (SSB0005306.1, 215 of 390). Against T287's working definition (`weak`: alignment count 0 or not recorded, predictors agreeing 0 or 1, `~/funsuite-batch/a11-study/scripts/p2_census.py`): the same reports give 7,155, which is the study table's own weak set exactly (`phase0/genes.tsv`: 7,155, recomputed equal). The 397 genes the study counts and the flag does not: 196 `host_recovered` and 60 `host_corrected` genes with no predictor and no alignment (host-genome models), and 141 `family_domain_choice` genes whose alignment count is not recorded (75 with 0 predictors, 66 with 1). Over the 20,847 `unknown` + `unknown_conserved` genes of the study: `weak` 6,644 (the 31.9 % of the study report), flagged 6,399. The per-Starship counts are in the scratchpad file `single_source_model_per_starship.tsv` (`/private/tmp/claude-501/-Users-alexandre-Documents-work-dev-FunSuite-BGC-NP/3c5b1514-a75d-46c4-9a15-283338d924d2/scratchpad/t783-work/single_source_model_per_starship.tsv`: sample, genes kept, genes flagged, share, study `weak`); regenerate it with `PYTHONPATH=src python tests/benchmark/single_source_model_batch.py ~/funsuite-batch/starbase-curated-ebc-v0.2/results --tsv OUT`. On two real kept trees the chain was also replayed in memory (their merged reports loaded into the new model, flags attached from their Gene Prediction reports, `gene_rows` and the count read): SSB000003.1 5 of 26 genes flagged, equal to the table; SSB000129.1 0 of 3.

**Tests** (real cut-down records where they exist): `tests/test_single_source_model.py` (39: the rule over a table; the 80 kept genes of the real SSB000429.1 report, 22 flagged against a plain counter, the rescue's `single_source` genes told apart, the 16 projected genes and the one gene with no alignment count unflagged; `finish_step`; the consolidation, BGC Annotate's scope, the server's merge with a same-sample control that shows no role, level, class, product or flag of BGC Annotate moves; the final output; the batch script; five mutants of the rule), `web/src/tests/geneModelFlag.test.mjs` (the reader and the drawer rendered from the real SSB000756.1 dataset with the flag derived onto it), the T783 block of `frontendGuidelines.test.mjs` (16 mutants), `dataIngestion.test.mjs` (`GeneFeature` in models, types and dictionary), `genePrediction.test.mjs` (the flag words equal Python's). The web golden `genePrediction.report.json` / `.summary.json` moved with the policy version (1.20.0 to 1.21.0) and nothing else.

**Gates.** `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q`: 13,941 passed, 3 failed in the one whole run (16 min, other agents running): `test_the_starship_summary_carries_the_flag_first_among_the_new_columns` (the new summary column sat between the coverage and the detection columns that test reads as one run: moved in front of the coverage columns, passes) and two Ctrl-C tests of `tests/test_starbase_batch.py` (signal timing under load; they pass alone, on this branch, and no file they read changed); `npm --prefix web test` 3,619 passed, 18 skipped, 0 failed; `npm --prefix web run build` ok. No workflow file changed, so snakefmt and `snakemake -n` were not run.

**Not verified.** The web drawer was rendered server-side from a real dataset but not in a browser; no fresh Gene Prediction run was made (the flag in a fresh report is tested through `finish_step`, and on the batch through the derivation, because the kept reports predate the flag: none of the 368 stores it); nothing was run under Snakemake or the web job (no workflow file changed).

**Noticed, not done.** (1) The name: `single_source_model` is close to the rescue's `single_source` and the two are easy to confuse; a clearer word (for example `unsupported_single_predictor`, or the study's `weak_model`) is a rename of one constant, the models' Literal, the TS type, the dictionary and the tests, if the user prefers it. (2) The 35 flagged genes that a host model also confirms or put in place could be left unflagged by one more condition on `curation`; they are 0.1 % of the batch and the rule was kept to the two counts the decision names. (3) The flag is not in Gene Prediction's GenBank / GFF3 or in the final GenBank / GFF3 (the decision names `genes.tsv` and the summaries).
