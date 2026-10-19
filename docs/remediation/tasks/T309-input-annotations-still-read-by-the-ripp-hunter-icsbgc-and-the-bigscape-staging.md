# T309 · Input annotations still read outside the consolidation: the RiPP hunter, icsBGC's flanking-gene flag and the BiG-SCAPE staging

**Status:** todo

**Feature:** Step 1: one run per tool (follow-up of T261)

Step 1 / Chemical Structure · effort M · depends on: T261 · spec: decisions 34 and 38 (`docs/remediation/README.md`), `docs/bgc_mining.md` §3.2 (written by T261)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the decisions named above and the files listed under **Files**.

## Why this card exists (found while running T261, 2026-10-20, base `t266-…` 152a1c5)

T261 made the consolidation take only identity from the input file (`genome_io.extract_gene_identity`, `keep_identity_qualifiers`): no InterPro, Pfam, KEGG, eggNOG, COG, GO, EC, BUSCO, secreted, membrane, MEROPS, CAZy or `db_xref` note of the input reaches a consolidated gene, report, export or page. Decision 34 is wider ("Do not use annotations from the input files anymore. Compute all annotations from scratch in this pipeline."), and three more places still read the input's functional notes, outside the files T261 owned:

1. **The RiPP precursor hunter** (`src/funsuite_bgc_np/ripp.py`, `FungalRippPrecursorHunter._machinery_of`, called by `hunt()` from Chemical Structure's RiPP route) matches its machinery keywords (`RIPP_ENZYME_PATTERNS`: `pf04055`, `pf05402`, `lanthionine`, `methyltransferase` ...) against the `/product`, `/gene_kind`, `/note`, `/function`, `/gene`, `/sec_met_domain` and `/db_xref` text of the antiSMASH region GenBank. antiSMASH copies the input's own CDS qualifiers into its region files: a Rickiella_edulis region file holds 58 input notes (`/note="EggNog:…"`, `/db_xref="PFAM:…"`, `/db_xref="InterPro:…"`), and one of its region files carries `/db_xref="PFAM:PF04055"` (radical SAM) from the input, which the scan would read as RADICAL_SAM machinery. The same scan reads `/product` and `/gene`, which decision 38 keeps as identity labels that are never evidence.
2. **icsBGC's flanking-gene flag** (`src/funsuite_bgc_np/icsbgc.py`, `annotated_biosynthetic_pfams`): a flanking gene of a locus is tagged `/gene_kind="biosynthetic"` in icsBGC's exports when a `PFxxxxx` token anywhere in its input qualifiers (`db_xref`, `inference`, ...) is in upstream's `pfam_biosynthetic.txt` (README "Biosynthetic flags"). Whether upstream Fungal_ICSBGCs itself reads the input annotation or runs its own Pfam search is not verified here: check the pinned upstream source before deciding.
3. **The BiG-SCAPE staging** (`src/funsuite_bgc_np/bigscape.py`, the assembly-slice branch of the staging): a slice keeps the input's `/gene_kind` where the source annotation declares one, and BiG-SCAPE reads `gene_kind="biosynthetic"` as a core gene. None of the nine genomes of `data/genomes/` carries `/gene_kind`; an antiSMASH GenBank given as input would.

Also seen: `create_records_from_fasta_gff` copies every GFF3 attribute (KEGG, EggNog, Ontology_term, Dbxref ...) onto the CDS it synthesizes; the exports cut them since T261, but the records also feed CASSIS, SMIPS, starfish and the BiG-SCAPE staging. Whether any of those reads a functional attribute is not measured. And `ChemicalStructurePredictor._extract_gene_translation` reads `GeneFeature.annotations["translation"]`, which nothing has ever filled (the tests build it by hand): dead code, unrelated to decision 34, to remove or rewire when this area is touched.

## Task card

Files: `src/funsuite_bgc_np/ripp.py`, `src/funsuite_bgc_np/icsbgc.py`, `src/funsuite_bgc_np/bigscape.py`, `src/funsuite_bgc_np/consolidation/genome_io.py` (only if the synthesis is changed), `tests/test_ripp.py`, `tests/test_icsbgc.py`, `tests/test_bigscape.py`, `docs/chemical_structure.md` (RiPP hunter), `docs/bgc_mining.md` (icsBGC, BiG-SCAPE), `README.md` ("Biosynthetic flags").

Do:
1. Measure on the real region files of `results/Rickiella_edulis`, `results/GCF_000219625.1` and the demo `NC_007199.1` (read-only copies): which machinery calls of the RiPP hunter come only from input qualifiers (`/note`, `/db_xref`, `/function`) or from `/product` / `/gene`, and which from antiSMASH's own (`/gene_kind`, `/sec_met_domain`, `/gene_functions`, `aSDomain` features).
2. Propose, with that measurement, what the hunter reads (antiSMASH's own qualifiers only, the recommended reading of decisions 34 and 38), and stop for the user's answer if any RiPP family call of the real samples changes.
3. icsBGC: read the pinned upstream to see where its flanking-gene Pfam list comes from; keep the upstream behaviour if upstream reads its own HMM search, else drop the input-annotation reading (decision 34) and record the deviation in `method`.
4. BiG-SCAPE staging: drop an input `/gene_kind` from the assembly slices (keep it on antiSMASH's own region files), with a test.
5. Audit the FASTA+GFF3 synthesis consumers named above; cut the synthesis to identity qualifiers only if no consumer needs more.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
python -m pytest tests/test_ripp.py tests/test_icsbgc.py tests/test_bigscape.py -q
```

Done when: no tool input or tool result of the pipeline is decided by a functional note of the input file, or the user decided otherwise for a named case.

## Outcome

(empty until the card is run)
