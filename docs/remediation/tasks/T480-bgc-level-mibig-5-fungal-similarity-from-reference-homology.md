# T480 · BGC-level similarity to MIBiG 5.0rc1 fungal entries from the rows `reference_homology` already writes

**Status:** done (t480-bgc-mibig5-fungal-similarity, this commit, on the local base `round14-t474` c56422fa; `pytest -m "not integration"` 7,185 passed and 1 failed, the known base failure `tests/test_go_hygiene.py::TestReconciliation::test_the_policies_carry_the_go_block_and_the_version` (pins policies 1.14.0, the base is 1.15.0; the orchestrator's c4bdc8d4 fixes it, not touched here), `ruff` 0, web tests 1,864 passed / 0 failed and the build green, the Af293 integration test green on two real trees, BGC Annotate re-run on the cached rows of an Af293 run with `reference_homology` on MIBiG 5.0rc1 and no tool run, the Annotate tab rendered in headless Chrome; unverified: a web job end to end and the Snakemake path (no workflow file changed), `snakemake -n` and `snakefmt` not run for that reason; the query-coverage denominator is card T503's, the RiPP adaptation card T510's; the 1,588 one-gene rows were dropped by the user's answer of 2026-10-29, board decision 61, card T523: a row needs at least 2 matched genes)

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

## Outcome

**Built** (`bgc_annotate/mibig_entry_similarity.py`; spec `docs/bgc_annotate.md` §17 item 13 and §23 item 14; data dictionary §8.E1, §8.E2, §8.J, §8.J1, §8.K):

- **Rows.** `reference_homology` derives one `mibig_entry_similarity` BGC row (vocabulary 1.10.0, E4, `funsuite-heuristic:mibig-entry-coverage`, `db_version` `5.0rc1 (pre-release)`) per BGC and MIBiG 5 entry with at least one pair, from the `ref_hit` rows of its own run: no new search. A new runner hook, `Annotator.derives_bgc_rows` / `derive_bgc_rows`, makes them again on every run, the cache included, and never caches them (they are a function of the gene rows and the scope; `describe()` and the cache key are unchanged, so no protein is searched again: the Af293 runs read all 3 chunks, 1,065 proteins, from the cache). Benchmark mode makes none. `BgcInput` now carries the BGC's `is_core` genes and its core extent (`None` when the report records none, never inferred).
- **Pairs and similarity.** A pair is a `ref_hit` of the `mibig` database at identity >= `mibig_entry_min_identity` 0.30 and query coverage >= `mibig_entry_min_query_coverage` 0.25. **The search already enforces 0.50 on both coverages and keeps 25 targets per query and database** (`refhits_db.SEARCH_OPTIONS`), so the coverage floor adds nothing and a pair to an entry outside a protein's 25 best MIBiG hits is not seen: both are recorded (`search_limits`). `similarity_one_to_one` is T479's maximum bipartite matching (`mibig_label.one_to_one_matching`, new beside `one_to_one_size`) over the entry's proteins in the content manifest (`resources/refhits/mibig_5.0rc1_fungi.tsv`, which setup refuses to differ from). The rows record the matched pairs with DIAMOND's numbers and `pairs_considered`.
- **Eligibility.** T479's `label_decision` and its four numbers, unchanged. **The query-coverage denominator is T479's (the BGC's genes, the envelope), now one constant, `TOOL_DEFAULTS["bgc_annotate"]["mibig_entry_query_coverage_basis"]` (`envelope` | `core`)**; `core` reads the genes of the core extent (T443 part b) and leaves the one-to-one similarity as it is. I did not decide T503: the constant moves the entry rows only, and T503 should wire T479's rule to it as well. The core genes are the BGC's `is_core` genes (the union of the BGC Mining tools' calls). **The RiPP adaptation is not applied**: it needs the entry's biosynthetic class, which neither the reference table nor the content manifest records (the six fungal `ribosomal` entries are BGC0000627, BGC0001306, BGC0001398, BGC0002746, BGC0002747, BGC0003175); `entry_class` is `null` and the summary says so. Real consequence on Af293: asperipin 2a (BGC0001306) pairs 3 of 4 genes of BGC_053 and fails on `core_gene_not_hit` alone, while KnownClusterBlast's borderline asperipin hit stays the analogue. Split off as **T510**.
- **Analogue.** `BgcAnnotationSummary.mibig_analogue` (`MibigAnalogue`, `MibigAnalogueHit`; additive, `null` in an older summary): reconciliation's BGC loop picks, among the eligible `mibig_hit` rows (KnownClusterBlast, MIBiG 4.0) and `mibig_entry_similarity` rows, the highest one-to-one similarity, then the larger reference, then KnownClusterBlast before `reference_homology`, then the accession; it records source, release and release status, the other eligible hits, which sources ran and the counts judged and eligible (`chosen` / `none_eligible` / `not_assessed`; `known_cluster` `curated_match` or `weak_similarity`, never a novelty claim). Reconciliation reads no number of its own, so `annotation_policies.yaml` is unchanged (1.17.0 in merge order, after T475); `reconciliation_version` moves with the vocabulary (1.10.0; the card wrote 1.11.0, renumbered at merge because T475 took no vocabulary version). The annotated BGC table gets five `annotation_mibig_*` columns.
- **Contract and web.** `models.py` -> `web/src/types/bgc.ts` -> dictionary -> `dataIngestion.test.mjs` together (`MibigAnalogue`, `MibigAnalogueHit`, the field, the three `TOOL_DEFAULTS`, the export columns, the vocabulary entry); `BGC_LEVEL_ANNOTATORS` of `utils/annotationRecord.ts` lists `reference_homology` (decision 52: the BGC-level section names its state when it has no row). No view reads the analogue yet (T503's web part). The generic BGC-level rows table shows the new rows (rendered in headless Chrome on the Af293 BGC_044a, 1280 and 390 px, light and dark: the group "reference_homology · mibig_entry_similarity (74 rows)" opens, 25 rows a page, no sideways page scroll).
- `non_independent` (T437) is `null` with the reason in the summary, as the card says: BGC0003307 is Af293's own gliotoxin, so on Af293 it is a self match once T437 gives relations.

**Af293 regression** (`GCF_000002655.1`; the T479 consolidation, re-run with the T443 split off (53 BGCs, the card's 27) and on (61), BGC Annotate on the cached rows of a T491 run, guarded so that no tool could run; localization failed for one protein the older scope lacks, which these rows do not read):

- **The gliotoxin BGC reports BGC0003307: eligible, `similarity_one_to_one` 100.** BGC_044 (unsplit): all 12 reference genes matched, 12 of its 37 genes, identity 0.93 to 1.00, core gene (gliP) paired. BGC_044a (split): the same, 12 of 31 genes; BGC_044b, the terpene part, takes BGC0001528 (50 % of 4). KnownClusterBlast named it sesterfisherol (2 genes, ineligible). `tests/test_mibig_entry_similarity.py` holds it as an integration test (`FUNSUITE_AF293_RESULTS`).
- **Eligible analogues, KnownClusterBlast (4.0) against MIBiG 5.0rc1, for the 27 BGCs of the unsplit consolidation that have a KnownClusterBlast top hit** (`reference genes matched / reference genes`; the last column is the `core` basis, option B of T503; an empty cell is no eligible hit):

| BGC | KnownClusterBlast top hit | best eligible KCB | best eligible MIBiG 5 | analogue (envelope) | analogue (`core`) |
| --- | --- | --- | --- | --- | --- |
| BGC_002 | nidulanin A 3/4, false | - | Fungisporin BGC0003248 15/21 | BGC0003248 (MIBiG 5) | BGC0001699 (MIBiG 5) |
| BGC_005 | metachelin C 2/8, false | - | - | none | none |
| BGC_007 | burnettiene A 6/8, true | BGC0002139.3 6/8 | BGC0002139 6/8 | BGC0002139.3 (KCB) | BGC0002139.3 (KCB) |
| BGC_010 | YWA1 1/1, false | - | - | none | BGC0002161 scytalone (MIBiG 5) |
| BGC_011 | fumigaclavine C 11/11, true | BGC0000811.3 11/11 | BGC0000811 11/11 | BGC0000811.3 (KCB) | BGC0000811.3 (KCB) |
| BGC_012, 013, 014 | zopfiellin 2/12, azasperpyranone A 3/16, metachelin C 2/8; false | - | - | none | none |
| BGC_015 | hexadehydroastechrome 8/8, true | BGC0000372.5 8/8 | BGC0000372 8/8 | BGC0000372.5 (KCB) | BGC0000372.5 (KCB) |
| BGC_019 | endocrocin 9/9, true | BGC0001118.5 9/9 | BGC0001118 9/9 | BGC0001118.5 (KCB) | BGC0001118.5 (KCB) |
| BGC_025, 033, 034 | clavaric acid 1/1 (twice), choline 1/1; false | - | - | none | none |
| BGC_026 | trypacidin 14/14, true | BGC0001403.3 14/14 | BGC0001403 14/14 | BGC0001403.3 (KCB) | BGC0001403.3 (KCB) |
| BGC_027 | helvolic acid 9/9, true | BGC0000686.3 9/9 | BGC0000686 9/9 | BGC0000686.3 (KCB) | BGC0000686.3 (KCB) |
| BGC_028 | fumihopaside A 4/4, true | BGC0002173.2 4/4 | BGC0002173 4/4 | BGC0002173.2 (KCB) | BGC0002173.2 (KCB) |
| BGC_030, 037, 040 | chrysoxanthone A 2/23, tauramamide 2/22, imizoquin A 2/10; false | - | - | none | none |
| BGC_044 | sesterfisherol 2/2, false | - | **Gliotoxin BGC0003307 12/12** | **BGC0003307 (MIBiG 5)** | BGC0003307 (MIBiG 5) |
| BGC_045 | fumiquinazoline A 5/5, false | - | - | none | BGC0000355 (MIBiG 5) |
| BGC_046 | pyripyropene A 9/9, true | BGC0000129.3 9/9 | BGC0000129 9/9 | BGC0000129.3 (KCB) | BGC0000129.3 (KCB) |
| BGC_047 | hancockinone A 5/6, false | - | - | none | BGC0001144 neosartoricin B (MIBiG 5) |
| BGC_048 | squalestatin S1 3/5, true | BGC0001839.3 3/5 | BGC0001839 3/5 | BGC0001839.3 (KCB) | BGC0001839.3 (KCB) |
| BGC_050 | Fumagillin 15/15, true | BGC0001067.5 15/15 | BGC0001067 15/15 | BGC0001067.5 (KCB) | BGC0001067.5 (KCB) |
| BGC_052 | sartorypyrone A 6/6, false | - | - | none | BGC0002604 (MIBiG 5) |
| BGC_053 | asperipin 2a 2/4, borderline | BGC0001306.3 2/4 | - (3/4, `core_gene_not_hit`: T510) | BGC0001306.3 (KCB) | BGC0001306.3 (KCB) |

  Totals (envelope): 11 of 27 KnownClusterBlast top hits eligible (T479's 10 true and the borderline one); 12 BGCs have an eligible MIBiG 5 entry, 10 of them also an eligible KnownClusterBlast hit, **2 only MIBiG 5 (BGC_002 and the gliotoxin BGC_044)**, 1 only KnownClusterBlast (BGC_053); the analogue is KnownClusterBlast's in 11 BGCs and MIBiG 5's in 2, never different from the eligible KnownClusterBlast best where there is one; 14 of the 27 have no eligible analogue from either source. On the `core` basis 16 BGCs have an eligible MIBiG 5 entry and 6 only from MIBiG 5: three of the four references T503 lists as dropped by the envelope floor (nidulanin A, fumiquinazoline A, sartorypyrone A) are reached from the MIBiG 5 side, hancockinone A's BGC_047 gets neosartoricin B. The split consolidation (61 BGCs): 29 with a KnownClusterBlast top hit, 12 eligible; 16 with an eligible MIBiG 5 entry; 6 analogues from MIBiG 5 (BGC_002b, 044a, 044b, 047a, 047b, 050c); in BGC_047a neosartoricin B (100 % of 5) is chosen over an eligible hancockinone A hit (83 % of 6).
- **Volume**: 1,980 rows for 53 BGCs (400 entries; 163 for BGC_050), 1,588 of them a single matched gene, 21 `true` and 2 `borderline`. The card says one row per BGC and entry with a hit, so none is left out; the report grows by 6.4 MB (13.3 to 19.7 MB) and `evidence/reference_homology.bgc.tsv` is 3.3 MB. The web dataset does not carry them (T350). A floor on the matched genes or a top-N is a decision for the user, not made here.

**Left, with reasons:** the RiPP adaptation (T510); the denominator decision and the readers of `label_eligible` / `mibig_analogue` in the web, Chemical Classification and the exports (T503); `non_independent` (T437 is not built); `load_annotation_features` does not expose the analogue (no step after BGC Annotate reads it, decision 30). A reference outside a protein's 25 best MIBiG hits is not seen (the search's `--max-target-seqs 25`), which only a new search would change.

**Commands:**

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_mibig_entry_similarity.py tests/test_mibig_label.py tests/test_annotation_refhits.py tests/test_annotation_runner.py tests/test_annotation_contract.py -q
npm --prefix web test && npm --prefix web run build
# on a real Af293 tree whose reference_homology cache was built on MIBiG 5.0rc1 (funsuite setup --tools refhits), no tool runs on a cache hit:
funsuite bgc-annotate results/GCF_000002655.1 --annotators antismash_harvest,context_ingest,reference_homology --cpus 4
FUNSUITE_AF293_RESULTS=results/GCF_000002655.1 python -m pytest -m integration tests/test_mibig_entry_similarity.py -q
```

**Decided (the user, 2026-10-29; board decision 61; applied by card T523).** The question this card left (a floor on the matched genes or a
top-N, "a decision for the user") is answered: **option B**, a `mibig_entry_similarity` row is kept only when at least **2** genes of the BGC
are matched one to one to the entry's genes (`TOOL_DEFAULTS["bgc_annotate"]["mibig_entry_min_matched_genes"]`, 2). A row of one matched gene
could never be eligible (T479: a reference of at least 3 genes, at least half matched). Measured on Af293 by T523 (base `294ba217` against the
branch, both on the cached rows of the T484 tree): 1,980 rows become 392, the 1,588 dropped being exactly the rows of one matched gene, none of
them eligible; the report goes from 20.6 to 15.7 MB; the chosen `mibig_analogue` (status, analogue and alternatives) of all 53 BGCs is
unchanged, BGC_044 still reports BGC0003307 at 100 % of 12 genes. The annotator's summary counts what the floor left out (`floor`), and
the analogue counts it per BGC (`judged_below_floor`, a second commit of T523 after the orchestrator's correction: the decision was to drop
the rows and count them, so no BGC's `known_cluster` changes: the 18 BGCs whose only entries were one-gene ones keep `weak_similarity`).
