# T596 · Setup: curated BGC reference tables from MIBiG 5.0rc1 and FunBGCs (entries, retired entries, genes with positions, compounds, crosswalk)

**Status:** in progress (data explored in a scratch dir: the pinned MIBiG 5.0rc1 JSON, MIBiG 4.0 FASTA, proteins.csv and the funbgcex-data commit 8f01b431 tarball downloaded and checked; nothing built yet: curated_bgc module, setup step, tests, docs and the live check remain; pack id T585, renumbered at import; supersedes the audit's unwritten T439; decisions D-C3 and D-C8 of T608 apply)

**Feature:** setup · `refhits` / new asset `curated_bgc` · curated pack 2026-10-30, lane Curated

Python · effort L · depends on: T491 (MIBiG 5.0rc1 fungal set), T458 (pinned taxdump)

## Why this card exists

Setup already downloads `mibig_json_5.0rc1.tar.bz2` (sha256 `a8082602…16fc`) but `refhits_db` keeps per protein only the compound *names*; every other curated field is dropped. Measured on the 451 fungal accessions of `mibig.refs.tsv` (HEAD `1fc53d61`):

- 900 compounds, 806 with a SMILES (`structure`), 471 with a formula, 675 with database ids (NPAtlas 450, PubChem 333), 272 with curated `bioactivities`, 75 with curated `classes`; 148 entries (33 %) list more than one compound (up to 21).
- `biosynthesis.modules` in 102 entries (91 with curated A-domain substrates and their evidence), `biosynthesis.paths` in 10; `genes.annotations` with functions in 65 entries; `loci[].evidence` methods in 175 entries.
- `quality` is `questionable` for **all 451** fungal entries (also all 425 fungal entries of 4.0), so it carries no information for fungi.
- 376 entries are `retired`; 271 of them carry structures; most retirement reasons are technical ("validation failed" 113, "Missing gene annotations" 47, "spread over multiple contigs" 19). Af293's gliotoxin BGC0000361 (2 compounds, retired "spread over multiple contigs") and sartorypyrone BGC0002845 (8 compounds, "validation failed") are retired.

FunBGCs is used only as protein names (`refhits`) and as FunBGCeX's one-line "Similar BGC". Its data repository `ydmatsd/funbgcex-data` (MIT; last commit `8f01b431`, 2025-04-25) holds what FunSuite does not read: 800 per-cluster GenBank files (FBGC00001–FBGC00800; 5,630 CDS, every CDS with translation and strand, 96.2 % with an NCBI `protein_id`, 752 files with a `taxon:` db_xref, CDS count equal to `proteins.csv`'s `gene number` for 800/800) and `fungal_BGCs.xlsx` (representative metabolite, organism, PubMed id and DOI). The 72 entries FBGC00801–FBGC00872 exist only in `proteins.csv`; its protein order is collinear with the GenBank CDS order in 794 of the 800 checkable entries.

Three FunBGCs releases coexist and are not recorded together: FunBGCeX 1.0.1's bundled `proteins.csv` (871 FBGC), `refhits`' pin `654b43f` (872 FBGC, adds FBGC00872), and the data repository (800 GenBanks).

## Task

1. **`curated_bgc/mibig_entries.jsonl`** from the pinned JSON (no new download): per entry accession, version, status, `retirement_reasons`, completeness, quality (kept, documented as uninformative for fungi), taxonomy name and taxid, `loci` (accession, location, evidence methods and references), `biosynthesis` (classes, modules with A-domain substrates and evidence, paths), `genes.annotations` (id, name, product, functions with evidence), `compounds` (every field the schema has), and the protein ids that `mibig.faa` holds for the entry. Retired entries are written with their reasons and are never donors (T600).
2. **`curated_bgc/funbgcs_clusters.jsonl`**: setup downloads, at a pinned commit and sha256, `fungal_BGCs/FBGC/*.gb` and `fungal_BGCs.xlsx` from `ydmatsd/funbgcex-data` (MIT), and joins them with the pinned `proteins.csv`: per FBGC entry the metabolite, organism, taxid (`db_xref`), PMID, DOI, and per gene `PROT` id, curated protein name, gene symbol, NCBI `protein_id`, 1-based inclusive start/end, strand, order, and `position_basis` (`genbank` or `proteins_csv_order` for FBGC00801–FBGC00872). Sequence identity between the GenBank translation and `proteins.csv` is checked by hash; a mismatch is a setup failure.
3. **`curated_bgc/crosswalk.tsv`**: FunBGCs entry ↔ MIBiG entry (active and retired) by a setup-time DIAMOND search of the two pinned protein sets (identity ≥ 0.95, query and subject coverage ≥ 0.90, one-to-one per entry pair), with `relation` = `same_locus` (≥ 0.80 of both entries' genes) / `overlapping_locus` / `partial_overlap`. Measured with DIAMOND 2.2.8 on the active fungal set: 196 same-locus, 172 overlapping, 14 partial, 489 FBGC entries with no MIBiG counterpart; 349 of 451 fungal MIBiG entries have a same-locus or overlapping FunBGCs counterpart (359 including partial overlaps).
4. **Manifest**: the three FunBGCs releases (`funbgcex_bundled`, `refhits`, `data_repo`) and the MIBiG release (`5.0rc1`, flagged pre-release) recorded separately; sha256 of every file; pre-flight fails loudly on a missing or changed file.

## Acceptance

1. `mibig_entries.jsonl` holds 3,173 entries (2,598 active, 376 retired, 199 pending) and, for the fungal set, the counts above (900 compounds, 806 with SMILES, 102 entries with modules).
2. `funbgcs_clusters.jsonl` holds 872 FBGC entries, 800 with `position_basis: genbank`; FBGC00058 (gliotoxin) lists 12 genes from gliT to gliZ with protein ids AAW03299.1–AAW03310.1.
3. The crosswalk maps FBGC00058 to BGC0003307 (`same_locus`) and FBGC00287 (fumagillin/pseurotin) to BGC0001067 and BGC0001037 (`overlapping_locus`).
4. Offline re-run of setup from the cache gives identical sha256.

Verify: `python -m pytest -m "not integration" -q`; `funsuite setup --tools curated_bgc` once with network, then pre-flight offline.
