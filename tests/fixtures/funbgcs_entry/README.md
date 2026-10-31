# Real FunBGCs hits and curated entries of Af293 chromosome 6 (T598)

Genuine data, trimmed. It exists so that the BGC-level similarity to the FunBGCs entries (`bgc_annotate/funbgcs_entry_similarity.py`, spec
`docs/bgc_annotate.md` §17 item 16) is tested against what DIAMOND answers for real BGC proteins and what the curated FunBGCs table of
`funsuite setup --tools curated_bgc` (T596) holds for the entries they hit, and the card's acceptance numbers are checked on real data.

## Provenance

| item | value |
| --- | --- |
| run | a BGC Annotate run of *A. fumigatus* Af293 chromosome 6 (RefSeq `NC_007199.1`, `GCF_000002655.1`), 2026-10-29; ten BGCs (the T443 split on: BGC_007a gliotoxin, BGC_007b its terpene part) |
| DIAMOND | 2.2.8, `blastp --ultra-sensitive --evalue 1e-5 --max-target-seqs 25 --max-hsps 1 --query-cover 50 --subject-cover 50` against FunBGCs release `2026-10-02+654b43f` (6,425 proteins), the kept table `bgc_annotate/raw/reference_homology/<chunk>/diamond_funbgcs.tsv`, unchanged |
| curated table | `funsuite setup --tools curated_bgc` builder version 2 (T596, T597): 872 FBGC entries; the records of the 76 entries below, as the table has them (positions, strand, symbols, NCBI protein ids) |
| built by | `python tests/fixtures/funbgcs_entry/build_fixture.py <results>/NC_007199.1 <curated_bgc root> tests/fixtures/funbgcs_entry` (with the funsuite package importable); the same inputs give the same bytes |

## What was kept

- `nc_007199_1_inputs.json`: for each of the ten BGCs its genes (locus tags in the BGC's order, coordinates and strand as the consolidated report records them, the core genes and the
  genes of the core extent) and FunBGCeX's own "Similar BGC" call as the report records it; and, for each gene, DIAMOND's FunBGCs hits (the `PROT` id, identity, query and target
  coverage, bit score) **to the kept entries**.
- `funbgcs_clusters.jsonl`: the 76 entries two or more genes of one BGC hit at identity 0.30 and query coverage 0.25 (the default rule's numbers): the only entries that can be a row. An
  entry hit by one gene is left out, so the totals of the whole run (363 entries below the floor, 22 hits to `FPROT` entries) are not reproduced here; the rows are all there (the entries of a row have two or more matched genes).
  The exon lists, the GenBank translation's key and product, the translation check and the gene length are dropped from each gene (nothing here reads them).
- `build_web_records.py` makes `web/src/tests/funbgcsAnalogue.records.json`: the BGC Annotate summaries (`mibig_analogue`) of four BGCs of the same run re-derived on the T598 branch, which
  the web reader's tests (`mibigAnalogue.test.mjs`) read.

The acceptance of card T598 on this data: BGC_007b's best FunBGCs row is FBGC00426 (sesterfisheric acid, 2 of 2, mean identity 0.81), not the gliotoxin entry FunBGCeX called; BGC_005 has no
eligible row; FBGC00189 (7/7), FBGC00058 (12/12), FBGC00343 (5/5) and FBGC00001 (9/9) are the best row of their BGC, eligible and collinear.
