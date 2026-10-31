# T615 · Synteny for the MIBiG 5.0rc1 entry rows and the ranked KnownClusterBlast references: the one pair schema and the collinearity beyond the top hit

**Status:** done (t615-mibig-entry-synteny, this commit; unit tier, web tests and build green, live check on a copy of results/NC_007199.1 re-derived from cache and served, headless Chrome at 1280 and 390 px light and dark; positions for the entry genes are NOT available: the curated MIBiG table holds none, so the entry figure is gene order only, card T625)

**Feature:** BGC Annotate (record) · web `SyntenyTab` · curated pack 2026-10-30, lanes Curated and Web

Python effort S · web effort S · depends on: T599, T596

## Why this card exists

T599 made one pair schema (`funsuite-curated-synteny-pair/1`, `CuratedSyntenyPair`) and one collinearity record (`CuratedCollinearity`, `funsuite-heuristic:curated-collinearity`), and the Synteny tab draws two references with them: the consolidation's KnownClusterBlast top hit (`MibigHit.synteny_genes`, read as pairs with `position_basis` `kcb_data`; `MibigHit.collinearity` written beside its metrics by `annotate_hit(query_genes=...)` in the merger) and the `funbgcs_entry_similarity` rows of BGC Annotate. Two more sources of curated matches still have neither:

1. **The `mibig_entry_similarity` rows of T480** (a BGC's similarity to the fungal MIBiG 5.0rc1 entries from the `ref_hit` rows): their `pairs` keep T480's own shape (`locus_tag`, `reference`, `reference_name`, `identity` as a fraction, `q_coverage`, `t_coverage`, `bitscore`) and no position, and they have no collinearity. The BGC's analogue can be such an entry (`mibig_analogue.source` `reference_homology`), so its figure is missing. The entry's gene order and positions are in the curated MIBiG table of T596 (`mibig_entries.jsonl`: `loci`, `gene_annotations`), which T598 used for FunBGCs and T480 never read.
2. **The ranked KnownClusterBlast references of `antismash_harvest`** (`mibig_hit` BGC rows: `annotate_hit` is called without `query_genes`, so no `collinearity`) and the later hits of a prediction's `metadata.mibig_hits` (the merger now gives them one; only the top hit is drawn).

## Task

1. Write T480's pairs in the one schema (percent identity and coverages, `target_locus`, `target_name` from the curated entry, `target_start` / `target_end` / `target_strand` and `position_basis` `genbank` from the curated MIBiG entry's gene annotations where the entry records a location, else `target_order` and a basis that says so), with `collinearity`, by the same function as the FunBGCs rows.
2. Pass the BGC's genes to `annotate_hit` in `antismash_harvest.judge_kcb` so every ranked reference row carries its collinearity.
3. The Synteny tab's source switch gains the MIBiG 5.0rc1 entry (the analogue's, else the best row), read through `utils/syntenyPairs.ts` and `utils/annotationRecord.ts` only.

## Acceptance

1. NC_007199.1: a BGC whose analogue is a `reference_homology` entry shows its ladder, to scale where the curated MIBiG entry records positions.
2. A report whose `mibig_entry_similarity` rows are in T480's shape loads unchanged and the tab says the pairs are in a shape it does not read, as it does for T598's draft.

Verify: unit tier; `npm test`; headless check on the served NC_007199.1 copy re-derived from cache (no tool run).

## Outcome

- `mibig_entry_similarity` pairs are the one pair schema (`pairs_schema`, percent identity, `target_id`, `target_order`, `position_basis` `mibig_protein_order`, a new order-only basis) with a `collinearity` from the same function as FunBGCs (`mibig_entry_similarity.match_collinearity`); the entry order and curated names come from `curated_bgc`'s `mibig_entries.jsonl` (`load_entry_genes`). **The card's premise that the curated table holds gene positions is wrong**: gene annotations carry no location, so pairs have an order and no place (card T625 for positions).
- `antismash_harvest.judge_kcb` passes the BGC's genes and strands, so every ranked KnownClusterBlast row has its `collinearity` (`HARVEST_VERSION` 6, strands in the scope fingerprint). Live on NC_007199.1: BGC_007a BGC0003307.1 12 pairs, tau -1 (|tau| 1.00).
- Web: a third reference `mibig_entry` in the source switch (the analogue's entry, else the best row), `MibigEntryParts.tsx`, one hook request for both curated sources, T480-shaped rows say the pairs are in a shape the page does not read. `curated_match` reads both pair shapes.
- Tests: new unit tests (pairs, order, collinearity, model validator, harvest), `syntenyPairs`/`syntenyRender` cases over real rows of BGC_007a, a `frontendGuidelines` block with 9 mutants.
