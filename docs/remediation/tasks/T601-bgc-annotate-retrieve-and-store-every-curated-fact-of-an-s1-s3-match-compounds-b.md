# T601 · BGC Annotate: retrieve and store every curated fact of an S1–S3 match (compounds, biosynthesis modules, gene functions, evidence, references)

**Status:** todo (pack id T590, renumbered at import; decision D-C5 of T608)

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
