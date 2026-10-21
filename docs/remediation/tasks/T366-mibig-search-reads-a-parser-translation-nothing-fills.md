# T366 · The MIBiG search's last protein source reads a parser translation that nothing fills (`gene_annotations`)

**Status:** todo

**Feature:** BGC Mining / consolidation search (cleanup noticed by T356)

BGC Mining / MIBiG KnownClusterBlast search · effort S · depends on: T356 (the twin in Chemical Structure) · spec: decision 34

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the files listed under **Files**.

## Why this card exists (noted by T356, 2026-10-21, base `origin/t355-ripp-hunter-says-why-it-did-not-run` cb194fa)

`mibig_blast.collect_bgc_cds_proteins` (`src/funsuite_bgc_np/mibig_blast.py`) takes a candidate BGC's query proteins from
three sources in turn: the region's own GenBank file, else the CDS of the assembly that overlap the span, else
(step 3, "Fallback to gene annotations if translations were parsed") `RawBGC.gene_annotations[<locus>]["translation"]`.
No parser writes that key: `RawBGC.gene_annotations` (`consolidation/parsers/base.py`) is filled by two parsers only,
`parsers/antismash.py` (`_collect_region_genes`) and `parsers/corefinder.py`, and each writes `is_core`, `is_tailoring` and
`function`, nothing else (checked by T356 with a search of every writer in `src/` and `workflow/`). So in a real run step 3
never yields a protein: when the first two sources give nothing, every locus of an antiSMASH or CoreFinder BGC's
`gene_annotations` is counted in `dropped_no_translation` and listed in `untranslatable_cds` with the reason
`no translation in the parser's gene annotation`, and `protein_source` can never be `gene_annotations`. Only the unit tests
fill the key by hand (`tests/test_mibig_blast.py`: the `RawBGC(gene_annotations={"GENE_001": {"translation": ...}})`
of the search test and of `TestQueryProteinCounts.test_dropped_proteins_are_counted_by_reason`). It is the same pattern
T356 removed from MASPR's protein lookup (`StachelhausNnRunner._extract_gene_translation`).

## Task card

Files: `src/funsuite_bgc_np/mibig_blast.py` (`collect_bgc_cds_proteins` step 3, `ExtractedProteins.source`,
`_PROTEIN_SOURCE_LABELS`), `tests/test_mibig_blast.py` (the tests that set `gene_annotations[...]["translation"]`),
`docs/bgc_mining.md` (the `per_bgc` table's `protein_source` values and the "Query proteins are ..." paragraph),
`docs/data_dictionary.md` if it lists `protein_source`.

Do:
1. Verify the claim again on the current base (every writer of `gene_annotations`, every reader of `"translation"`);
   if a producer now writes the key, stop and report instead.
2. Remove step 3 and the `gene_annotations` source value (or, if the user prefers to keep the value for older
   `mibig_blast` manifests, say so in the docs); a BGC with neither a region GenBank nor overlapping assembly CDS has no
   query proteins (`no_query_proteins`), as it effectively has today.
3. Rewrite the two tests to give the proteins the way a real run does (a region GenBank or an assembly record with CDS
   translations), keeping every assertion about the drop counts and the `untranslatable` list.
4. A/B on the demo NC_007199.1 consolidation search: the MIBiG hits and the manifest's `per_bgc` rows must be identical,
   since the removed source never produced a protein.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_mibig_blast.py && ruff check src workflow tests
```

Done when: no code reads `RawBGC.gene_annotations[...]["translation"]` and the MIBiG search tests feed proteins the way
the pipeline does.

## Outcome

(empty until the card is run)
