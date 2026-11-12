# T786 · Structure search: the label tables that turn a Baktfold hit's target into family, superfamily and fold identifiers

**Status:** done (branch `t786-baktfold-label-tables`, option B as decided on 2026-11-12: the setup step `baktfold_labels` streams InterPro 110.0's `protein2ipr.dat.gz` once, filtered to the 3,662,024 accessions the installed Baktfold database names, with `entry.list` and Pfam 38.2's clans; explicit-only; verified on the real 13.3 GB file (41 minutes, rebuilt a second time from a local copy with identical tables) and on the unit tier; the study's coverage and chosen setting re-measured with the new tables: AFDBClusters targets with a unit 63.8 % (64.0 %), truth precision 0.990 (0.991), decoys 10 of 2,000 (11), dark representatives labelled 817 (828); split (b), the annotator, is not built; the unintegrated-signature loss (12 of the 828 labels) stays, a parquet route is noted below, no card)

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

## Outcome

**Built (2026-11-12, option B, explicit-only, `funsuite setup --tools baktfold_labels`).** `src/funsuite_bgc_np/baktfold_labels.py` (new), the resource `resources/baktfold_labels/expected_output.json`, the `SetupStep("baktfold_labels", requires=("baktfold",), explicit_only=True)` in `setup_tools.py` (`KNOWN_TOOLS`, `check_tool_health`, `bootstrap_tool`, `DEEP_SHA256_CHECKS`), the toolchain record, `tests/test_baktfold_labels.py` (73 tests on tiny synthetic inputs, 0.4 s) and the docs (`docs/setup_assets.md`, `installation.md`, `tools.md`, `tool_notes.md`, `data_dictionary.md` 19.D, `features_and_rules.md` X-16, `third_party_licenses.md`, `NOTICE`, `README.md`, `CHANGELOG.md`, `CLAUDE.md`). The name is `baktfold_labels` (asset root `third_party/baktfold_labels`, variable `FUNSUITE_BAKTFOLD_LABELS_DIR`).

**The release (the choice the card asked to state): InterPro 110.0 with Pfam 38.2, the three files of one release.** The installed InterProScan is InterPro 110.0 with Pfam 38.2, so the identifiers a dark protein is given are in the release of every other InterPro identifier of the same report; the study's truth labels (InterProScan rows) and its calibration were made with it, so the acceptance check compares like with like; InterPro keeps every release under `releases/<n>/` (`current_release` moves); `Pfam-A.clans.tsv.gz` of Pfam 38.2 equals the installed `pfam_a.dat` clans (30,134 families, 891 clans; its md5 is Pfam's own). InterPro 111.0 (5 November 2026) integrates Pfam 39.0 (30,134 to 53,275 signatures: 18,073 new Pfam signatures), so it would name families the installed Pfam 38.2 does not know and would need a new acceptance run; moving to it is a change of the pins of `baktfold_labels.INPUTS` only. The two small files are downloaded into the root (`inputs/`, pinned by sha256) and no installed InterProScan is required (the card's `requires` of `interproscan` is not needed).

**How a target gets its units.** AFDBClusters and Swiss-Prot: the UniProt accession in `AF-<acc>-F<n>-model_v6`. PDB chains: the UniProt entry in `baktfold.db`'s `pdb_chain` table (SIFTS is not used: it is not versioned, and its absence costs nothing, see below). CATH domains: the superfamily in `baktfold.db`'s `cath` table (no download). Units: `pf` and `ipf` (family level); `clan` (derived from `pf`: a family with no clan is its own clan), `cath` (`G3DSA:`), `ssf` (`SSF`) and `isf` (Homologous_superfamily entries) (superfamily level), exactly the units of the study (`a11lib.Labeler.units_from`), through `entry.list`'s entry types.

**Mechanics measured.** 13,345,597,962 bytes, md5 `abcd58e609b5973b7ef33971bc7c4f63` as the server states; 904,908,849 lines (65 GB uncompressed), sorted by accession; 11,835,052 lines of wanted accessions; 41 minutes and about 2 GB resident (3.6 minutes when the same file is read from disk). One connection of EBI's FTP gives about 1.5 MB/s (measured), so a single stream would take 2.5 hours and any break would lose it: the file is read as 16 MB `Range` requests over 8 connections (about 5 MB/s), each range retried 6 times and checked (206, `Content-Range`, length), the bytes put back in order and md5-checked at the end (`RangedReader`). Output: `target_units.tsv.gz` 35 MB (1,804,619 rows, 164 MB uncompressed), `units.tsv` 4.4 MB (81,939 rows), manifest last; the result is checked against `expected_output.json` (content hashes, row counts, the stream's line count and the accession set's hash): a second build from a local copy of the file (through `from_file`) reproduced it, the two tables byte for byte. 1,806,346 of the 3,662,024 accessions have a line, 1,804,619 have a unit (49.3 %), 1,727 have lines and no unit, 1,855,678 are in no line.

**Acceptance 1: coverage of the targets the study saw (113,360 AFDBClusters, 55,112 Swiss-Prot, 35,278 PDB, 27,085 CATH).**

| | study (UniProt cross-references, SIFTS) | new tables | both | study only | new only |
|---|---|---|---|---|---|
| AFDBClusters | 72,547 (64.0 %) | 72,293 (63.8 %) | 72,178 | 369 | 115 |
| Swiss-Prot | 55,066 (99.9 %) | 55,034 (99.9 %) | 55,034 | 32 | 0 |
| PDB | 31,525 (89.4 %) | 31,851 (90.3 %) | 31,329 | 196 | 522 |
| CATH | 27,085 (100 %) | 27,085 (100 %) | 27,085 | 0 | 0 |

The coverage the study had is kept. The 41,067 AFDBClusters targets without a unit are 41,052 accessions that are in no line of InterPro 110.0's file (UniProt has removed them since the AlphaFold release, the study's 30.5 % without a UniProt row) and 15 that have lines and no unit; 364 of the 369 the study labelled and these tables do not are also absent from the file (UniProt 2026_04 knows them, InterPro 110.0 does not). PDB is better without SIFTS (522 chains gain a unit through the UniProt route, 196 lose the one SIFTS gave), so SIFTS is not needed. The units differ in what InterPro integrated: on the AFDBClusters targets that have units in both, the new table has 37 % fewer CATH-Gene3D (56,645 against 90,272), 11 % fewer SUPERFAMILY (70,958 against 79,500), 3 % fewer Pfam (101,548 against 104,951) and 2.5 % fewer clan units, and 0.4 % more InterPro Family/Domain/Repeat and 0.9 % more Homologous_superfamily entries (probably the difference between the releases the two sources were made with; not investigated). `protein2ipr.dat` lists only integrated signatures; InterPro's own parquet export of all UniProtKB matches (`releases/110.0/parquet/`, 57 files) has no InterPro entry for 39.8 % of its CATH-Gene3D, 16.6 % of its SUPERFAMILY and 3.8 % of its Pfam matches, which is where the loss is.

