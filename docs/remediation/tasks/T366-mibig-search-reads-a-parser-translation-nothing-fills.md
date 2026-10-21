# T366 · The MIBiG search's last protein source reads a parser translation that nothing fills (`gene_annotations`)

**Status:** done (t366-mibig-search-reads-no-unfilled-translation, this commit; the claim verified first (only the antiSMASH and CoreFinder parsers fill `RawBGC.gene_annotations`, with `is_core` / `is_tailoring` / `function` only, and the MIBiG search's step 3 was the one reader of a `translation` key there); step 3, the `gene_annotations` source value and `_PROTEIN_SOURCE_LABELS` removed; the MIBiG tests feed proteins through an assembly record or a region GenBank, with every drop-count and untranslatable assertion kept, plus one new test that fails on the base; 5049 unit tests pass, ruff 0; live A/B `funsuite mibig-blast` with real DIAMOND on copies of NC_007199.1 (130 proteins) and GCF_000585535.1 (861 proteins): query FASTA, summary TSV and JSON byte-identical base vs branch; not run: `funsuite consolidate` and the Snakemake rule (same function, same candidates), and no real tree reaches the one case whose summary changes)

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

Run on 2026-10-21, branch `t366-mibig-search-reads-no-unfilled-translation`, base `origin/t356-maspr-reads-the-harvested-protein-only` (`ee2bdd4`).

**Claim verified first, on the base.** `RawBGC` is built only by the parsers (no `RawBGC(` outside `consolidation/parsers/`, no
`model_validate` / `**dict` load of one in `src/` or `workflow/`). Two of them fill `gene_annotations`: `parsers/antismash.py`
(`_collect_region_genes`, a CDS with a `gene_kind`) and `parsers/corefinder.py` (both readers), and each writes exactly
`is_core`, `is_tailoring`, `function`. Nothing else writes the field (the ETL, the server and `workflow/` do not name it;
`merger.py` only reads the three role keys). The only reader of a `translation` key there was `mibig_blast.py`'s step 3.
CoreFinder's records are not even candidates since T108 (`extract_corefinder_annotations`), so in a real run the field holds
antiSMASH gene roles, and step 3 never gave a protein. What it did do, when the region GenBank and the assembly both gave
nothing, was count every antiSMASH gene with a `gene_kind` in `dropped_no_translation` and list it in `untranslatable_cds`
with the reason `no translation in the parser's gene annotation` (and when the assembly's CDS of the span were all
untranslatable, the same loci a second time). No producer writes the key, so nothing was stopped.

**Changed.**
- `src/funsuite_bgc_np/mibig_blast.py`: step 3 of `collect_bgc_cds_proteins` removed (the proteins come from the region
  GenBank, else the assembly CDS in the span, else none: `no_query_proteins`); `ExtractedProteins.source` is `region_gbk`,
  `assembly` or `None`; `_PROTEIN_SOURCE_LABELS` removed (the warning about an unusable region GenBank names the assembly
  or says nothing else gave a protein, the same two sentences as before). Docstrings say why `gene_annotations` is no source.
- `tests/test_mibig_blast.py`: no test sets `gene_annotations[...]["translation"]` any more. The proteins come the way a real
  run gives them: `_assembly` / `_assembly_of` (a scaffold record whose CDS carry `/translation`, the source of every BGC but
  antiSMASH's) and `_region_genbank` (a region GenBank, antiSMASH's source). Rewritten: the two tests the card named
  (`test_annotate_raw_bgcs_with_mibig`, `test_dropped_proteins_are_counted_by_reason`) and the others that fed proteins the
  same way: `test_annotate_forwards_evalue_and_threads` (a region GenBank), the five cases of
  `test_an_unreadable_region_genbank_is_reported_and_replaced_not_mixed` (the replacement is now the assembly) and the
  `TestSearchDiagnostics` helper `_diagnosed_bgc` with its eight users (the FunBGCeX CSV of the T134 test now spans 1..180
  so its two genes lie in it). Every drop count and `untranslatable` assertion is kept; the untranslatable reasons are now the
  assembly's real ones (`no /translation and its nucleotides have a stop codon first`) and the replacement warning names the
  assembly. The gliotoxin test now pins `protein_source == "region_gbk"` (it allowed any of three). New:
  `test_the_parsers_gene_annotations_are_no_protein_source` (the real antiSMASH fixture region, its region GenBank gone, its
  `gene_annotations` holding only the three role keys plus a stray `translation`: no protein, no source, nothing counted as
  untranslatable). On the base code it is the one test of the file that fails (91 of 92 pass there, so the rewrites change no
  base behaviour).
- `docs/bgc_mining.md`: the `per_bgc` row's `protein_source` values (`region_gbk`, `assembly`, `null`) and the "Query
  proteins are ..." paragraph (two sources; why `gene_annotations` is none; what a pre-T366 summary can still hold).
  `docs/data_dictionary.md` does not list `protein_source`; the web reads none of it.

**Verified.**
- `python -m pytest -m "not integration" -q tests/test_mibig_blast.py`: 92 passed, 2 deselected. `ruff check src workflow
  tests`: 0. Full `python -m pytest -m "not integration" -q`: 5049 passed, 80 deselected, 568 subtests passed, 0 failed.
- Live A/B, real DIAMOND (`funsuite-mibig-blast` env) against KnownClusterBlast 4.0 of the main checkout's antiSMASH
  database root, `funsuite mibig-blast <sample> --cpus 2`, base code (`git archive` of `ee2bdd4`) against the branch, through a
  scratch driver that asserts which code ran and copies DIAMOND's temporary query FASTA, on scratch copies (read only) of
  two real trees: the demo NC_007199.1 (T269's five-step tree: 19 candidates, 15 searched, 4 skipped with antiSMASH's own hit,
  130 proteins, 8 ranked; 2 from region GenBanks, 13 from the assembly) and GCF_000585535.1 of the main checkout's
  `results/` (94 candidates, 88 searched, 6 skipped, 861 proteins, 11 ranked; 18 from region GenBanks, 70 from the assembly).
  On both, the query FASTA, the summary TSV and the summary JSON (hits, `search` record with `queries_sha256`, every `per_bgc`
  row) are byte-identical base vs branch; no BGC is `no_query_proteins` and no CDS is untranslatable on either, so step 3 was
  never reached. DIAMOND gave the same rows for the same input.

**Not verified.** `funsuite consolidate` and the Snakemake `mibig_blast` rule were not run (they call the same
`annotate_raw_bgcs_with_mibig` on the same candidates, T148); the one case whose summary changes (an antiSMASH region whose
GenBank cannot be read and whose span has no assembly CDS: its `per_bgc` row no longer lists its genes as untranslatable) has
no real tree and is covered by the new unit test only.
