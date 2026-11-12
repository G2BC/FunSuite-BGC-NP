# T786 · Structure search: the label tables that turn a Baktfold hit's target into family, superfamily and fold identifiers

**Status:** todo (the user decided option B on 2026-11-12; nothing is built, it starts with T287's split (b); opened by T287 split (a), 2026-11-12)

**Feature:** BGC Annotate · structure search (T287 split (b) needs it)

Python · effort M · depends on: T287 split (a) (the pinned Baktfold database and `funsuite baktfold`, which keeps the hit tables) · spec: the "Phases 2 to 4" and "G4" sections of `docs/remediation/tasks/T287-*.md`

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and the sections of the T287 card it names.

## Decided (the user, 2026-11-12)

- **Option B.** The label tables are built from InterPro's `protein2ipr.dat.gz` (one dated file, streamed and filtered at setup), as the option below states it, with the check
  of the recommendation (the study's 64.0 % coverage of the AFDBClusters targets seen and its labels of the chosen setting within a stated tolerance; A is the fallback if B loses
  coverage the study had). The user's words: "follow recommendations".
- **Its setup step is explicit-only too**, like Baktfold's (`SetupStep.explicit_only`, T287 split (a)): a plain `funsuite setup` and a plain `--check-only` leave it out, and
  `funsuite setup --tools baktfold_labels` installs it, until split (b) exists; the default is decided again with split (b). Do not build this card before split (b).

## Why this card exists

T287's calibration (G4, 2026-11-12) chose a setting that labels a dark protein by the **units of the best informative hit**: Pfam family and InterPro
family / domain / repeat ids (the family level), and Pfam clan, CATH superfamily, SCOP superfamily and InterPro homologous-superfamily ids (the
superfamily level). `funsuite baktfold` keeps what Foldseek reports (`target`, bit score, identity, E-value, coordinates), and **a target is only a name**:
`AF-Q9NUD5-F1-model_v6` (AFDBClusters representative), `2hmf-assembly1.cif.gz_D` (PDB chain), `AF-P0DX11-F1-model_v6` (a Swiss-Prot AlphaFold model) or a CATH domain id.
Split (b)'s annotator needs a table from each kind of target to its units, built at setup, offline at run time (`AGENTS.md` Mandatory Rule). The
study made those tables on the fly from downloads at the time it ran; a build cannot.

## What the study did, and what it measured (read-only, `~/funsuite-batch/a11-study/PHASE2_4_REPORT.md` section 3.1 and `phase4/downloads.tsv`)

| Database | Where the ids came from | Targets seen | With at least one unit |
|---|---|---|---|
| Swiss-Prot | UniProt cross-references (Pfam, InterPro, Gene3D, SUPFAM) of the accession: the reviewed set, 576,073 entries, UniProt 2026_04, 11.6 MB | 55,112 | 99.9 % |
| AFDBClusters | the same cross-references of the **cluster representative's** accession: reviewed ones from the file above, the rest by 236 requests of 500 accessions to UniProt's accessions endpoint (117,717 accessions, 82,934 answered) | 113,360 | **64.0 %** |
| PDB | SIFTS `pdb_chain_pfam` and `pdb_chain_cath_uniprot` (2026-11-08) plus the UniProt entry of the chain (`pdb_chain` table of `baktfold.db`) | 35,278 | 89.4 % |
| CATH | the superfamily code of the domain in `baktfold.db` (`cath` table); no download | 27,085 | 100 % (superfamily level only) |

Pfam clans came from InterProScan's `pfam_a.dat` (Pfam 38.2) and InterPro entry types from its `entries.json` (InterPro 110.0), both already installed
by `funsuite setup --tools interproscan`. UniProt's ID-mapping service answered 503 to jobs of 100,000 and of 20,000 accessions, so the accessions
endpoint was used. **30.5 % of the AFDBClusters targets seen had no UniProt row** (the representative is an unreviewed or since-removed entry, or its
cross-references are empty); AFDBClusters gave 743 of the 828 labels of the chosen setting, so this gap is the largest limit on the yield.

## The problem

1. **AFDBClusters is the source that matters and the one that cannot be tabulated whole.** It has about 3.1 million representatives; UniProtKB TrEMBL
   cross-references for all of them are tens of GB, and the accessions endpoint is rate-limited and was the study's only working route.
2. **The tables must be pinned like every other asset**: a dated source, a size and a sha256, an offline rebuild, and a licence record (UniProt CC BY 4.0,
   SIFTS and Pfam CC0, InterPro CC0; the licences of the CATH and SCOP codes inside `baktfold.db` are not recorded yet: T287 split (a) found that the origin
   of the other tables of `baktfold.db` is not stated by the Zenodo record).
3. **A target may have changed between the database release and the table**: AFDB entries are versioned (`model_v6`), UniProt accessions are merged or removed.

## Options (decision needed)

- **A. A table of the targets that matter, built at setup from the pinned database.** Read every target id from the installed database's header files
  (`swissprot_h`, `AFDBClusters_h`, `pdb_h`, `cath_h`, which Foldseek builds from the same ids), then fetch the cross-references of exactly those accessions
  from UniProt in batches at setup (about 3.1 million for AFDBClusters: 6,200 requests of 500; the study did 236 for the 117,717 that a calibration needed),
  and SIFTS for PDB. Cost: hours and a few GB at setup, once; the table is pinned by a sha256 of the sorted file and a rebuild re-asks UniProt (the release
  may have moved, so the pin is the file, as for PubChem in `curated_bgc`).
- **B. InterPro's `protein2ipr.dat.gz`, one dated file, streamed and filtered at setup.** It lists, for every UniProtKB accession
  (TrEMBL included), each match of a signature that InterPro has integrated: the InterPro entry and the member signature with its
  coordinates, so Pfam families (`PF...`), CATH superfamilies (Gene3D `G3DSA:...`), SCOP superfamilies (SUPERFAMILY `SSF...`) and
  the InterPro entries in one table (checked 2026-11-12: the first lines of the file, `A0A000  IPR004839 ... PF00155 41 381`;
  13,754,882,460 bytes, InterPro 111.0 of 5 November 2026 with Pfam 39.0, an `.md5` beside it). A streamed filter keeps the lines
  of the representatives and targets that the installed database names (the OrthoDB pattern: no copy of the file is stored), and
  the Pfam clans come from the installed InterProScan's `pfam_a.dat` as in the study. One download, a size and an md5, no request
  per accession. Costs and limits to measure first: the 13.75 GB download; signatures InterPro has not integrated are not listed
  (the study read UniProt's own cross-references, whose Gene3D and SUPFAM lines include them); accessions UniProt has removed
  stay unlabelled, as in the study (30.5 % of the AFDBClusters targets seen); and the release (InterPro 111.0, Pfam 39.0) is newer
  than the installed InterProScan's (InterPro 110.0, Pfam 38.2), so Pfam ids and clans may disagree for a few families.
  **Not** UniProt's `idmapping_selected.tab.gz`: its 22 columns (UniProt's README) hold no Pfam, InterPro, Gene3D or SUPFAM id.
- **C. No AFDBClusters labels.** Use the three databases whose targets are cheap to tabulate (Swiss-Prot from the reviewed UniProt file, PDB from SIFTS, CATH from
  `baktfold.db`) and read an AFDBClusters hit as unlabelled. At S1 the three without AFDBClusters label 486 dark representatives and AFDBClusters adds 352 (the
  study, G4 item 2), and the user chose to keep all four databases for that reason, so C gives up the 352.

Recommendation: **B**, then a check that the filtered table reproduces the study's 64.0 % coverage of the AFDBClusters targets
seen and its labels of the chosen setting (precision and the 828 dark labels) within a stated tolerance; A as the fallback if B
loses coverage the study had; C only if neither is accepted.

## Files (when decided)

- `src/funsuite_bgc_np/baktfold_labels.py` (new): the setup tool (`funsuite setup --tools baktfold_labels`, requires `baktfold`, `interproscan` for Pfam clans and InterPro entry types), the pinned
  table, its reader and its pre-flight.
- `src/funsuite_bgc_np/setup_tools.py`, `setup_envs.py` (none: no environment), `tool_assets.py`, `docs/setup_assets.md`, `docs/third_party_licenses.md`, `NOTICE`.
- `tests/test_baktfold_labels.py`: a tiny archive and a tiny database header file; no network.
