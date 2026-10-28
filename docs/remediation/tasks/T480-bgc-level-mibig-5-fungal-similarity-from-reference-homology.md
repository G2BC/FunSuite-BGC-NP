# T480 · BGC-level similarity to MIBiG 5.0rc1 fungal entries from the rows `reference_homology` already writes

**Status:** todo

**Feature:** BGC Annotate · reconciliation (BGC summary) · annotation pack 2026-10-28, lane MIBiG, position 3

Python · effort M · depends on: T491, T479 · spec §17, §23 (BGC summary) · comparison rows C15, C17

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U4** MIBiG moves to MIBiG 5 (today 5.0rc1, a pre-release, flagged as such under the latest-release rule). Its reference protein set covers **fungal entries** (NCBI taxid 4751 in the lineage).
- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.

## Why this card exists

- KnownClusterBlast stays on antiSMASH's bundled MIBiG 4.0 (decision 56), which has no gliotoxin.
- Once T491 lands, `reference_homology` holds gene-level hits to MIBiG 5.0rc1 fungal entries, BGC0003307 gliotoxin included.
- Grouping those hits by MIBiG entry gives a BGC-level MIBiG 5 similarity with no new search. This is the *R. edulis* method (§19): DIAMOND hits, then one-to-one bipartite matching, then the label rule.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **C15 · MIBiG "-like"/analog label eligibility (single-gene references; gliotoxin BGC labelled sesterfisherol).** FunSuite today: context_ingest writes the BGC's mibig_top_hit as one mibig_hit row (E4, names only) with no size, similarity or core-gene gate. Step 3 copies it into analog_hit (name, class, similarity, basis) with no threshold. Within one prediction the top hit is KCB rank 1 (score = hits + core bonus 3 + core-gene hits + synteny).
  Measured: Af293 FunSuite run, 27 BGC top hits: 14 pass the R. edulis rule. Of the 13 that fail, 5 are 1- or 2-gene references at 100 % (YWA1, clavaric acid x2, choline, sesterfisherol) and 8 are <50 % or lack a core-gene match (e.g. chrysoxanthone 8 %, tauramamide 9 %). The gliotoxin BGC_044_NC_007199.1 (gliP AFUA_6G09660; 37 genes AFUA_6G09420-09800) has top hit sesterfisherol BGC0002162 (2 genes, 100 %, from AFUA_6G09760/09770 at 76/87 % identity). KCB ranked it 1st (score 8) above gliovirin (87 %, 7 hits, score 7, no core-gene hit) because gliotoxin is absent from the MIBiG 4.0 KCB set (C17). Step 3 docs give "MIBiG top hit is sesterfisherol (terpene, 100 %)" for demo BGC_007 of NC_007199.1 (chemical_structure_routing.md:305; _impact.md:123; the passage itself does not name gliotoxin). docs/bgc_annotate.md:2152 identifies BGC_007 of that Af293 chromosome-6 tree as the gliotoxin cluster.
  Code: src/funsuite_bgc_np/bgc_annotate/context_ingest.py:663-705; src/funsuite_bgc_np/mibig_blast.py:883-935; src/funsuite_bgc_np/mibig_blast.py:1496-1501; src/funsuite_bgc_np/structure_routing.py:479-515; docs/chemical_structure_routing.md:108; docs/chemical_structure_routing.md:305; docs/chemical_structure_routing_impact.md:123; docs/bgc_annotate.md:2152
- **C17 · MIBiG release: 4.0 (retired gliotoxin) vs 5.0rc1 pre-release.** FunSuite today: KCB uses antiSMASH's bundled 4.0 (data_version recorded on rows); reference_homology uses MIBiG 4.0 (Zenodo 14835872, v4.0.1, active entries only). The spec knows gliotoxin's entry was retired (GliT's P6 resistance label is lost).
  Measured: Read here: R. edulis databases/mibig_5.0rc1. BGC0000361 (gliotoxin, A. fumigatus Af293) has status "retired" in MIBiG 4.0 JSON (reason "Entry is spread over multiple contigs"). BGC0003307 "Gliotoxin" (Af293) is "active" in 5.0rc1. FunSuite's KCB 4.0 clusters.txt has 0 gliotoxin entries (2,432 references).
  Code: src/funsuite_bgc_np/refhits_db.py:8; src/funsuite_bgc_np/refhits_db.py:155-177; src/funsuite_bgc_np/refhits_db.py:407-437; third_party/antismash/databases/knownclusterblast/4.0/clusters.txt; docs/bgc_annotate.md:2152; docs/bgc_annotate.md:2958

## Task

1. **Pairs.** For each BGC and each MIBiG 5 entry with at least one hit, take the gene pairs (BGC gene, reference gene) from `ref_hit` rows with identity ≥ `mibig_entry_min_identity` (0.30) and query coverage ≥ `mibig_entry_min_query_coverage` (0.25; *R. edulis* §19). If the refhits search already enforces a higher coverage, record that; do not re-search.
2. **Similarity (`funsuite-heuristic:mibig-entry-coverage`).** `similarity_one_to_one` = matched reference genes / reference gene count, by maximum bipartite matching (as T479).
3. **Eligibility.** The same rule and constants as T479 (≥ 3 reference genes, ≥ 0.50, core gene matched, `borderline` at 0.50, the RiPP adaptation).
4. **Rows.** BGC rows `mibig_entry_similarity`, hinted E4 like `mibig_hit`. The qualifiers record the entry, the MIBiG release `5.0rc1 (pre-release)`, the matched pairs and the eligibility.
5. **BGC analogue.** Chosen among the eligible hits of both sources (KCB on 4.0, all taxa; this on 5.0rc1, fungi): highest one-to-one similarity, then larger reference. The analogue records its source and release.
6. **Tests.** A synthetic 4-gene entry matched by 3 BGC genes, one of them hitting two reference genes. The Af293 BGC_044 → BGC0003307 regression; the Outcome says whether it is eligible and at what similarity. Flag it `non_independent` once T437 gives relations.

## Files

`src/funsuite_bgc_np/bgc_annotate/reconcile.py` (BGC summary) or a new `bgc_annotate/mibig_entry_similarity.py` · `src/funsuite_bgc_np/consolidation/models.py` · `src/funsuite_bgc_np/bgc_annotate/export.py` · `src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/annotation_vocab.yaml` · `tests/test_mibig_entry_similarity.py` · `docs/bgc_annotate.md` §17, §23 · `docs/data_dictionary.md`

## Verify

```bash
python -m pytest tests/test_mibig_entry_similarity.py -q
funsuite bgc-annotate <Af293 run dir>
```

## Acceptance

- The Af293 gliotoxin BGC_044 reports its BGC0003307 similarity.
- The Outcome tabulates eligible analogues from KCB (4.0) against MIBiG 5 for the 27 Af293 BGCs that have a KCB hit.

Commit: `feat(bgc-annotate): BGC similarity to MIBiG 5.0rc1 fungal entries (T480)`
