# T400 · Annotation: P14 counts a GO term that InterPro and PANTHER both give a gene twice

**Status:** done (t400-p14-one-go-term-one-support-item, the commit that carries this line; unit tests, ruff, and the reconciliation re-run from the cache on two clones of T344's real-PANTHER tree, base against branch; not run: a full InterProScan run, `funsuite bgc-annotate` through the web or Snakemake, which this change does not reach)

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

## Decided (the user, 2026-10-22, decision 47)

**Option A, the recommendation, widened by one word:** one GO term on one gene is one P14 support item, **whichever source
gave it** (InterPro's curated InterPro2GO mapping and PANTHER's tree-node terms, both `interproscan_ingest`'s; eggNOG-mapper's
and antiSMASH's Pfam-to-GO as before). The evidence rows are unchanged (both rows stay, each with its source and `db_name`).
Policies `1.4.0` to `1.4.1` (the number used here: card T399, PR #297, moves the same file to `1.5.0`; the `version:` line and its
comment will need reconciling at merge time, the P14 text and the code are on different lines from P8's).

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

**Change.** `support_items` (`reconcile.py`) unions every row of one GO term (`go_term`, `antismash_go`) on the gene, with no
condition on the annotator or the source; the `P14` rule text of `annotation_policies.yaml` says so and the file's version is
`1.4.1` (so `metadata.reconciliation.version` and the policies record of the report move). The CAZy and accession groups are
untouched. Why no `db_name` key: each producer writes one row per gene and term (`interproscan_ingest` one per term and
source, eggNOG-mapper one per term, antiSMASH one per term and gene), so "rows of one term on one gene" already is "rows of
different sources", and the user's wording is "whichever source".

**A defect of the old rule found on the way.** It joined each row to the FIRST row of the term only when the annotator
differed from that row's, so the result depended on the order of the rows: with eggNOG-mapper's or antiSMASH's row first, both
InterProScan rows joined it (one item); with an InterProScan row first, the other one stayed apart (two items). Read from the
rows the rule was given (a wrapper that logs them, scratch), the 60 pairs of T344 split exactly: **39 on 32 genes were counted
twice, 21 on 18 genes had been merged by accident of the order** (10 genes had every pair merged, so they did not change at all;
8 genes have both kinds). The new rule is order-independent.

**Measured** (reconciliation re-run from the cache, `funsuite bgc-annotate` of the worktree's code on an APFS clone of
`$SCRATCH/T344/trees/fixed`, the real PANTHER rows spliced into the kept InterProScan chunk, no network; the base is T344's tip
`fee92fb3` in a detached worktree; 9 s and 6 s, 0.39 GB; recipe `$SCRATCH/T400/live.sh <label> <src dir> <tree to clone> --cpus 4`,
which prints the code path it ran, and `$SCRATCH/T400/scripts/{analyse,trace_check,strict}.py` + `T344/scripts/compare.py`):

- The base reproduces the tree it started from: genes, BGC records and `metadata.reconciliation` equal to T344's `fixed`.
- 223 PANTHER `go_term` rows on 73 genes; 60 (gene, term) pairs on 42 genes given by both InterPro and PANTHER (T344's numbers).
- **32 genes change, by 39 support items in all** (26 lose 1, 5 lose 2, 1 loses 3). Examples: AFUA_6G12020 (3 pairs)
  "20 support item(s) in 24 informative row(s)" to "17 in 24"; AFUA_6G03490 "181 in 184" to "180 in 184"; AFUA_6G08420 and
  AFUA_6G09770 lose 2. No gene without a pair changes. The 10 genes with a pair and no change (AFUA_6G00260, 03510, 03540, 07240,
  08470, 08580, 08600, 09600, 11920, 12130) are the ones whose pairs the old rule had already merged.
- **Nothing but the number inside the `summary` of those 32 genes changes**: every other field of the 177 gene records is equal
  (role, level, protein class, subclass, reaction class, integrity, localization, flags, conflicts, tools run, evidence ids,
  method), the informative-row counts are equal, no BGC record differs, every `evidence/` and `tables/` file is byte-identical
  (29 files, 21 identical and the 8 that differ are the exports), and `metadata.reconciliation` differs only in `version` and in
  the policies file's `version` and `sha256` (1.4.0 to 1.4.1). Exports: the gene table and the GFF3 differ on 32 lines each, six
  GenBank files on the qualifiers of the same 32 genes (parsed with Biopython and compared after unwrapping: only the number).
- **No role or level reads the count**, said after measuring and after reading the code: `ProteinCall.support_items` is set in
  `call_protein` and read in one place, the summary sentence (`_summary_text`); no web file, test oracle or other module reads
  it, and the measurement above shows no gene's role, level, class or flag moved.

**Tests** (`tests/test_annotation_reconcile.py`, `TestP14Overlaps`): an InterPro row and a PANTHER row of one term on one gene
are one item (their evidence ids differ: the id hashes `db_version`, not `db_name`, so the helper gives each source its release);
a PANTHER row alone is one; another term is another item; InterPro + PANTHER + eggNOG-mapper + antiSMASH of one term are one in
either order (the old rule counted two for the first order); and a gene with both sources of two terms keeps its role, level,
class, integrity, flags, conflicts, tools and evidence ids while its summary count is the number of terms. Both new tests fail
with the old condition restored (checked), and the 160 others still pass.

**Docs.** `docs/bgc_annotate.md` §6.2 (P14), §7 (the GO row of the declared overlaps), §12 item 3 (the `go_term` row) and §22.11
(the measurement). `docs/remediation/README.md` and `docs/remediation/five_steps_and_bgc_annotate.md` are not touched.

**Unverified.** A full run with a new InterProScan chunk (the splice serves the one kept chunk, as in T344); the web and
Snakemake paths (they call the same `reconcile`); other genomes.
