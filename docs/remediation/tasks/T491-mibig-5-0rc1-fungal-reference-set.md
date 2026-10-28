# T491 · MIBiG 5.0rc1 (pre-release) fungal reference set for `reference_homology`

**Status:** done (branch `t491-mibig-5-fungal-reference-set`, off `t490-swissprot-per-ec-evidence-ko-xrefs`, this commit; verified: the real rebuild into a scratch asset root (452 entries, 3,999 + 274 proteins, accepted by the committed manifest), the live refusal of an altered manifest, `funsuite setup --check-only --tools refhits`, the Af293 A/B on a clone of `results/GCF_000002655.1`, the unit tier; not verified: `funsuite setup` in the main checkout, a live Snakemake job, the web, NCBI's registration of tool and email, the licence of the 5.0rc1 archive)

**Feature:** BGC Annotate · `reference_homology` (T270) · annotation pack 2026-10-28, lane MIBiG, position 1

Python · effort L · depends on: T458 (taxdump, done) · prerequisite of T480 · related: T444 (MIBiG 5 bullet), T439 (retired entries) ·
spec §17, §9 · comparison rows C17, A20

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U4** MIBiG moves to MIBiG 5 (today 5.0rc1, a pre-release, flagged as such under the latest-release rule). Its reference protein set covers **fungal entries** (NCBI taxid 4751 in the lineage).
- **U5** The Swiss-Prot reference set stays **Swiss-Prot Fungi** (UniProt's fungal division). A brief Ascomycota-only instruction of the same day was withdrawn by the user; scope = Fungi for Swiss-Prot and MIBiG 5.
- Decision 56 stands: MIBiG 5 goes into FunSuite's own `refhits`; the KnownClusterBlast route keeps antiSMASH's bundled MIBiG 4.0 until antiSMASH ships 5.0 data. Record `kcb_data_version` and `refhits_mibig_release` separately. Retired entries are indexed with their status, as `weak_similarity` only (T439).
- The latest-release rule applies: 5.0rc1 is the newest MIBiG 5 file. It is used and flagged `5.0rc1 (pre-release)` in every version string. Re-pin when 5.0 final is published.

## Why this card exists

- Under MIBiG 4.0 the gliotoxin entry BGC0000361 is retired, so the Af293 gliotoxin BGC (BGC_044) gets a 2-gene sesterfisherol reference at "100%". MIBiG 5.0rc1 has BGC0003307 "Gliotoxin" active.
- **What exists upstream** (server listing read 2026-10-28):
  - for 5.0: only `mibig_json_5.0rc1.tar.bz2` (701,537 bytes, Last-Modified 2026-09-21, md5 `6fac5c0887854baca0f459b3e922a3bf`), with no protein FASTA and no GenBank archive;
  - for 4.0: `mibig_prot_seqs_4.0.fasta` (md5 `1dd73356e63d6ba3507f9199cfd22e1c`) and `mibig_gbk_4.0.tar.gz`.
- **Measured by Claude Science on 2026-10-28** from the archive, with lineages from the pinned taxdump 2026-10-01:

  | MIBiG 5.0rc1 | Entries |
  | --- | --- |
  | all | 3,173 |
  | active | 2,598 |
  | active, fungal (taxid 4751 in lineage) | **452** (427 Ascomycota, 25 other fungi) |
  | pending, fungal | 60 |
  | retired, fungal | 125 |
  | active fungal with loci identical to 4.0 | 423 → **3,999 proteins** from the 4.0 FASTA |
  | active fungal, new (26) or locus changed (3) | **29** → NCBI nuccore translations (279 proteins in the *R. edulis* build of 2026-10-26) |

- The *R. edulis* comparison (Methods Report v2 §19) built the same set for its 427 Ascomycota entries. It had 3,949 proteins and found 0 extra translations in the JSON's embedded `to_add` field.
- **Effect of the fungal scope.** Non-fungal MIBiG entries leave `reference_homology`; the current build holds 35,974 non-fungal and 4,033 fungal MIBiG 4.0 proteins. The KnownClusterBlast route (all taxa, MIBiG 4.0) is unchanged.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **C17 · MIBiG release: 4.0 (retired gliotoxin) vs 5.0rc1 pre-release.** FunSuite today: KCB uses antiSMASH's bundled 4.0 (data_version recorded on rows); reference_homology uses MIBiG 4.0 (Zenodo 14835872, v4.0.1, active entries only). The spec knows gliotoxin's entry was retired (GliT's P6 resistance label is lost).
  Measured: Read here: R. edulis databases/mibig_5.0rc1. BGC0000361 (gliotoxin, A. fumigatus Af293) has status "retired" in MIBiG 4.0 JSON (reason "Entry is spread over multiple contigs"). BGC0003307 "Gliotoxin" (Af293) is "active" in 5.0rc1. FunSuite's KCB 4.0 clusters.txt has 0 gliotoxin entries (2,432 references).
  Code: src/funsuite_bgc_np/refhits_db.py:8; src/funsuite_bgc_np/refhits_db.py:155-177; src/funsuite_bgc_np/refhits_db.py:407-437; third_party/antismash/databases/knownclusterblast/4.0/clusters.txt; docs/bgc_annotate.md:2152; docs/bgc_annotate.md:2958
- **A20 · MIBiG reference release.** FunSuite today: reference_homology pins MIBiG 4.0 (Zenodo 4.0.1): active entries, experimental when a gene function carries an evidence method. The spec notes gliotoxin's entry was retired in 4.0, which removes GliT's P6 label.
  Measured: Not measured for FunSuite. Whether 5.0rc1 restores gliotoxin or changes the experimental flags of fungal entries was not verified.
  Code: docs/bgc_annotate.md:1897; src/funsuite_bgc_np/refhits_db.py:386-405; src/funsuite_bgc_np/refhits_db.py:440-463; docs/bgc_annotate.md:2955-2958

## Task

1. **Pins.** The 5.0rc1 JSON archive (size + sha256 measured at implementation; md5 above for the record) and the 4.0 protein FASTA (already pinned).
2. **Entry selection.** Status `active` and taxonomy `ncbiTaxId` whose lineage (taxdump T458, merged taxids resolved) contains 4751.
   - Pending entries are excluded.
   - Retired fungal entries follow T439/decision 56 when T439 has landed (indexed with status, `weak_similarity` only); otherwise they are excluded and counted.
   - Check the 5.0 JSON schema against the 4.0 parser (`refhits_db.py` about lines 440–475: `status`, `taxonomy`, `compounds`, gene annotations), and write the differences into the Outcome.
3. **Proteins.**
   - An entry whose loci (accession.version plus coordinates) equal 4.0's takes its proteins from the 4.0 FASTA.
   - The others are translated from NCBI nuccore records fetched **at setup only**: E-utilities `efetch` (`db=nuccore`, `rettype=gbwithparts`), at most 3 requests/s, following NCBI's usage policy. Translate only the CDS within the entry's locus coordinates, with the shared `genome_io` translator (`codon_start`, `transl_table`).
4. **Pinning by content.**
   - A maintainer script `resources/refhits/build_mibig5_manifest.py` writes a committed manifest `resources/refhits/mibig_5.0rc1_fungi.tsv`: entry, entry version, accession.version, coordinates, protein count, and sha256 of the entry's sorted protein sequences.
   - `funsuite setup` rebuilds and refuses on any mismatch.
   - The built FASTA's size and sha256 go into the refhits manifest.
5. **Version strings.** Record `db_version: 5.0rc1 (pre-release)` and `refhits_mibig_release: 5.0rc1` beside `kcb_data_version: 4.0` in the tool runs and the report.
6. **Leakage.** Apply the T264 leakage list and its ≥ 95% neighbours to the new build, and rebuild the benchmark database.
7. **Regression.** Report:
   - the Af293 BGC_044 genes (gliP AFUA_6G09660 and the others) hitting BGC0003307 proteins;
   - the `ref_hit` rows lost with the non-fungal MIBiG entries.
8. **Refresh procedure.** When MIBiG 5.0 final appears with a protein FASTA, re-pin to it (data bump) and drop the NCBI step for every entry the FASTA covers.

## Files

`src/funsuite_bgc_np/refhits_db.py` · `src/funsuite_bgc_np/resources/refhits/build_mibig5_manifest.py` ·
`src/funsuite_bgc_np/resources/refhits/mibig_5.0rc1_fungi.tsv` · `src/funsuite_bgc_np/setup_tools.py` · `tests/test_refhits_db.py` ·
`tests/fixtures/refhits/` (two synthetic 5.0 JSON entries, one unchanged, one new) · `docs/bgc_annotate.md` §9, §17 ·
`docs/third_party_licenses.md` (MIBiG CC BY 4.0; NCBI's data-usage statement) · `README.md`

## Verify

```bash
funsuite setup --tools refhits && funsuite setup --check-only --tools refhits
python -m pytest tests/test_refhits_db.py -q
```

## Acceptance

- 452 active fungal entries, 3,999 proteins from the 4.0 FASTA plus the NCBI translations of 29 entries, or the Outcome explains the difference.
- BGC0003307 (gliotoxin) is in the build.

Commit: `feat(refhits): MIBiG 5.0rc1 fungal reference set built at setup (T491)`


## Outcome

### What was built

- `src/funsuite_bgc_np/refhits_db.py` (builder version 4): the MIBiG source is now `MIBIG_JSON_5` (`mibig_json_5.0rc1.tar.bz2`, **701,537 bytes,
  md5 `6fac5c0887854baca0f459b3e922a3bf` (the card's, checked), sha256 `a808260291d8c7f2b097a2facbd085615cea6db17996eac656306c80bc2316fc`**, measured
  2026-10-28) with the 4.0 JSON (the loci) and the 4.0 protein FASTA (the gold set's pins); the 4.0 GenBank archive (83 MB) is no longer
  downloaded. `read_mibig` selects the active entries with Fungi (taxid 4751) in the lineage of the entry's taxon in the pinned NCBI Taxonomy;
  an entry with 4.0's loci takes its proteins from the 4.0 FASTA, the others from NCBI (`ncbi_nuccore.py`, new): `efetch` of
  `gbwithparts` with `seq_start`/`seq_stop`, at most 3 requests a second (0.4 s apart, also with an API key), `tool=FunSuite-BGC-NP`, only
  the CDS wholly inside the locus, translated by `genome_io.derive_cds_translation` and checked against the record's own `/translation`.
  `MibigInputs`, `MibigContentMismatch`, the content manifest I/O (`content_manifest_text`, `read_content_manifest`, `content_differences`)
  and the pre-flight checks of the manifest's content sha256 and of the taxonomy archive's sha256 are in the same file.
- `resources/refhits/build_mibig5_manifest.py` (maintainer script, `--check`) and the committed `resources/refhits/mibig_5.0rc1_fungi.tsv`
  (452 lines: entry, version, loci, NCBI record, route, protein count, sha256 of the sorted sequences).
- `setup_tools.py`: `SetupStep("refhits", requires=("taxdump",), helpers=("mibig_blast",))` (`setup_plan` puts `taxdump` first; `--check-only` prints
  "Installation order: taxdump -> refhits"); the docstring of `required_tools_for_step` says what the `refhits` pre-flight checks (see *Decisions*).
- `bgc_annotate/refhits.py`: `refhits_mibig_release` `5.0rc1`, `refhits_mibig_release_status` `pre-release` and a note in the annotator's parameters (cache key)
  and summary, apart from KnownClusterBlast's `data_version`, which the KnownClusterBlast rows keep on their own database record; `db_version`
  of the MIBiG tool-run database is `5.0rc1 (pre-release)`. No row rule changed (`ROWS_VERSION` stays 3).
- Tests: `tests/test_refhits_db.py` (39), `tests/refhits_mibig_testkit.py`, `tests/fixtures/refhits/` (six real 5.0rc1 entries, three real NCBI records; README);
  `test_annotation_refhits.py` and `test_refhits_ec_evidence.py` follow the new source; `diamond_mibig.tsv` and `refs/mibig.refs.tsv` of
  `tests/fixtures/annotation/reference_homology/` were regenerated from the new database (the other three tables are byte for byte the same).
  Docs: `docs/bgc_annotate.md` §17 (table row, item 12), README, CLAUDE.md, NOTICE, `docs/third_party_licenses.md`, `config/config.yaml`, the `refhits` help.

### Numbers (Acceptance)

Rebuilt into `$SCRATCH/T491/refhits` by calling `bootstrap_refhits` (never `funsuite setup`; 182 s, DIAMOND 2.2.8, taxonomy of the main checkout's
`third_party/taxdump` read only):

| MIBiG 5.0rc1 | entries |
| --- | --- |
| all | 3,173 (2,598 active, 376 retired, 199 pending) |
| **active, fungal** | **452** |
| pending / retired, fungal (left out, counted) | 60 / 125 |
| other taxa (any status) | 2,536 (2,146 active) |
| proteins from the MIBiG 4.0 FASTA | **423 entries, 3,999 proteins** (BGC0002224 has none in that FASTA) |
| proteins from NCBI nuccore | **29 entries, 274 proteins** (26 new + 3 whose locus changed); 29 requests; 1 CDS cut by the locus boundary left out (BGC0003272) |
| **database** | **4,273 proteins** (the 4.0 build held 40,007: 4,033 fungal); 122 experimental (126 fungal in the 4.0 build) |
| benchmark | 4,110 of 4,273 kept: 158 leakage proteins + 5 neighbours left out (was 158 + 3); all 167 leakage proteins found (`leakage_not_found` empty) |

BGC0003307 (gliotoxin) is in the build: 12 proteins (`AY838877.1:1-27768`, gliZ ... gliT). The other three databases are byte for byte
what builder 3 gave (same FASTA and metadata sha256 apart from the keys T490 already added).

### The 5.0rc1 JSON against the 4.0 parser (card task 2)

The gene-annotation schema is the 4.0 one (`genes.annotations[*].functions[*].function.name/details` and `evidence[*].method`, the same four
methods; 2,453 functions in 5.0rc1 against 2,566, same seven categories). New top-level keys that nothing reads: `retirement_reasons` (376),
`see_also` (92), `comment` (183); `loci[*].evidence`, `completeness` and `quality` exist too. Differences that mattered: (1) 5.0rc1 names
**14 of the 29 NCBI-route accessions without a version** (NCBI serves the latest; the content manifest pins the version served and setup
fetches that one); (2) `location.from`/`to` of `0`/`0` means "no coordinates" (151 of the 452 entries have a 0 coordinate) and two entries of the archive have `from` 0 with
an end; (3) only 78 of the 452 entries carry a `genes` block at all, and BGC0003307 has none: **its proteins have names and no function, so
their hits are E3 at best** (GliT is not a MIBiG `Resistance/immunity` protein there: P6's label is not restored by the entry, A20); (4) 10 proteins
of BGC0000120 and BGC0001857 are `experimental` in 4.0 and not in 5.0rc1 (their gene functions changed); (5) `genes.to_add` (13 entries,
MIBiG's own translations) is not on the NCBI route: none of the 29 has it, and the build fails loudly if one does.

### The NCBI route against MIBiG 4.0's own FASTA (a check the card did not ask for)

22 unchanged entries (8 `0..0`, 14 with coordinates, a seeded sample) were fetched and translated with the same code: **20 give exactly the
4.0 FASTA's proteins**; BGC0000405 differs by one protein (4.0 keeps ABR12607.1, a CDS partial at the record's own end, which the strict
"wholly inside the locus" rule leaves out) and BGC0001906 is a `to_add` entry (not on this route). BGC0001857, one of the 29 (4.0 locus
`MK425157.1:1-28117`, 5.0rc1 `0..0`), reproduces its nine 4.0 proteins exactly. The unit test
`test_the_ncbi_route_reproduces_mibig_4_0s_own_proteins` repeats it on FmqA's cluster.

### Regression: Af293 (`results/GCF_000002655.1`, 1,066 genes, an APFS clone; the main tree untouched)

Base: T490's own run of the same tree (builder-3 databases, `$SCRATCH/T490/af293_branch`); branch: this code and the builder-4 databases. Every
heavy annotator's cache matched (0 chunks run, the guard that refuses to run one never fired), `reference_homology` (DIAMOND, 3 chunks) and
reconciliation ran; peak 1.07 GB.

- **Genes:** 0 of 1,066 differ in role, level, class, `reaction_class`, integrity, flags or conflicts (levels E1 31, E2 14, E3 984, E5 37 on both
  sides); 0 of 53 BGC summaries differ; `reconciliation_version` equal. What changes is 300 `summary` texts (the "N support items in M informative rows"
  counts) and 21 genes' `evidence_ids` (the MIBiG rows' ids hash their `db_version`): nothing else, once those are removed. `p450`: the housekeeping
  class of the 32 P450s is unchanged; three (GliC, GliF, AFUA_7G00290) gain a supporting reference.
- **Rows:** `reference_homology` 24,617 -> 23,123. MITE, Swiss-Prot and FunBGCs rows are identical (998, 9,314, 6,842). MIBiG 7,463 -> 5,969:
  4,622 kept (identity and score unchanged), **2,841 lost** and 1,347 gained. Lost: **2,690 with the non-fungal entries** (324 genes; 1,567 E4, 1,123 E3, none
  an E1 candidate; 61 of them on experimental references) and 151 with fungal ones (23 from the two entries whose locus changed, BGC0000088
  and BGC0001124; 128 from references still in the database, 126 of them displaced from the 25-target cap by better hits, the other 2 by DIAMOND's
  heuristic on a smaller database). Gained: E3 313, E4 1,034. MIBiG E1 candidates: 22 before and after (the same rows).
- **BGC_044 (`BGC_044_NC_007199.1`, 37 genes, the gliotoxin cluster):** 12 genes hit BGC0003307 at 93.4-100 % identity with both coverages 0.90-1.0
  (gliZ AFUA_6G09630 1.0, gliI 09640 0.958, gliJ 09650 0.977, **gliP AFUA_6G09660 0.995**, gliC 09670 1.0, gliM 09680 1.0, gliG 09690 0.934, gliK 09700, gliA 09710,
  gliN 09720 0.993, gliF 09730 0.996, gliT 09740 1.0), all **E3**: the entry records no gene function. In the base their best MIBiG hits were
  other organisms' proteins at 44-68 % (BGC0001609, BGC0000292 ...). Their roles and levels did not change (gliC stays E1 through Swiss-Prot).

### Decisions I made and open points

- **NCBI's usage policy** (read from NCBI's "A General Introduction to the E-utilities", Wayback copy of 2026-01-08, because ncbi.nlm.nih.gov answers a reCAPTCHA page):
  "no more than three URL requests per second"; `tool` a string with no internal spaces; `email` "a complete and valid e-mail address of the software developer and not
  that of a third-party end user"; "merely providing values for tool and email in requests is not sufficient ... these values must be registered with NCBI".
  The client sends `tool=FunSuite-BGC-NP` always and `email` / `api_key` only if the person running setup sets `FUNSUITE_NCBI_EMAIL` / `FUNSUITE_NCBI_API_KEY`;
  I did not use the user's address, and **nothing is registered**: the project has no developer address in `pyproject.toml`. A decision for the user:
  an address for the project and a mail to `eutilities@ncbi.nlm.nih.gov` with `tool` and `email` (29 requests per setup are far below the policy's "large job").
- **The 5.0rc1 archive states no licence**; I recorded CC BY 4.0 (MIBiG's licence for 4.0) as "to be confirmed when 5.0 final is published" in NOTICE and
  `docs/third_party_licenses.md`, flagged for decision 13's review.
- **Partial CDS:** only a CDS wholly inside the locus is translated (the card's words). MIBiG 4.0's FASTA also keeps a CDS partial at the record's own end
  (BGC0000405); one CDS of the 29 was left out for being cut (BGC0003272).
- **Retired fungal entries** are excluded and counted (T439 has not landed): `source_details.mibig_status` already exists for it.
- **The pre-flight and `taxdump`:** I read "`required_tools_for_step` must say what the pre-flight checks" as: `reference_homology` keeps `refhits` alone
  (the run never reads the taxonomy index), and the `refhits` pre-flight verifies the sha256 of the committed content manifest and of the taxonomy archive
  the scope was resolved with. If the user wants `taxdump` verified at run time too, it is one word in `ReferenceHomology.required_tools`.
- **Unversioned accessions** are fetched at the version the manifest pins, so a newer NCBI version cannot move the references silently; the maintainer script
  takes the latest and `--check` reports the drift.

### Checks

- `python -m pytest -m "not integration" -q` (this worktree's `src`): 6,349 passed, 115 deselected (the whole `tests/` tree, 3 min 35 s; the 39 tests of `test_refhits_db.py` are new, one test of `test_annotation_refhits.py` was replaced by them).
  `ruff check src workflow tests`: 0.
- `funsuite setup --check-only --tools refhits` (scratch asset root, main taxdump): "Installation order: taxdump -> refhits", both ready.
- Live refusal: the same build against a copy of the manifest with one hash and one count altered stopped with `MibigContentMismatch` naming both entries
  and installed nothing.
- `build_mibig5_manifest.py --check`: "is what the sources give today".
- The two integration tests of `tests/test_annotation_refhits.py` were not run here (they need the installed databases of the main checkout).

### Not done

- `funsuite setup --tools refhits` in the main checkout (**re-run it once: the pre-flight refuses builder version 3**; about 3-5 minutes, `taxdump` first), a live
  Snakemake or web job, the web (no field of the data contract moved: the qualifiers are free-form and `web/src` does not name them).
- T439 (retired entries as `weak_similarity`), T480 (this card is its prerequisite), the NCBI registration and the 5.0rc1 licence above.

### Run it

```bash
funsuite setup --tools refhits            # taxdump first, then the rebuild (builder version 4); then:
funsuite setup --check-only --tools refhits
python src/funsuite_bgc_np/resources/refhits/build_mibig5_manifest.py --cache <scratch>/mibig5_cache --check   # does today's MIBiG/NCBI still give the committed set?
funsuite refhits results/NC_007199.1      # the gliotoxin genes now hit BGC0003307
python -m pytest tests/test_refhits_db.py tests/test_annotation_refhits.py -q
```
