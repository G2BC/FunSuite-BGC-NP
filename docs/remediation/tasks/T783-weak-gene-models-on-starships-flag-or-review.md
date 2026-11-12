# T783 · Gene Prediction: genes whose every model is weak and that occur on one Starship only

**Status:** todo (decided by the user on 2026-11-12: option A, flag and count, drop nothing; ready to build as "Task card (option A)" below)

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

(empty until the card is run)
