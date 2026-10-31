# T601 · BGC Annotate: retrieve and store every curated fact of an S1–S3 match (compounds, biosynthesis modules, gene functions, evidence, references)

**Status:** done (branch t601-curated-match-facts, base t600-curated-match-decision; unit tier, web tests and build green; verified live on a copy of results/NC_007199.1 re-derived from cache, no tool run; not verified: whole-genome tree with the T443c split, web rendering (T606), Snakemake run beyond the dry run of T600)

**Feature:** BGC Annotate · `curated_match` record · data dictionary · curated pack 2026-10-30, lane Curated

Python · effort M · depends on: T600

## Why this card exists

The user's requirement: a reliable MIBiG or FunBGCs hit should retrieve and store all curated information, including compounds, biosynthesis modules, evidence and references. Today the report holds an accession, a compound string ("fumiquinazoline A/fumiquinazoline C/fumiquinazoline D"), a cluster type and a similarity. MIBiG holds the rest (T596). FunBGCs holds curated gene names for every gene and a primary reference.

## Task

1. `curated_match.compounds[]`: every compound of the label's source set (all congeners, no "major" one), with name, synonyms, InChIKey, SMILES, formula, mass, `structure_source`, `structure_conflict`, compound evidence methods (NMR, MS, X-ray…), database ids, curated bioactivities (name, observed, references), curated classes, and the sources that list it. S3 carries names and classes only.
2. `curated_match.biosynthesis`: MIBiG classes, modules (type, genes, A-domain substrates with SMILES and evidence, C-domain subtypes, modification domains), paths; each module gene mapped to the query locus through the match's pairs (`query_locus` or `unpaired`).
3. `curated_match.gene_functions[]`: per pair, MIBiG function and evidence (knock-out, activity assay…) or the FunBGCs curated protein name, with `scope: reference_gene` (the gene-level use is T605).
4. `curated_match.source_records[]`: database, accession, version or release, status, retirement reasons, organism, taxid, locus evidence methods, references (MIBiG DOIs and PubMed ids, FunBGCs PMID and DOI), URL.
5. Data dictionary, `docs/bgc_annotate.md` and the GFF3/TSV exports (one TSV row per BGC × compound).

## Acceptance

1. NC_007199.1 BGC_008 lists fumiquinazoline A, C and D with three MIBiG structures, the FmqA modules (anthranilic acid, tryptophan and alanine A domains with their evidence), and FBGC00343 with its DOI.
2. BGC_007a lists gliotoxin with BGC0003307's evidence ("gene expression correlated…", doi:10.1016/j.femsle.2005.05.046) and FunBGCs' primary reference (PMID 15979823).
3. An S4 match stores no compounds; an S3 match stores names and classes only.

Verify: unit tier; schema round-trip; older reports load unchanged.

## Outcome

Built on branch `t601-curated-match-facts` (base `t600-curated-match-decision`). Spec `docs/bgc_annotate.md` §31 item 7.

- **Models** (`consolidation/models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` §8.E10-E21 -> `dataIngestion.test.mjs`): `CuratedMatchCompound` gains every curated field (synonyms, SMILES, formula, mass, `structure_conflict`, `stereo_discrepancy`, `reason`, database ids, classes, bioactivities, structure evidence); new `CuratedMatchFacts` (`level` full or names_classes, `biosynthesis`, `gene_functions`, `source_facts`) with `CuratedBiosynthesis`, `CuratedModule`, `CuratedModuleDomain`, `CuratedMappedGene`, `CuratedGeneFunction`, `CuratedLocusEvidence`, `CuratedSourceFacts`, `CuratedEvidenceItem`, `CuratedBioactivity`; `CuratedMatchRecord.facts` and `.detail` (`full` | `summary`), `CuratedMatch.best_evidence_id`. The contract refuses an S4 record with compounds or facts and a names_classes record with modules or gene functions. Older reports load unchanged (tests).
- **Retrieval** (`bgc_annotate/curated_match_facts.py`, pure, from `ReferenceCatalog`; wired in `curated_match.merge_compounds` and `_record`): no network, no tool, nothing invented. Label rule: S1 and S2 full, S3 compounds as names and classes (`structure_source` `not_stored`) and MIBiG's classes, S4 nothing. This changes T600's S4 behaviour: an S4 record no longer lists compound names (acceptance 3).
- **Size policy:** the whole record is the BGC-level row; the BGC summary carries `summary_copy` (compound identities and classes, no facts).
- **Exports:** `exports/fungi_bgc_curated_compounds.tsv` (one row per BGC, record and compound, `CURATED_COMPOUND_COLUMNS`), BGC table column `annotation_curated_compounds`, GFF3 `curated_match`, `curated_match_label`, `curated_compounds` (comma-separated) on the `gene_cluster` line. The TSV is not on the server's download allow-list yet (a fourth kind needs the listing, the type and the page: with T606's panel).

### Measured (2026-10-31, copy of the user's `results/NC_007199.1`, re-derived from cache in 3 s, no tool run, user's `third_party/curated_bgc` builder 2)

- **Acceptance 1:** BGC_008 (`BGC0000355+FBGC00343`, S1): fumiquinazoline A, C, D with their three MIBiG structures (C24H23N5O4, C24H21N5O4 twice), classes NRPS Type I, the three FmqA modules (A domains: anthranilic acid with five alternative substrates, tryptophan, alanine; evidence Structure-based inference and ATP-PPi exchange assay; C domains LCL, LCL and Heterocyclization; an epimerase), genes mapped to AFUA_6G12080 and AFUA_6G12050, ten gene functions (fmqB, fmqC, fmqD with Knock-out and Activity assay), BGC0000355's seven references, and FBGC00343 with doi:10.1021/bi1012029 and PMID 20804163.
- **Acceptance 2:** BGC_007a (`BGC0003307+FBGC00058`, S1): gliotoxin (`structure_conflict` true as T597 recorded it, five curated bioactivities, evidence Other and Mass spectrometry), BGC0003307's locus evidence "Gene expression correlated with compound production", doi:10.1016/j.femsle.2005.05.046 (AY838877.1:1-27768), FBGC00058's PMID 15979823.
- **Acceptance 3:** BGC_007b (S3) stores five compound names (terpestacin and the preterpestacins) with no structure and the class `terpene`; an S4 record stores no compound and no `facts` (unit tests and the 68 S4 records of the tree).
- **Size (compact JSON):** `bgc_annotate.json` 2,623,648 -> 2,679,974 bytes (+56 KB, +2.1 %), of which the BGC-level rows +54 KB and the summaries the web loads +2.3 KB (76.9 -> 79.2 KB); `evidence/curated_match.bgc.tsv` 236 -> 286 KB. One S1 record is 10.7 to 14.6 KB, the S3 one 8 KB.

### Not done

- The web draws none of the facts (T606's panel); the facts TSV is not downloadable from the web.
- A MIBiG entry's compounds with no match in T597's table are not stored; retired entries' compounds appear only through the `retired_entry_corroborates` flag and the compound's `sources`.
- FunBGCs has no per-entry URL; none is invented.
