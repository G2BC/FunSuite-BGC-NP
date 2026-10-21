# T309 · Input annotations still read outside the consolidation: the RiPP hunter, icsBGC's flanking-gene flag and the BiG-SCAPE staging

**Status:** done; decided 2026-10-21 (decision 42): the user accepted the changed RiPP calls and confirmed that icsbgc needs antiSMASH's Pfam-A (no top call and no recorded Chemical Structure call changes; 22 of the 1,150 lower-ranked candidates that `funsuite ripp` lists in `all_candidates` change their family hypothesis in 11 regions of 4 real runs, Ribosomal Peptide to Borosin (15) or Dikaritin (7), each because the hunter now reads antiSMASH's own Pfam / smCOG annotation; every one listed in Outcome; recommendation was: accept) (t309-input-annotations-identity-only-everywhere, 34ccab7; verified: unit suite 5,043 passed, ruff 0, snakemake -n, live base/branch A/B on real samples of the RiPP hunter (115 regions), Chemical Structure (3 samples), the BiG-SCAPE staging (2 samples, families as partitions), the FASTA+GFF3 synthesis consumers (13,836 CDS) and icsBGC with the real cassis.pl plus BiG-SCAPE on its loci (Rickiella edulis, GCF_000585535.1); not verified: the Snakemake icsbgc rule env and a web job, run here through the CLI only)

**Feature:** Step 1: one run per tool (follow-up of T261)

Step 1 / Chemical Structure · effort M · depends on: T261 · spec: decisions 34 and 38 (`docs/remediation/README.md`), `docs/bgc_mining.md` §3.2 (written by T261)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the decisions named above and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 42)

- **T309 (decision sheet):** accept. The 22 lower-ranked RiPP candidates of `funsuite ripp`'s `all_candidates` that change family hypothesis (15 to Borosin, 7 to Dikaritin, listed in Outcome) are accepted as they are; no top candidate and no Chemical Structure record changed.
- **C309 (decision sheet):** confirmed. icsBGC flags flanking genes from its own Pfam-A search, as upstream Fungal_ICSBGCs does, so `funsuite setup --tools icsbgc` requires `antismash` and the pre-flight requires the pressed Pfam-A.hmm unless `--skip-cassis`.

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

Run on 2026-10-21 from `origin/main` 5769ba7 (branch `t309-input-annotations-identity-only-everywhere`). Every A/B below
ran the base (`git archive origin/main src`) and the branch code side by side on copies of the real results (scratch
`T309/`, read-only links to T261's sample copies), with the root env and the named tool envs; nothing in the main
checkout was written.

### What changed

1. **RiPP precursor hunter** (`ripp.py`). The machinery scan reads antiSMASH's own annotation of the region's genes only
   (`ANTISMASH_ANNOTATION_QUALIFIERS`): CDS `/gene_kind`, `/sec_met_domain`, `/gene_functions`; the `aSDomain` and
   `PFAM_domain` features antiSMASH wrote (`/tool="antismash"`): domain name, description, accession. It no longer reads
   `/note`, `/db_xref`, `/function` (input qualifiers antiSMASH copies into its region files), `/product`, `/gene`
   (identity labels, decision 38) or `misc_feature` (antiSMASH's `--tfbs` sites, or the input's).
2. **icsBGC flanking-gene flag** (`icsbgc.py`, `setup_tools.py`). Upstream (gnick18/Fungal_ICSBGCs at `dd5d13e`,
   `ReproducipleScripts.md`) does **not** read the input annotation: step 2 runs its own
   `hmmsearch -E 1e-4 --cpu 1 --tblout "$Name"_hmmer.out Pfam-A.hmm "$Name"_prot.faa` over every protein of the genome,
   and `AddBiosyntheticFlags.py` adds `/gene_kind="biosynthetic"` to a CDS whose `hmmer.out` rows name an accession
   (version cut) of `pfam_biosynthetic.txt`. FunSuite read `PFxxxxx` tokens of the input's qualifiers instead, a
   deviation from upstream and from decision 34. Following upstream (card step 3), `flank_biosynthetic_pfams` runs that
   search with pyhmmer over the flanking genes of the delimited loci, against the pressed `Pfam-A.hmm` of the antiSMASH
   databases (`antismash_pfam_hmm`, newest pressed release; 35.0 here), with `Z` = the genome's protein count (the
   proteome the PF05141 scan reads), so every per-sequence E-value is the one upstream's whole-proteome search gives
   (`P x Z`; a unit test checks the equality against a whole-proteome search), and with only the 2,398 profiles of
   `pfam_biosynthetic.txt` (hmmsearch scores each profile on its own, so the hits of those profiles are unchanged). The
   flag text now carries the hit: `biosynthetic-additional (pfam_biosynthetic.txt) PF00150 (E-value: 2.11e-50, bitscore:
   171.3)`. The run options record `flank_pfam_search` (Pfam release, E-value: an output flagged from the input before
   T309 is not reused) and the manifest `flank_biosynthetic_flags` (`method: upstream:pyhmmer-Pfam-A@0.12.3`, the file,
   release, `evalue`, `z`, genes searched and flagged). Recorded deviation from upstream: the Pfam release is the antiSMASH
   databases', upstream does not state its own. Consequence: the pressed Pfam-A.hmm is a pre-flight requirement of icsbgc
   unless `--skip-cassis` (whose loci are the anchor alone), `check_tool_health("icsbgc")` reports it
   (`assets.antismash_pfam`), and the `icsbgc` setup step `requires` `antismash` (it was `after`), so
   `funsuite setup --tools icsbgc` now installs antiSMASH first, as `mibig_blast` and `bigscape` do. The search took 1 s
   on Rickiella's locus (19,632 profiles read, 2,398 searched, 2 flanking proteins).
