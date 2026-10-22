# T400 · Annotation: P14 counts a GO term that InterPro and PANTHER both give a gene twice

**Status:** todo

**Feature:** BGC Annotate (Step 2): reconciliation

BGC Annotate (Step 2) · effort S · depends on: T344 (found it; stacked on `main` with T343) · decisions 38, 41

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §6.2 (*P14*), §7 (declared
overlaps), §12 item 3 (`go_term` rows) and §22.11 (the measurement), and `src/funsuite_bgc_np/bgc_annotate/reconcile.py`
(`support_items`) with `resources/annotation_policies.yaml` (`P14`).

## Why this card exists

Since card T343 InterProScan's TreeGrafter assigns PANTHER subfamilies, and with them PANTHER's own GO terms
(`goXRefs` on the match): `interproscan_ingest` writes them as `go_term` rows of `db_name` `PANTHER` beside the `go_term` rows
of `db_name` `InterPro` (the InterPro2GO terms of the match's InterPro entry), "one per GO term and source". Card T344
measured it on Af293 chromosome 6's 177 BGC proteins (`docs/bgc_annotate.md` §22.11): 223 PANTHER `go_term` rows (157 distinct
terms) on 73 genes, none on a P450, and for **60 (gene, GO term) pairs on 42 genes the term is also an InterPro row of the
same gene**.

P14 (`support_items`, `reconcile.py`) counts "a fact two sources report" once, and for a GO term it unions rows of the same
`feature_id` **only when their annotators differ** (`a.annotator != group[0].annotator`, written for antiSMASH's `antismash_go`
against `interproscan_ingest`'s `go_term`). Both rows here are `interproscan_ingest`'s, so the same term is two support items.
Only text changes: no role, level, class, flag or conflict of any of the 177 genes moved between T344's control and fixed
runs, and no rule reads the count (it is in the gene's `summary`: "21 support item(s) in 25 informative row(s)" became "23
support item(s) in 28" for one gene, and the summaries of 73 genes changed that way). P14 says "never counted twice for a
level or a role", and the count is shown to the reader as the number of independent facts.

## Decision (small, the user's if wanted)

- **A (recommended).** Merge the same GO term from two **sources** (`db_name`), whether or not the annotators differ: a PANTHER
  GO row and an InterPro GO row of the same gene and term are one support item listing both. Cost: the summary text of the 42
  genes changes back (21 to 22 items instead of 23, say), a unit test, §6.2 and §22.11 worded.
- **B.** Leave it: PANTHER's term comes from phylogenetic annotation of the subfamily's tree node, InterPro's from a curated
  entry-to-GO mapping, two lines of evidence that happen to agree; the count then means "rows", which `support item(s) in N
  informative row(s)` already says.

## Task (after the decision)

1. A: in `support_items`, key the GO group by `(feature_id)` and union rows whose `db_name` (source) differs as well as those whose annotator differs; leave the CAZy
   and accession groups as they are; extend the P14 unit test in `tests/test_annotation_reconcile.py` with a PANTHER row and an InterPro
   row of one term on one gene (one item) and a PANTHER row alone (one item).
2. Measure on T344's tree (`$SCRATCH/T344/trees/fixed`, or a re-made one): the 42 genes' counts, and that every other field of
   every gene record is unchanged.
3. Update `docs/bgc_annotate.md` §6.2 (P14) and §22.11.

## Files

`src/funsuite_bgc_np/bgc_annotate/reconcile.py`, `src/funsuite_bgc_np/resources/annotation_policies.yaml` (only if the rule needs a
key), `tests/test_annotation_reconcile.py`, `docs/bgc_annotate.md`.

## Outcome

(empty until the card is run)
