# TE signature rows (T776)

`rows.json`: the real BGC Annotate evidence rows of eleven genes of the kept workstation Starship batch (368 curated Starbase Starships,
`results/<sample>/d_step2_bgc_annotate/evidence/*.tsv`), cut down to what decides each case of
`tests/test_annotation_reconcile.py::TestTransposableElementSignatures`:

- every InterProScan `domain` row of the gene (all members: Pfam, PANTHER, NCBIFAM, PROSITE profiles, SMART, SUPERFAMILY, Gene3D, COILS ...);
- for four cases, the gene's rows of one more annotator: `transcription_factors` (the `tf_candidate` and `tf_dbd_family` rows), `merops` (the A11
  peptidase row) and `context_ingest` (the Starship captain row).

Each row is the line of the kept table, unchanged (the cells `AnnotationEvidence.from_tsv_values` reads). `kept` is what the batch recorded for the
gene before the card (`bgc_annotate.json`); the test checks that the class map as it was before the card gives it back from the cut-down rows.
The cases: PF14214 and PF30863 (Pfam additions), IPR047655 (an InterPro entry matched by NCBIFAM), IPR001584 reached through a PROSITE profile
only, the CENP-B family IPR050863 alone and beside a TF call, a BED zinc finger with the hAT dimerisation region and the ZBED1 RNase-like domains,
a Pol polyprotein beta-barrel domain on a MEROPS A11 gene, a Starship captain that carries the CENP-B family, and two ambiguous signatures alone
(a chromo domain, a BRCT domain).

`build_rows.py` rebuilds `rows.json` from the batch (read-only):
`python tests/fixtures/annotation/te_signatures/build_rows.py ~/funsuite-batch/starbase-curated-ebc-v0.2/results`.
