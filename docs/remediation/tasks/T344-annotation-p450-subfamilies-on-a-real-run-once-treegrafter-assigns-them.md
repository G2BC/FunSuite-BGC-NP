# T344 · Annotation: P450 subfamilies on a real run once TreeGrafter assigns them

**Status:** todo

**Decision made (2026-10-21, decision 42):** T343 is decided, option B (upstream's fixed `treegrafter.py` installed at setup); this card still waits for T343 to be carried out.

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T343 (its decision carried out: an InterProScan release with the TreeGrafter fix
re-pinned, or upstream's fixed script installed at setup), T278 (stacked below) · decisions 32, 38, 41

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §12.5 (*panther_subfamilies*)
and §22 (the P450 annotator), and `docs/bgc_mining.md` §2.1.2 (*PANTHER subfamilies*).

## Why this card exists

T278 built the P450 annotator `p450`. Its `cyp_clade` rows carry each P450's PANTHER match as InterProScan wrote it: the
subfamily (`model-ac` `PTHR<n>:SF<n>` of the match's own family, with `graftPoint` and `ancestralNode`) when TreeGrafter
assigned one, else the family, saying why (`subfamily_reason`); a subfamily is never inferred from a family. InterProScan
6.0.3.0 assigns no subfamily on any host (card T326: upstream's `bin/treegrafter.py`), so on Af293 chromosome 6 all six P450
rows are families (`none_placed`). The subfamily path is written and tested (on the PANTHER matches of T326's real run with
upstream's fixed script: `PTHR24287:SF5`, `PTHR46206:SF10`, `PTHR24305:SF162`, `PTHR46206:SF6`, fixture
`tests/fixtures/annotation/p450/panther_treegrafter_fixed.json`), but no product run has given one yet. Nothing in the code
waits for this card; it measures what changes once T343 is carried out.

## Task

1. Check T343 is in the stack below and that `funsuite setup --check-only` reports InterProScan ready with no TreeGrafter
   note (`interproscan.TREEGRAFTER_DEFECT_SHA256` no longer matches the installed script).
2. Run `funsuite bgc-annotate` with the default annotators on a copy of a tree of NC_007199.1 whose other annotators are
   cached (InterProScan runs again on the 177 BGC proteins: the new release or script changes `interproscan_ingest`'s cache
   key; about 59 min of tasks on the author's host). Record `metadata.annotator_summaries.interproscan_ingest.panther_subfamilies`
   (status `assigned`), and `p450`'s `panther` summary: the subfamily of each of the six P450s, `rows_by_rank`, and the
   `cyp_clade` rows against T326's four placements.
3. Note any P450 TreeGrafter still does not place (a family row with `subfamily_reason` "placed at a node with no subfamily"
   or "did not place"), and whether PANTHER's subfamily GO terms (`go_term` rows of `interproscan_ingest`, `db_name` `PANTHER`)
   appear for them.
4. Update `docs/bgc_annotate.md` §22.2 and §22.11 (the measured subfamilies), and §9's P450 row.

## Files

`docs/bgc_annotate.md` (and, only if a subfamily shows a case the rows do not handle, `src/funsuite_bgc_np/bgc_annotate/p450.py`
and `tests/test_annotation_p450.py`).

## Verify

```bash
python -m pytest tests/test_annotation_p450.py -q -m "not integration"
funsuite setup --check-only --tools interproscan,mmseqs2
funsuite bgc-annotate <copy of results/NC_007199.1> --cpus 10
```

## Outcome

(empty until the card is run)
