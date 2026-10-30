# T596 · Setup: curated BGC reference tables from MIBiG 5.0rc1 and FunBGCs (entries, retired entries, genes with positions, compounds, crosswalk)

**Status:** done (branch `t596-curated-bgc-reference-tables`, this commit; `funsuite setup --tools curated_bgc` built for real in a scratch asset root from the pinned MIBiG and FunBGCs sources and the host's `refhits` and `taxdump`: 3,173 MIBiG entries, 872 FunBGCs entries (800 with GenBank positions), 462 crosswalk pairs, every acceptance number reproduced or explained in the Outcome, an offline rebuild byte-identical; 93 new unit tests and one integration test pass, the whole unit suite passes but for one failure that is already on `origin/main`; **stayed open: the crosswalk of the retired entries (no pinned protein set holds their proteins: T609)**; the setup command was not run against the host's own `third_party/`, only `funsuite setup --check-only` was; pack id T585, renumbered at import; supersedes the audit's unwritten T439; decisions D-C3 and D-C8 of T608 apply)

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

## Outcome

Built on branch `t596-curated-bgc-reference-tables`. **Setup step `curated_bgc`** (`funsuite setup --tools curated_bgc`; requires `refhits` and `taxdump`, helper `mibig_blast` for DIAMOND; no env of its own), the typed reader `funsuite_bgc_np.curated_bgc` (`load_mibig_entries`, `load_funbgcs_clusters`, `load_crosswalk`, records in `curated_bgc/records.py`), formats in `docs/data_dictionary.md` §15, the asset root `FUNSUITE_CURATED_BGC_DIR` (default `third_party/curated_bgc`, README and CLAUDE.md tables, NOTICE and `docs/third_party_licenses.md` rows), `TOOL_DEFAULTS["curated_bgc"]` (the crosswalk thresholds, a `FIXED_SECTIONS` section) and the pre-flight (`check_tool_health("curated_bgc")`, also `funsuite setup --check-only`). **No pipeline step reads the tables** (a test fails if one imports the package).

### Design decisions

- **A root of its own, not `refhits`'**: the tables have their own pins, manifest and builder version; putting them in `third_party/refhits` would have moved `refhits_db.BUILDER_VERSION` (the annotators' cache key) and rebuilt four DIAMOND databases for a change to a table.
- **`refhits` deletes its downloads** once its databases are built (`build_databases` removes them), so this step fetches the two files it shares with `refhits` (the MIBiG 5.0rc1 JSON archive, 0.7 MB, and `proteins.csv`, 5.4 MB) again, with `refhits`' own `PinnedFile` objects (one place for each pin), and keeps them in `<root>/cache/`. That cache also holds the FunBGCs data-repository files, so **a rebuild is offline**: the same bytes (checked: all four files, manifest included).
- **FunBGCs data repository**: the 800 GenBank files, the spreadsheet and the LICENSE are pinned **per file** (size, sha256, git blob id) in `resources/curated_bgc/funbgcex_data_8f01b431.tsv`, written by the maintainer script `build_funbgcs_data_pins.py` (which also compares every blob id with GitHub's tree API for the commit). The commit's source archive (18 MB) is only the transport and is not pinned: GitHub does not promise the bytes of a generated archive, and the files of a commit never change.
- **Reads the installed `refhits`** for the two protein sets of the crosswalk (`mibig` and `funbgcs` FASTA and metadata, and `mibig.dmnd` as the DIAMOND database) and records the sha256 of those files in its manifest; a `refhits` rebuilt with other proteins makes the pre-flight ask for this step again. The FunBGCs sequences in the installed database are checked against the clusters' (`proteins.csv`) before searching.
- **Taxa**: MIBiG's taxid is resolved against the pinned taxonomy (`taxon.taxid_current`, `fungal`); a FunBGCs entry's taxid is the GenBank `taxon:` xref as written (752 entries). **The organism's name is not resolved at setup**: of 386 unique name matches against the pinned taxonomy, 57 named another taxon than the record's own.

### Deviations from the card text, and why

1. **"A mismatch is a setup failure"** between a GenBank translation and `proteins.csv`: on the pinned data **6 genes of 3 entries differ** (FBGC00069 vrtI, vrtB, vrtE; FBGC00123 g430; FBGC00307 sdnH, sdnN: different gene models, e.g. 413 against 324 residues), so a plain failure would make setup fail for ever. They are listed in `funbgcs.KNOWN_DIVERGENT_PROTEINS`, flagged `translation_agrees: false`, matched to the record by position and recorded in the manifest; **any other divergence, or a different number of CDS and rows, stops the build**. Two more proteins (FBGC00234 PROT002223, FBGC00491 PROT003826) hold an internal stop in both files: they agree, have no `sequence_key` and are not in `refhits`.
2. **The crosswalk covers active MIBiG entries only** ("active and retired" in the card): no pinned protein set holds a retired entry's proteins (MIBiG 4.0's FASTA holds none of the 125 fungal entries that 5.0rc1 retires; `refhits` indexes the active ones). Retired entries are in `mibig_entries.jsonl` with their reasons, compounds and structures and `donor: false`; their crosswalk is **T609** (todo: translate their loci from NCBI, as T491 does for the active ones).
3. **Search options**: `--max-target-seqs 0` (every hit) in place of the assessment's 5, so a protein that MIBiG holds in more than five entries reaches each of them; the best-partner counts are unchanged (196 / 172 / 14).