**Acceptance 2: the chosen setting re-measured with these tables as the only label source** (the study's `p4_hits.py` and `p4_strata.py` copied to the scratch folder, the units of every target replaced; setting `{"level":"SF","dbs":"all4","e":0.001,"bits":150,"cov":0.3,"cons":0,"idr":"any","guard":[0.15,250]}`; the study's `G4_strata.txt` against the new `G4_strata_t786.txt`):

| | study | new tables |
|---|---|---|
| Truth precision, superfamily level | 0.991 [0.986-0.994] (n = 2,265) | 0.990 [0.985-0.994] (n = 2,266) |
| Truth recall | 0.903 | 0.903 |
| Decoys labelled | 11 of 2,000 (0.55 %) | 10 of 2,000 (0.50 %) |
| Dark representatives labelled | 828 of 4,997 (16.6 %) | 817 (16.3 %) |
| Dark genes labelled | 1,526 (17.2 %) | 1,509 (17.0 %) |
| Weak-model genes labelled / supported | 8.9 % / 20.7 % | 8.6 % / 20.6 % |
| Winning database of the dark labels | AFDBClusters 743, Swiss-Prot 47, PDB 17, CATH 21 | 727, 50, 19, 21 |
| Captains labelled | 37 | 37 |
| Representatives on 3 or more Starships | 130 | 129 |
| Family-level twin: precision, decoys, dark labelled | 0.978, 10, 784 | 0.978, 10, 784 |

**The new tables do not move precision or the decoys, and cost 11 of the 828 dark labels (1.3 %).** Of the 828, 816 are labelled again (523 with the same unit set, the others with a subset: fewer cath/ssf units); the 12 that are not had only a CATH (7), SUPERFAMILY (4) or clan (1) label from a unit InterPro did not integrate; 1 new label appears. The setting holds on these numbers; whether 11 labels justify a second source is the user's call.

**Not done, noted.** (1) The unintegrated CATH-Gene3D and SUPERFAMILY matches could be had from InterPro's parquet export (57 files, 14 GB; columns `protein_accession`, `match_accession`, `match_database`, `interpro_accession`, `interpro_type`: the entry columns are null for an unintegrated match, and the entry type is in the file) read by column ranges; it needs `pyarrow`, a dependency the root environment does not have, and it is not the user's option B. The gain would be at most the 12 labels. (2) The run-time reader loads the table by one pass over the gzip (about 5 s for 200,000 targets); split (b) may prefer an index. (3) Whether the default setup includes this step is decided again with split (b). (4) Licence: CC0 for InterPro and Pfam data, recorded in `docs/third_party_licenses.md` and `NOTICE`; the SUPERFAMILY and CATH-Gene3D identifiers in the table are flagged for the public-release review (board decision 13).

**Scratch files for split (b)** (not committed): `$SCRATCH/t786-work/labels_root/` (the installed tables), `labels.pkl` (the units of the 230,835 targets the study saw), `a11copy/` (the copied scripts and the new `hits.pkl`, strata and records) and `compare_targets.txt`.
