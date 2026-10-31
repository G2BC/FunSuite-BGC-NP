# T599 · Synteny for every curated match: one pair schema for MIBiG and FunBGCs, collinearity metrics, and a FunBGCs ladder in the web

**Status:** in progress (branch `t599-curated-synteny-pairs`, wip checkpoint 1: the pair schema, the collinearity functions and their wiring (consolidation and `funbgcs_entry_similarity` rows), the data dictionary; unit tier green; the web figure, its tests and the live check follow; pack id T588, renumbered at import)

**Feature:** BGC Annotate (record) · web `SyntenyTab` · curated pack 2026-10-30, lanes Curated and Web

Python effort S · web effort M · depends on: T596, T598

## Why this card exists

The MIBiG hit carries `synteny_genes` with the reference gene's 1-based inclusive `target_start`/`target_end`/`target_strand` (T164), and `SyntenyTab` draws a ladder from them. FunBGCs has no pairs in the report: the web shows it as a separate entry card (`FunbgcsEntryCard`, T134). FunBGCs positions exist for 800 entries (T596) and gene order for the rest. Collinearity is not measured anywhere, although it separates a true orthologous cluster from scattered best hits (KnownClusterBlast's synteny score counts adjacent pairs only).

## Task

1. One pair schema for both sources: `source_locus`, `target_locus` (NCBI protein id, else `PROT` id), `target_name` (curated protein name), `identity`, `target_start`, `target_end`, `target_strand`, `position_basis` (`genbank` | `proteins_csv_order` | `kcb_data`). MIBiG pairs keep their current fields; FunBGCs pairs come from T598's matching.
2. Collinearity per match (`funsuite-heuristic:curated-collinearity`): |Kendall τ| between query order and reference order over positioned pairs (null below 3 pairs), collinear blocks (maximal runs keeping order and relative orientation), inversions, and `query_extra_genes` (query genes inside the matched span with no pair).
3. `SyntenyTab` draws the FunBGCs ladder with the same geometry as MIBiG, a source switch when both exist, the position basis in the caption ("gene order only" for FBGC00801–FBGC00872), and the curated gene names on the reference boxes.

## Acceptance

1. NC_007199.1 BGC_007a shows two ladders (BGC0003307 and FBGC00058), 12 pairs each, |τ| = 1.0 for both.
2. A FunBGCs entry without a GenBank file draws an order-only ladder and says so.
3. Web tests cover both sources and the order-only case; no invented coordinates (T159's rule).

Verify: unit tier; `npm test`; headless check on the served NC_007199.1 tree.
