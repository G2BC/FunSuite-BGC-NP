# T503 · MIBiG label rule: the query-coverage denominator (decision for the user) and the readers of `label_eligible` beyond Step 3

**Status:** todo (decision needed: what "the genes of the BGC" is in decision 56's query-coverage floor; the readers wait for it only in part)

**Feature:** BGC Mining consolidation · `consolidation/mibig_label.py`; Chemical Classification; web · split from T479

Python + web · effort M · depends on: T479 · related: T444 (the remainder: `self_match` / `conspecific_match`, `data_version` per hit, the translation fallback, the per-BGC search status), T439, T440 (class precedence), T443 (core extent)

This file is self-contained. Board protocol as for every card (one task = one branch = one commit in its own worktree; no download at run
time; every number lives in `TOOL_DEFAULTS` and a change to a number is a change of the record in `metadata.mibig_label_rule`).

## Why this card exists

T479 (decisions 56 and 58) made a MIBiG KnownClusterBlast hit name its BGC only under a rule (`consolidation/mibig_label.py`): a reference of at
least 3 genes, a core gene hit, at least 20 % of the BGC's genes hit (`mibig_label_min_query_coverage`, decision 56, provisional) and at least
50 % of the reference's genes matched one-to-one (decision 58). It stopped at Step 3: `analog_hit` lists no hit that may not name the BGC. Two
things were left.

### 1. The query-coverage floor, read on the whole BGC, drops four clear hits of *A. fumigatus* Af293

`query_genes_in_bgc` is the number of genes of the consolidated BGC, which since T443 is the **envelope** (the union of the tools' spans: 26 to
38 genes on Af293, the same genes as the antiSMASH region). On the 27 BGC top hits of the unsplit consolidation:

| Rule | eligible (`true`) | borderline |
| --- | --- | --- |
| *R. edulis* rule (3 genes, 50 % one-to-one, a core gene; the card's "14 of 27") | 14 | 1 (asperipin 2a, a RiPP, 2 of 4 genes) |
| + decision 56's query coverage 0.20 on the **envelope** (T479 as built) | 10 | 1 |
| + the same floor on the **core extent** of T443 b (paired genes inside the core extent over the genes of the core extent; the one-to-one similarity as built) | 14 | 1 |

The four hits the envelope floor drops (`label_failed` is `query_coverage_below_min` alone):

| BGC | Reference | Reference genes matched one-to-one | BGC genes hit / genes of the BGC | on the core extent |
| --- | --- | --- | --- | --- |
| BGC_002 | nidulanin A (BGC0001699.4) | 3 of 4 | 3 / 38 = 0.08 | 3 / 8 = 0.38 |
| BGC_045 | fumiquinazoline A (BGC0000355.5) | 5 of 5 | 5 / 27 = 0.19 | 5 / 5 = 1.00 |
| BGC_047 | hancockinone A (BGC0002646.3) | 5 of 6 | 5 / 31 = 0.16 | 5 / 19 = 0.26 |
| BGC_052 | sartorypyrone A (BGC0002604.2) | 6 of 6 | 6 / 31 = 0.19 | 6 / 17 = 0.35 |

A 5-of-5 or 6-of-6 reference with the backbone hit is a strong analogue, and an envelope that holds 20 to 30 flanking genes should not veto it.
The floor's number was calibrated on *R. edulis* with antiSMASH regions as the denominator, which is the envelope here too, so T479 followed the
card to the letter and records the choice; it is the principal investigator's to revise.

**Decision needed (principal investigator):**

- **A.** Keep the envelope and 0.20 (T479 as built): four of the Af293 analogues are lost.
- **B (recommended).** Judge the floor on the **core extent** (`ConsolidatedBGC.core`, T443 b: the genes the detectors agree on), recording both
  counts (`query_genes_in_bgc` and `query_genes_in_core`). The consolidation computes the core after the top hit today, so the order of
  `ConsolidatedBGC` assembly changes; the number stays 0.20.
- **C.** Keep the envelope and lower the number (0.15 keeps nidulanin A out and lets the other three in; 0.08 lets all four in).

### 2. The readers of `label_eligible` beyond Step 3

`label_eligible`, `known_cluster` and the metrics are in the consolidated report, in BGC Annotate's `mibig_hit` rows and in `analog_hit`. Nothing
else reads them:

- **Chemical Classification** copies the top hit's `cluster_type` into `mibig_chemical_class` whatever the hit (`mibig_class_of_hit`), so the
  gliotoxin BGC's two-gene sesterfisherol hit still gives BGC_044b the class `terpene`. Decision 56 says a hit propagates a class or a product
  only when it may name the BGC: `mibig_class_of_hit` must give no class for a hit with `label_eligible` `false` and say why (the T439 / T440 class
  precedence, `known_structure_class` > backbone rule > `mibig_chemical_class`, is the other half and is not this card's).
- **The web** shows `mibig_top_hit` in the dashboard's top-hits table, the BGC Explorer, the MIBiG Synteny tab and the Dashboard's "Novel" tile
  (`isNovelCandidate`: a BGC with no `mibig_top_hit`). Decision 56: "no novelty claim anywhere; the 'Novel' rate goes", the statuses are
  `curated_match`, `weak_similarity` and `no_reference_match` with the wording of `consolidation.mibig_label.known_cluster_wording`. The words
  come from `known_cluster` (BGC with a hit) and BGC Annotate's summary `sources.mibig.known_cluster` (BGC without one, only when the report
  records that the search ran). This is T444's web part; one reader (`utils/…`, the T281 / T193 pattern), `frontendGuidelines.test.mjs` extended,
  a headless-Chrome check.
- **Exports**: the TSV, GFF3 and GenBank of the consolidation write `mibig_hit=<accession>` of the top hit; whether they should say `weak_similarity`
  is part of the same decision.

## Task

1. Record the decision of section 1 and apply it (B changes `merger._build_bgc`: the core extent before the top hit).
2. `mibig_class_of_hit`: no class from a hit whose `label_allows` is `False`; `mibig_chemical_class_reason` says the rule's reason.
3. The web: one reader of `label_eligible` / `known_cluster`, the "Novel" tile and `isNovelCandidate` replaced by the statuses, the top-hits table and
   the Explorer worded from them, `types/bgc.ts` and the tests.
4. Docs: `docs/data_dictionary.md` §5 and §1.L, `docs/bgc_annotate.md` §13.9, `docs/chemical_classification.md`, `docs/bgc_mining.md`.

## Verify

```bash
python -m pytest tests/test_mibig_label.py tests/test_chemical_classification.py tests/test_annotation_context.py -q
npm --prefix web test && npm --prefix web run build
```

## Acceptance

- The decision of section 1 is recorded with the Af293 numbers re-measured.
- No ineligible hit gives a class in Chemical Classification, and no view of the web counts a BGC without a hit as novel.