### Measured (real build, scratch asset root; MIBiG and FunBGCs downloaded from their pinned sources; `refhits` and `taxdump` read from the host's installation; DIAMOND 2.2.8, 4 threads, 10 s)

| Card number | Measured |
| :--- | :--- |
| 3,173 entries, 2,598 / 376 / 199 | 3,173; active 2,598, retired 376, pending 199 (all taxa; 637 fungal: 452 active, 125 retired, 60 pending) |
| fungal: 900 compounds, 806 SMILES | the 452 active fungal entries have 905 / 811; the **451 with proteins in `mibig.faa`** (the card's "fungal set": one active fungal entry has none) have **900 / 806**, 471 formulae, 272 compounds with bioactivities, 75 with classes, 148 entries with several compounds, **102 entries with modules** (91 with curated A-domain substrates, 85 of them with evidence), 10 with paths, 65 with gene annotations (31 with functions), 175 with locus evidence |
| "675 with database ids (NPAtlas 450, PubChem 333)" | NPAtlas 450 and PubChem 333 reproduce; **622** compounds hold at least one id (878 ids), not 675 |
| retired: 271 of 376 with structures; gliotoxin BGC0000361 retired with 2 compounds | 271 of 376; BGC0000361 has 2 compounds with structures; reasons `validation failed` 113, `Missing gene annotations` 47, `Entry is spread over multiple contigs` 19 as in the card; BGC0002845 has 11 compounds (the card says 8) |
| 872 FBGC entries, 800 `genbank` | **872, 800 `genbank` and 72 `proteins_csv_order`**; 6,112 genes, 5,630 with a position, 5,418 with an NCBI protein id, 2,168 with a symbol |
| FBGC00058: 12 genes gliT..gliZ, AAW03299.1 to AAW03310.1 | exactly (gliT 1..1063 on `-1`, gliZ 23848..25260 on `-1`) |
| crosswalk FBGC00058 -> BGC0003307 `same_locus` (12 of 12 genes); FBGC00287 -> BGC0001067 and BGC0001037 `overlapping_locus` | exactly (BGC0001067: 12 shared of 21 and 15; BGC0001037: 5 of 21 and 5) |
| best partner per FBGC entry: 196 same-locus, 172 overlapping, 14 partial, 489 with none | **196 / 172 / 14 and 490 with none**: the card's 871 entries are 872 here (FBGC00872); 462 pairs in all (205 / 207 / 50); 349 fungal MIBiG entries have a same-locus or overlapping partner (359 with partial) as in the assessment, 366 by any pair |
| offline re-run gives identical sha256 | yes: all four files, `manifest.json` included, rebuilt from `cache/` with a fetch that refuses every download, and a second independent build through `bootstrap_tool` into another directory with the real downloads, are byte-identical |

Sizes: `mibig_entries.jsonl` 6.2 MB, `funbgcs_clusters.jsonl` 3.3 MB, `crosswalk.tsv` 0.04 MB, `cache/` 40 MB. **The three FunBGCs releases** are recorded apart in the manifest; measured on this host, FunBGCeX 1.0.1's bundled `proteins.csv` has 6,106 rows and 871 entries of which **826 are FBGC (to FBGC00826) and 45 FPROT**: the assessment's "871 FBGC entries" for the bundle is the FBGC and FPROT entries together, and the bundle is recorded from that measurement, not read at setup.

### Verify

Whole unit suite (`python -m pytest -m "not integration" -q`, `PYTHONPATH=<worktree>/src`): **10,032 passed, 1 failed, 217 deselected** in 6 min 46 s; the one failure, `tests/test_gene_prediction_fixtures.py::TestTheMiningGolden::test_the_tools_read_the_genes_of_step_0_and_the_numbers_are_consistent`, fails the same way on a pristine `origin/main` (c513ea6c; its golden records `total_consolidated_bgcs` 1 since PR #429, T589's whole-Starship BGC, and the test still asserts 0): not this card's. `ruff check src workflow tests`: 0 findings. No workflow, web or contract file changed, so Snakemake, snakefmt and the web gates were not run.

`python -m pytest tests/test_curated_bgc.py -m "not integration"` (93 tests on the real MIBiG fixture of T491 and a synthetic FunBGCs repository written in the pinned layout; the one stand-in is the DIAMOND process) and, with the installation, the integration test `test_the_real_installation_has_the_numbers_of_the_card`. For the user: `funsuite setup --tools curated_bgc` (builds `taxdump` and `refhits` first when they are missing; about 25 MB downloaded, 15 seconds), then `funsuite setup --check-only --tools curated_bgc`.