3. **BiG-SCAPE staging** (`bigscape.py`). A slice of the assembly keeps each gene model's identity only
   (`genome_io.keep_identity_qualifiers`): an input `/gene_kind`, an antiSMASH 4 `/sec_met` (BiG-SCAPE reads a record with
   no antiSMASH structured comment as antiSMASH 4, `big_scape/genbank/cds.py` 2.0.3, and takes `Kind:` from `/sec_met`)
   and every other functional note of the input are dropped. antiSMASH's region files keep their own `/gene_kind`.
4. **FASTA+GFF3 synthesis** (`genome_io.create_records_from_fasta_gff`). Audit of every consumer of the synthesized
   records: consolidation (`extract_gene_identity`, exports cut by T261), the MIBiG search (`/locus_tag`, `/gene`,
   `/protein_id`, `/translation`), BiG-SCAPE staging (`/gene_kind`, `/sec_met`, `/translation`, `/transl_table`),
   CASSIS / SMIPS (`_proteins_from_records`: id qualifiers, `/pseudo`, `/translation`), starfish (`_gene_models`: id
   qualifiers, coordinates), icsBGC (its own GFF3 reader). None needs a functional attribute, so the synthesis now copies
   the identity attributes only (`IDENTITY_QUALIFIERS`).
5. Docs: `docs/chemical_structure.md` §4.7, `docs/bgc_mining.md` (icsbgc reading table and manifest, staging, §3.2, the
   readiness row, the web gate), `docs/data_dictionary.md` §12, `README.md` (hunter, icsbgc "Biosynthetic flags",
   manifest, readiness row, setup table), `CLAUDE.md` (the identity bullet).
6. New cards: T355 (the RiPP route's hunter never runs, and says nothing, when the BGC has no antiSMASH region: 7 of 7
   RiPP-routed BGCs of the three samples; part 1 decision-free, part 2 a decision) and T356 (MASPR's
   `_extract_gene_translation` reads a `GeneFeature.annotations["translation"]` nothing fills: the card's "dead code"
   note, not touched here because this card did not touch that area).

### Measurements

**RiPP hunter, every antiSMASH region of six real runs** (*Rickiella edulis* 31, GCF_000219625.1 39, GCF_000585535.1 24,
NC_007199.1 6 in the comprehensive profile and 6 in the 13-toggle `full` profile of T258, NC_007198.1 9 in the `full`
profile of T260; 115 regions). Where the base scan's labels came from: input-only sources gave `METHYLTRANSFERASE` in
13 regions (an input `/product` naming a methyltransferase in GCF_000585535.1, NC_007198.1 and the demo's three regions
in both profiles; funannotate `/note` EggNog text in five Rickiella regions) and no other label; `RADICAL_SAM` in the Rickiella region whose input carries `/db_xref="PFAM:PF04055"`
and `DUF3328` in its `/db_xref` are also in antiSMASH's own `/sec_met_domain`, so they stay. No `misc_feature` note
(antiSMASH's TFBS lines in the `full` runs) matched a pattern. Three readings were measured (`hunt` over every region, the
machinery forced to each reading):

| reading | regions whose machinery changes | top candidate (the recorded family call) changed | lower-ranked candidates whose family changes (of 1,150) |
|---|---|---|---|
| antiSMASH's `/gene_kind` + `/sec_met_domain` only | 13 | 0 | 9 |
| **antiSMASH's own annotation (implemented)**: + `/gene_functions`, `aSDomain`, `PFAM_domain` | 23 | 0 | 22 |

