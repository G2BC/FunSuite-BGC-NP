# T562 · Protein evidence sets: OrthoDB v13.0 Pezizomycotina partition, the light set (MIBiG Ascomycota filter), MetaEuk target database

**Status:** done (branch `t562-step0-evidence-sets-orthodb`, 2026-10-29; built from the official OrthoDB files in 59 min: 16,547,483 records of 1,425 organisms, 8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494` (the card's acceptance), the light set (42,385 proteins) and the MetaEuk 7.bba0d80 database (9,483,113,338 bytes, 31.5 s); verified: `tests/test_evidence_sets.py` (111 unit tests, 1 integration against the real partition), the unit tier (8,460 passed), ruff 0, `snakemake -n`, snakefmt, `npm --prefix web test`, `funsuite setup --check-only` on the three tools against the scratch roots; NOT verified: `funsuite setup` itself (every step was run through its own function against scratch roots, `funsuite setup --check-only` against them), the linux-64 builds of the MetaEuk environment (bioconda lists them; not solved or built here; the osx-arm64 environment was created from the spec and runs), a MetaEuk search of a real Starship on the full database beyond the 100 kb timing below)

**Feature:** Step 0 · Gene Prediction · lane Evidence

Setup + data · effort L · depends on: T545 (decided), T561 (N4, N5), T548 (setup pattern)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user decided on 2026-10-29 that Step 0's protein evidence includes an OrthoDB Pezizomycotina subset of the latest
release. OrthoDB v13.0 is current on 2026-10-29. MetaEuk and miniprot read the same sets, so setup builds them once.

## Evidence

**Official files**, from `https://data.orthodb.org/v13/download/odb_data_dump/` (md5 from Claude Science's download,
2026-10-25):

| File | Bytes | md5 |
| --- | --- | --- |
| `odb13v0_aa_fasta.gz` | 39,201,798,719 | `845271a4638ac3ca784c568af19a8e21` |
| `odb13v0_levels.tab.gz` | 15,904 | `ac4b09d17eb004448fcb143795f94b85` |
| `odb13v0_level2species.tab.gz` | 245,246 | `252399ef8a288daf9a7714bc0342b2f6` |
| `odb13v0_species.tab.gz` | 827,322 | `3ff52b9ca398d5749c248c617be353a6` |
| `README.txt` | 3,519 | `ef566ab09cd88d0bb6ba33ec87ab5318` |

**The selection.**

- A record is kept when the second whitespace-separated header field (the OrthoDB organism id) is in the organism list.
  Header and sequence lines are copied verbatim, the rule of `tomasbruna/orthodb-clades` `selectClade.py` (commit
  `3163c23`).
- The organism list comes from current NCBI lineage, because 147538 is not an OrthoDB v13 level.

**The result:**

