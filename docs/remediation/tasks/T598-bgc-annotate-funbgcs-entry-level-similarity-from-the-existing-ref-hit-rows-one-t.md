# T598 · BGC Annotate: FunBGCs entry-level similarity from the existing `ref_hit` rows (one-to-one, per BGC part), beside T480's MIBiG similarity

**Status:** todo (pack id T587, renumbered at import)

**Feature:** BGC Annotate · `reference_homology` · curated pack 2026-10-30, lane Curated

Python · effort M · depends on: T596, T480, T473

## Why this card exists

FunBGCs reaches a BGC only through FunBGCeX's "Similar BGC" (`funbgcs_similar_bgc`, level E4), which `context_ingest` "does not judge" and Chemical Classification never reads (`chemical_classification.py:54`). FunBGCeX 1.0.1 computes that call as `mean identity × (reference genes hit / reference gene number)` over hits with identity ≥ 45 % and alignment ≥ 50 % of the reference length (`SimilarBGCfinder.py`), one call per FunBGCeX cluster. The score mixes identity and completeness (a value of 50 has no single reading), and the per-gene `known_homologue` table keeps only each gene's best homologue, which loses paralogue-prone genes.

Measured on the run of NC_007199.1 (2026-10-29, before T473 merged):
- BGC_007b, the 6-gene terpene part split from the gliotoxin locus, carries FBGC00058 (gliotoxin, 98.8) inherited from FunBGCeX cluster BGC8. Grouping Step 2's own FunBGCs `ref_hit` rows by entry gives FBGC00426 (sesterfisheric acid, 2/2 genes, mean identity 0.81). This run predates T473's merge. By T473's documented rule a part still inherits the FunBGCeX cluster that holds its anchor (`funbgcs_similar_bgc_from`), and T473's outcome records that flag on Af293's gliotoxin parts `BGC_044a/b`, so the defect is expected to remain wherever one FunBGCeX cluster spans two parts. This is inferred from T473's text and not re-measured on a post-T473 run; the acceptance test below checks it.
- BGC_005 passes FBGC00814 (asperpentyn, score 5.1) to Chemical Structure as an analogue with no judgement.
- The same grouping reproduces FunBGCeX's strong calls with full detail: FBGC00189 fumisoquin 7/7 (mean identity 0.998), FBGC00058 gliotoxin 12/12 (0.988), FBGC00343 fumiquinazoline 5/5 (0.993), FBGC00001 pyripyropene A 9/9 (0.999), every one with |Kendall τ| = 1.0 on FunBGCs gene positions.

## Task

1. A `funbgcs_entry_similarity` BGC row per (BGC part, FBGC entry), built exactly as `mibig_entry_similarity` (T480): pairs from `ref_hit` rows of the `funbgcs` database (identity ≥ `funbgcs_entry_min_identity`, provisional 0.30), maximum one-to-one matching, `similarity_one_to_one` over the entry's gene count from T596, matched-gene floor (2), T479 eligibility, T503's core-extent query coverage. No new search.
2. Each row records the synteny pairs with FunBGCs positions (T599's schema) and the FunBGCeX call, when one exists, as `funbgcex_similar_bgc` for comparison (the detector output stays in Step 1 unchanged).
3. FunBGCs rows join the candidate set of `choose_analogue` (T480) so the BGC's analogue can come from either database; the release of each source is recorded.
4. Search limits are reported as in T480 (`search_limits`): a pair outside a protein's 25 best FunBGCs hits is not seen.

## Acceptance

1. NC_007199.1: BGC_007b's top FunBGCs row is FBGC00426, not FBGC00058; BGC_005 has no eligible FunBGCs row; BGC_003, BGC_007a, BGC_008 and BGC_009 have eligible rows with the counts above.
2. Af293 whole genome: FBGC00287 (21-gene fumagillin/pseurotin supercluster) gives two rows on the two T443c parts, each with the other pathway's genes listed as missing (T600 handles the label).
3. Older reports without the new rows load unchanged.

Verify: unit tier; Af293 Step 2 re-run from cached Step 1 (only `reference_homology` and the BGC rows change).