The implemented reading gains a keyword antiSMASH's own Pfam or smCOG annotation carries in 22 regions (mostly
`METHYLTRANSFERASE` from a `PFAM_domain` description "Methyltransferase domain" or an smCOG methyltransferase; `USTH`
from "Subtilase family" in one region) and loses the `METHYLTRANSFERASE` only an input `/note` gave in one
(RICKED_scaf_99). In the narrow reading `METHYLTRANSFERASE` (the borosin rule) has no source in any of the 115
regions (no `/gene_kind` or `/sec_met_domain` matched it); the implemented one keeps the hunter's keyword/Pfam design on
annotation the pipeline computed. **The top candidate, whose family, cleavage and core are what
Chemical Structure records and `funsuite ripp` reports as its result, is unchanged in all 115 regions.**

**Chemical Structure, end to end** (`funsuite consolidate` with base code, then `funsuite chemical-structure
--skip-raichu --skip-bgc-map` with base and branch code): NC_007199.1 (9 BGCs), GCF_000219625.1 (48), *Rickiella edulis*
(39). The reports differ only in the hint SVG paths (the two output directories); 7 BGCs are routed to the hunter
(`A_PARTIAL`, FunBGCeX `RiPP PP`) and on all 7 the hunter does not run, because none has an antiSMASH region
(`ripp_hunter_method: not_computed`, no warning: card T355). So no recorded RiPP call of these samples exists, and none
changes.

