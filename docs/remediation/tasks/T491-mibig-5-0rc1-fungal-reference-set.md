# T491 · MIBiG 5.0rc1 (pre-release) fungal reference set for `reference_homology`

**Status:** todo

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