- 1,425 organisms; 16,547,483 of 164,066,413 records; 7,815,867,604 residues;
- 8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494`;
- non-standard residue codes in 40,929 records (X), 238 (B), 156 (J) and 85 (Z).

**Light set:** refhits Swiss-Prot Fungi 2026_03 (38,451 entries) and the MIBiG 5.0rc1 fungal build (T491). The user's rule
of 2026-10-25 filters MIBiG gene-prediction evidence to Ascomycota.

**Licences:** OrthoDB data CC-BY-4.0; UniProtKB CC-BY-4.0; MIBiG as recorded by T491.

## Task

1. **Organism list.** Commit `src/funsuite_bgc_np/data/gene_prediction/odb13_pezizomycotina_organisms.txt` (1,425 ids). It is
   delivered in this pack as `gene_prediction_pack_2026-10-29/data/odb13_pezizomycotina_organisms.txt` (sha256
   `f0d1faf5f41b6b29186016818e16bbb918eb1707a7dd9428637bd68c0266800f`), with the lineage table T566 needs, and a README. The README says how the list was made and that FunSuite
   does not re-select from the NCBI taxonomy (T561 N4 A).
2. **`bootstrap_orthodb_pezizomycotina`** in `setup_tools.py`, a default tool:
   - download the five files and check every md5;
   - stream the selection (no full decompression on disk) and verify the record count, organism count and output md5;
   - keep `third_party/orthodb/v13.0/Pezizomycotina_odb13.fa`, and remove the 39.2 GB download after a verified build
     unless `--keep-source` is given;
   - `--from-file PATH` registers an existing partition after an md5 check, with no download;
   - check free disk space before the download, and fail loudly when it is short.
3. **Light-set export** from the refhits builds through `refhits_db`'s own helpers.
   - Check that the MIBiG build carries each entry's taxonomy. If it does not, stop and ask; never infer it.
   - Filter MIBiG to Ascomycota (taxid 4890). Swiss-Prot Fungi stays whole.
4. **MetaEuk target database.**
   - `createdb` over the light set + partition. Read MetaEuk 7's documentation for the right subcommands and whether a
     precomputed index helps a small query; this card does not fix them.
   - Record the bytes and the build time.
5. **Residues:** check, at the pinned versions, how MetaEuk and miniprot treat B, J, Z and X. If either fails on them,
   record the rule applied and its count; never drop records silently.
6. **Provenance in the report** (T547): release (v13.0), file md5s, organism-list sha256, record counts, the light-set
   release and filter, and the MetaEuk database build. Add `NOTICE` and `docs/third_party_licenses.md` entries, with the
   OrthoDB attribution (Tegenfeldt et al. 2025, online 2024; doi:10.1093/nar/gkae987).

## Files

`src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/data/gene_prediction/odb13_pezizomycotina_organisms.txt` (+ README) ·
`src/funsuite_bgc_np/gene_prediction/evidence_sets.py` · `src/funsuite_bgc_np/defaults.py` · `NOTICE` · `docs/third_party_licenses.md` ·
`docs/gene_prediction.md` §4 · `tests/test_evidence_sets.py`

## Verify

```bash
funsuite setup --tools orthodb-pezizomycotina --from-file /path/to/Pezizomycotina_odb13.fa
python -m pytest tests/test_evidence_sets.py -q
```

## Acceptance

- A build from the official files reproduces md5 `b5c7a3ed8ab185401e76dc6c11089494` (16,547,483 records, 1,425 organisms).
- `--from-file` refuses a file with any other md5.
- The MIBiG Ascomycota filter is tested on a 3-entry fixture.

Commit: `feat(gene-prediction): OrthoDB v13.0 Pezizomycotina partition and Step 0 evidence sets (T562)`

## Outcome

Built on 2026-10-29 from `origin/main` `863ce40f` (T548 merged).

**Design choice that differs from the card: the archive is never stored.** The card says to download the 39.2 GB archive, build, then remove
it. `bootstrap_orthodb_pezizomycotina` streams the HTTP body of `odb13v0_aa_fasta.gz` through the md5 of the compressed bytes, the gunzip and the
selection in ONE pass (`evidence_sets.select_from_stream`), so a setup needs the partition (8.27 GB), the MetaEuk database (9.5 GB) and a margin
(`disk_problem`), not 39.2 GB more. Why: the user's own disk is shared with long jobs, and the archive is only ever read once. The cost is that a
broken stream cannot resume (the md5 and the inflater cannot restart in the middle), so it starts again, at most
`orthodb_stream_attempts` (3) times. `--keep-source` stores the archive (resumable with `Range`, md5-checked on its own) and selects from the file;
`--from-file PATH` registers an existing partition after its size and md5 match and downloads nothing. On any difference from the pins
(archive md5, 164,066,413 scanned records, 16,547,483 kept, 1,425 organisms, 7,815,867,604 residues, 8,269,117,541 bytes, partition md5, the
census of X, B, J and Z records) the partition is deleted and setup fails. The free space is checked before the download and watched during it.

**The real build (scratch roots, `FUNSUITE_ORTHODB_DIR` / `FUNSUITE_GENE_EVIDENCE_DIR` under the card's scratchpad, never the main checkout's `third_party/`)**

| | |
| --- | --- |
| Official files, md5 | `odb13v0_aa_fasta.gz` 39,201,798,719 bytes `845271a4638ac3ca784c568af19a8e21`; `odb13v0_levels.tab.gz` 15,904 `ac4b09d17eb004448fcb143795f94b85`; `odb13v0_level2species.tab.gz` 245,246 `252399ef8a288daf9a7714bc0342b2f6`; `odb13v0_species.tab.gz` 827,322 `3ff52b9ca398d5749c248c617be353a6`; `README.txt` 3,519 `ef566ab09cd88d0bb6ba33ec87ab5318` (all reproduced) |
| Partition | 16,547,483 of 164,066,413 records, 1,425 organisms, 7,815,867,604 residues, **8,269,117,541 bytes, md5 `b5c7a3ed8ab185401e76dc6c11089494`**, sha256 `b962d839575d9b1d4730d87760676cbbd3aa63a7e869220a7abfa323fbdb1c0d` (now pinned for the deep check); records with X 40,929, B 238, J 156, Z 85; the archive is one gzip member |
| Time | 59 min (3,513 s) streaming at about 10 MB/s; one core at 8 to 24 %; 310 MB resident |
| Light set | 42,385 proteins: Swiss-Prot Fungi 2026_03 whole (38,451) and MIBiG 5.0rc1 (pre-release) Ascomycota (3,934 of 4,273 proteins; 426 of 451 entries; 224 taxa kept, 21 left out). Left out: Basidiomycota 324 proteins and 15 proteins of "fungal sp. ATCC 74256" (taxid 1729595, unclassified Fungi, no phylum in the pinned NCBI Taxonomy: not inferred) |
| MIBiG taxonomy check | the refhits MIBiG build carries each protein's `taxon_id` (the entry's NCBI taxid as MIBiG records it): 0 of 4,273 proteins without one; every taxid resolves in the pinned taxonomy (`taxdmp_2026-10-01`); nothing is inferred, a missing or unresolved one stops the build |
| MetaEuk database | `metaeuk createdb light_set.faa Pezizomycotina_odb13.fa targetDB --dbtype 1`: **9,483,113,338 bytes** (`targetDB` 7,871,448,339; `_h` 437,110,853; `_h.index` 349,628,027; `.index` 385,188,941; `.lookup` 439,737,128), **31.5 s** (one thread: `createdb` has no thread option), 37.8 s for the whole `gene_evidence` step; lookup file 0 = 42,385 light-set proteins, file 1 = 16,547,483 partition proteins |

**What each task item did**

1. **Organism list**: `src/funsuite_bgc_np/resources/gene_prediction/` (not the removed `data/` of T65), the 1,425 ids (sha256 `f0d1faf5...`), their lineage table for T566
   (sha256 `73fa0ad8...`) and a README with the OrthoDB attribution and the statement that FunSuite never re-selects from the taxonomy; the sha256 of both is pinned in code.
2. **`bootstrap_orthodb_pezizomycotina`**: setup tool `orthodb_pezizomycotina` (also spelt `orthodb-pezizomycotina`), default, root `FUNSUITE_ORTHODB_DIR` (`third_party/orthodb`),
   `funsuite setup --from-file PATH --keep-source` and `funsuite bootstrap-orthodb-pezizomycotina`.
3. **Light set**: `export_light_set` through `refhits_db`'s helpers; the MIBiG filter (`select_mibig_ascomycota`) is tested on a 3-entry fixture (an Aspergillus entry, a
   Basidiomycete, a Fusarium entry).
4. **MetaEuk target database**: setup tool `gene_evidence` (requires `orthodb_pezizomycotina`, `refhits`, `taxdump`, `metaeuk`), root `FUNSUITE_GENE_EVIDENCE_DIR`; no card created a MetaEuk
   environment, so this one adds `workflow/envs/metaeuk.yaml` (`funsuite-metaeuk`, bioconda `metaeuk=7.bba0d80`, the latest, U28), the setup tool `metaeuk`, `FUNSUITE_METAEUK_ENV` and
   `gene_prediction/metaeuk.py` (pre-flight, `createdb`); T563 reuses them. Subcommands read in `metaeuk createdb -h`, `createindex -h`, `easy-predict -h` and the README of the pinned release.
   **The index question: a precomputed index helps a small query and is not built.** On a 1 GB subset of the partition (1,997,471 proteins), `metaeuk createindex` wrote 8.35 GB (8.8 times
   the database; about 83 GB for the whole partition, more than the disk and memory this runs on), and `predictexons` then used it (`Index version: 16`): a 100 kb query took 5.5 s against
   56.4 s without it (4 threads, 7.3 and 7.2 GB resident), with byte-identical predictions. Baseline without the index on the real database: a 100 kb fragment of Af293 (NC_007194.1, 1.0 to 1.1 Mb) took 824 s wall (1,697 CPU-s, 4 threads, `--split-memory-limit 5G`, 6.5 GB peak, 34 predictions, about 20 target splits); T563 measures the Starships and chooses the limit. Setup builds no index.
5. **Residues** (B, J, Z, X): no failure and no record dropped by either tool, so no rule is applied. MetaEuk (MMseqs2's `SubstitutionMatrix::setupLetterMapping`): B as D, J as L, Z as E,
   U, O, X and anything else as X; `createdb` stores the bytes as given. miniprot 0.18-r281 (`ns_tab_aa20`): every letter outside `ARNDCQEGHILKMFPSTWYV*` is the ambiguous X. Checked on a synthetic
   target (60 of 300 residues among B, J, Z, X, U, O: found by both) and on 30 real records of the partition holding B, J, Z or X (all 30 found themselves in a MetaEuk self-search at identity 1.0
   and aligned by miniprot at identity 0.9925 or more). The census (records holding each code) is in the manifest.
6. **Provenance**: `evidence_records()` builds the three `EvidenceSetRecord` of `GenePredictionReport.evidence` (T547) from the manifests; `NOTICE` and `docs/third_party_licenses.md`
   (§3.1, §3.3, §3.4) carry OrthoDB (CC-BY-4.0, Tegenfeldt et al. 2025, doi:10.1093/nar/gkae987), MetaEuk (GPL-3.0, separate process) and orthodb-clades (no licence: only the rule is used).

**Other changes.** `TOOL_DEFAULTS["gene_prediction"]` gains the numbers above and its `policy_version` moves 1.0.0 to 1.1.0 (the test reports of T547 follow the defaults now, and the web golden
`genePrediction.report.json` was regenerated: four version strings). `_expand_setup_name` reads a dash as an underscore. The strategies' required tools (`STRATEGY_TOOLS`) are not changed: the search
that needs `metaeuk` and `gene_evidence` is T563's.

**Not verified:** `funsuite setup` itself (each step was run through its own function; `funsuite setup --check-only` was run against the scratch roots); the linux-64 build of the MetaEuk
environment (listed by bioconda, not solved or built here; the osx-arm64 environment was created from the spec); a MetaEuk search of a real Starship or of the largest one (SSB002339.1) on the full database; MetaEuk on Intel macOS.

**For the user:** `funsuite setup --tools metaeuk,orthodb-pezizomycotina,gene_evidence` (about an hour on a 10 MB/s line; 39.2 GB read, 8.27 GB and 9.5 GB kept), or, with a partition you already have,
`funsuite setup --tools orthodb-pezizomycotina,metaeuk,gene_evidence --from-file /path/to/Pezizomycotina_odb13.fa`; then `funsuite setup --check-only --tools metaeuk,orthodb-pezizomycotina,gene_evidence`.