**Changed RiPP calls awaiting the user's decision** (the lower-ranked candidates of `funsuite ripp`'s `all_candidates`,
top 10 per region; rank 1 is the result and never changes). The stop point of this card asks for every changed call;
recommendation: accept them, since each is the existing family rule applied to annotation antiSMASH computed
(decision 34's "compute all annotations from scratch"), and the alternative (the narrow reading) changes 9 others and
leaves the borosin rule without a source.

| # | sample | region | rank | candidate | before (family, cleavage, core) | after | why |
|---|---|---|---|---|---|---|---|
| 1 | GCF_000219625.1 | NC_018213.1.region001.gbk | 2 | MYCGRDRAFT_44411 | Ribosomal Peptide, terminal_cleavage, HRNERSFKCSKCPRSFNRRDLLLRH | Dikaritin (Ustiloxin-like), basic_cleavage, EFICQLCH | gained USTH from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (subtilase) |
| 2 | GCF_000219625.1 | NC_018213.1.region001.gbk | 5 | smorf_26 | Ribosomal Peptide, terminal_cleavage, LKEIGKEATPIVRLMLPCCDNVSLQ | Dikaritin (Ustiloxin-like), basic_cleavage, GVFL | gained USTH from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (subtilase) |
| 3 | GCF_000219625.1 | NC_018213.1.region001.gbk | 6 | smorf_48 | Ribosomal Peptide, terminal_cleavage, FSVVRNVEIEKTPEATDQGQTDRRD | Dikaritin (Ustiloxin-like), basic_cleavage, FPIPCTQ | gained USTH from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (subtilase) |
| 4 | GCF_000219625.1 | NC_018213.1.region001.gbk | 7 | smorf_49 | Ribosomal Peptide, terminal_cleavage, FSVVRNVEIEKTPEATDQGQTDRRD | Dikaritin (Ustiloxin-like), basic_cleavage, FPIPCTQ | gained USTH from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (subtilase) |
| 5 | GCF_000219625.1 | NC_018213.1.region001.gbk | 8 | smorf_59 | Ribosomal Peptide, terminal_cleavage, TYERVDHLNRHLDGRESSKQVESGV | Dikaritin (Ustiloxin-like), basic_cleavage, EFICQLCH | gained USTH from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (subtilase) |
| 6 | GCF_000219625.1 | NC_018213.1.region001.gbk | 9 | smorf_66 | Ribosomal Peptide, terminal_cleavage, RGSCLLVCCNKRTRFHILLKISALF | Dikaritin (Ustiloxin-like), basic_cleavage, NAMYCAQ | gained USTH from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (subtilase) |
| 7 | GCF_000219625.1 | NC_018213.1.region001.gbk | 10 | smorf_68 | Ribosomal Peptide, terminal_cleavage, RGSCLLVCCNKRTRFHILLKISALF | Dikaritin (Ustiloxin-like), basic_cleavage, FHILL | gained USTH from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (subtilase) |
| 8 | GCF_000219625.1 | NC_018217.1.region003.gbk | 10 | smorf_60 | Ribosomal Peptide, terminal_cleavage, VLLQVERARSRARWAWSRRFRFFLV | Borosin (Omphalotin-like), prolyl_cleavage, WAWSRRFRFFLV | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 9 | GCF_000219625.1 | NC_018218.1.region007.gbk | 10 | smorf_43 | Ribosomal Peptide, terminal_cleavage, AELCPICAVIHVRISAVSRDGHIPP | Borosin (Omphalotin-like), prolyl_cleavage, ISAVSRDGHIPP | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 10 | GCF_000585535.1 | NW_006912922.1.region002.gbk | 2 | smorf_9 | Ribosomal Peptide, terminal_cleavage, PQYPAPNTPCIGSRAACCHTQGPCP | Borosin (Omphalotin-like), prolyl_cleavage, RAACCHTQGPCP | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 11 | GCF_000585535.1 | NW_006912937.1.region001.gbk | 9 | smorf_91 | Ribosomal Peptide, terminal_cleavage, SSHLRCCVLSLPSWASHTDAFLSMP | Borosin (Omphalotin-like), prolyl_cleavage, WASHTDAFLSMP | gained METHYLTRANSFERASE from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (methyltransferase) |
| 12 | GCF_000585535.1 | NW_006912937.1.region001.gbk | 10 | smorf_92 | Ribosomal Peptide, terminal_cleavage, SSHLRCCVLSLPSWASHTDAFLSMP | Borosin (Omphalotin-like), prolyl_cleavage, WASHTDAFLSMP | gained METHYLTRANSFERASE from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (methyltransferase) |
| 13 | GCF_000585535.1 | NW_006912944.1.region001.gbk | 9 | smorf_89 | Ribosomal Peptide, terminal_cleavage, SATAHRSIIQALPNHRDDRGSQPRP | Borosin (Omphalotin-like), prolyl_cleavage, NHRDDRGSQPRP | gained METHYLTRANSFERASE from antiSMASH's /CDS/gene_functions, /PFAM_domain/description (methyltransferase) |
| 14 | NC_007198.1-full | NC_007198.1.region006.gbk | 2 | AFUA_5G10100 | Ribosomal Peptide, terminal_cleavage, RTIEPVEPGEQKDITRLAIPLRTWP | Borosin (Omphalotin-like), prolyl_cleavage, ITRLAIPLRTWP | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 15 | NC_007198.1-full | NC_007198.1.region006.gbk | 10 | smorf_76 | Ribosomal Peptide, terminal_cleavage, LVLATIVELLQVCRASPVPVPRCLV | Borosin (Omphalotin-like), prolyl_cleavage, RASPVPVPRCLV | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 16 | Rickiella_edulis | RICKED_scaf_108.region001.gbk | 6 | smorf_16 | Ribosomal Peptide, terminal_cleavage, VVRCVLKSCPGFLECSVERSSRTVV | Borosin (Omphalotin-like), prolyl_cleavage, ECSVERSSRTVV | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 17 | Rickiella_edulis | RICKED_scaf_142.region001.gbk | 10 | smorf_19 | Ribosomal Peptide, terminal_cleavage, KFLLVRLTNHPDHTTHSPAILSNTP | Borosin (Omphalotin-like), prolyl_cleavage, TTHSPAILSNTP | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 18 | Rickiella_edulis | RICKED_scaf_35.region001.gbk | 4 | smorf_70 | Ribosomal Peptide, terminal_cleavage, LSDHSCSSFSTRKTFTVMRCVVSPV | Borosin (Omphalotin-like), prolyl_cleavage, TFTVMRCVVSPV | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 19 | Rickiella_edulis | RICKED_scaf_35.region001.gbk | 5 | smorf_71 | Ribosomal Peptide, terminal_cleavage, LSDHSCSSFSTRKTFTVMRCVVSPV | Borosin (Omphalotin-like), prolyl_cleavage, TFTVMRCVVSPV | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 20 | Rickiella_edulis | RICKED_scaf_51.region001.gbk | 2 | smorf_40 | Ribosomal Peptide, terminal_cleavage, SERGPNSTLLTICSLRVVMPMFWLP | Borosin (Omphalotin-like), prolyl_cleavage, SLRVVMPMFWLP | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 21 | Rickiella_edulis | RICKED_scaf_51.region001.gbk | 3 | smorf_69 | Ribosomal Peptide, terminal_cleavage, VSSASLTTSWTLVALRFCSLLSCGV | Borosin (Omphalotin-like), prolyl_cleavage, ALRFCSLLSCGV | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |
| 22 | Rickiella_edulis | RICKED_scaf_51.region001.gbk | 4 | smorf_91 | Ribosomal Peptide, terminal_cleavage, SCITVITTVTISAVTCGPSSWTTRV | Borosin (Omphalotin-like), prolyl_cleavage, VTCGPSSWTTRV | gained METHYLTRANSFERASE from antiSMASH's /PFAM_domain/description (methyltransferase) |

**icsBGC** (`funsuite icsbgc` with the real `cassis.pl`, MEME 4.11.2 from T257's scratch env, `--cpus 4`; base run
first, then the branch from a copy of the base output so `cassis.pl` reused its runs: same anchors, same borders):

| sample | loci (genes) | summary TSV | flanking genes flagged, base (input tokens) | branch (own Pfam-A search) |
|---|---|---|---|---|
| *Rickiella edulis* (funannotate GenBank) | 1 (3) | identical | 1 of 2: RICKED_009474, from the input's `/db_xref` `PF00150` | the same gene, PF00150 found by the search (E 2.11e-50, bit score 171.3; Z = 13,078) |
| GCF_000585535.1 (RefSeq GenBank, no Pfam token) | 2 (6 + 10) | identical | 0 of 14 | 10 of 14 (Z = 13,421): A1O5_05360 PF01494, A1O5_05361 PF10017, A1O5_05362 PF07859 + PF00135, A1O5_05363 PF07247, A1O5_06846 PF04851, A1O5_06847 PF01408, A1O5_06848 PF07859 + PF00135, A1O5_06850 PF01794 + PF08030, A1O5_06851 PF00067, A1O5_06852 PF01565 |

So the flag no longer depends on who annotated the genome: the RefSeq genome now gets the flags upstream's own
search gives it. Those files are BiG-SCAPE's input in the Snakemake `bigscape_clustering` rule and `funsuite bigscape`
(not in the consolidation's own BiG-SCAPE run, which stages assembly slices). `funsuite bigscape` on GCF_000585535.1's
mining directories (antismash, fbgm, funbgcex, smips and the icsbgc output of each side; cutoff 0.3): the same families
as partitions (2 families of 4 records), 159 edges both, and the 8 edges touching an ICS locus moved by 0.01 to 0.03 in
distance (all above the cutoff).

**BiG-SCAPE staging** (consolidation with BiG-SCAPE 2.0.3, `--skip-mibig-blast --skip-corefinder`, base and branch):
NC_007199.1, 9 BGCs, 27 staged records, the same 9 families; `/db_xref` and `/EC_number` cut from 163 and 54 slice CDS.
*Rickiella edulis*, 39 BGCs, 66 staged records, the same 37 families; `/note`, `/db_xref`, `/EC_number` cut from 121, 114
and 17 slice CDS. No CDS changed its core-gene mark: none of the nine genomes of `data/genomes/` carries `/gene_kind` or
`/sec_met` (a unit test covers the input `/gene_kind` / `/sec_met` case).

**FASTA+GFF3 synthesis** on *Pleurotus albidus*' funannotate FASTA + GFF3 (`data/genomes/Palbidus_MPD161`), 13,836 CDS:
every consumer reads the same values (consolidation identity, translation, `/codon_start`, the BiG-SCAPE qualifiers,
the MIBiG query name: 13,836 of 13,836; CASSIS/SMIPS gene table and proteins, starfish gene models: equal); cut:
`db_xref` 9,454, `Dbxref` 9,435, `note` 10,096, `Ontology_term` 7,111, `EC_number` 2,058 CDS.

### Verify

- `python -m pytest -m "not integration" -q` (root env, `PYTHONPATH` = the worktree): 5,043 passed, 80 deselected.
- `python -m pytest tests/test_ripp.py tests/test_icsbgc.py tests/test_bigscape.py -q`: all pass (the new tests fail
  on the base code: 3 of 3 RiPP, the BiG-SCAPE one).
- `ruff check src workflow tests`: 0. `snakemake -n --configfile .tests/integration/config/config.yaml`: the DAG builds
  (no workflow file changed).

Not verified: the Snakemake `icsbgc_mining` rule env and a web job with icsBGC (the CLI path was run live; both call the
same `run_icsbgc` and pre-flight); `funsuite setup --check-only` for `icsbgc` runs inside `funsuite-icsbgc`, whose
editable package is the main checkout's, so the branch's health check was exercised by the unit tests and by a CLI
pre-flight failure with `FUNSUITE_ANTISMASH_DIR` pointing at a directory without Pfam (the new message, live).
