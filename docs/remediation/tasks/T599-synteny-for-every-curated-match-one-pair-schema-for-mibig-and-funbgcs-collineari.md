# T599 · Synteny for every curated match: one pair schema for MIBiG and FunBGCs, collinearity metrics, and a FunBGCs ladder in the web

**Status:** done (branch `t599-curated-synteny-pairs`, this commit; one pair schema and the collinearity record for the KnownClusterBlast top hit and the FunBGCs rows, the FunBGCs ladder, the source switch and the order-only case in the Synteny tab; unit tier 10,351 passed, web tests 2,269 passed 0 failed, build and a headless-Chrome render at 1280 and 390 px, light and dark, green; acceptance 1 measured on a copy of the real NC_007199.1 tree re-derived from cache; acceptance 2 verified on the real FBGC00058 row made order-only, since no real tree holds an entry with no GenBank record; the T480 `mibig_entry_similarity` rows and the ranked KnownClusterBlast references are T615; pack id T588, renumbered at import)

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

## Outcome

Built on branch `t599-curated-synteny-pairs` (base `t614-step0-every-protein-annotated`).

### What was built

- **One pair schema** (`funsuite-curated-synteny-pair/1`; `CuratedSyntenyPair` in `consolidation/models.py`, data dictionary §5.B; `consolidation/curated_synteny.py`): `source_locus`, `target_locus` (a FunBGCs gene's NCBI protein id, else its `PROT` id), `target_name`, `identity` (percent), `target_start`/`target_end`/`target_strand` and `position_basis` (`genbank` | `proteins_csv_order` | `kcb_data`), plus the FunBGCs extras (`target_order`, `target_gene`, `target_id`, the BGC gene's place and coordinates, DIAMOND's coverages and bit score). T598's draft shape is replaced in the `funbgcs_entry_similarity` rows (pairs listed in the order of the BGC's genes; identity and both coverages are now percents, as KnownClusterBlast's identity always was). **A KnownClusterBlast pair keeps exactly its stored fields** and is read as a pair of the schema with `position_basis` `kcb_data` (`kcb_pair_view` in Python, `mibigPairs` in the web); nothing is rewritten. A row in T598's draft shape is named as a shape the page does not read and nothing is drawn from it.
- **Collinearity** (`funsuite-heuristic:curated-collinearity`, `CuratedCollinearity`, §5.C, pure functions with hand-computed oracles, an independent scipy/brute-force oracle over 40 random cases and real Af293 data): tau-b of the BGC's gene order against the reference order (the reference start where a pair has one, else its order in the entry) and its absolute value, `inversions` (the smaller of the concordant and discordant pairs: a reference stored on the other strand is not penalised), `collinear_blocks` (maximal runs that keep one direction and one relative orientation; a strand not recorded neither joins nor breaks a block), `largest_block_pairs`, `block_sizes`, `query_extra_genes` and `query_span_genes`; null below `TOOL_DEFAULTS["bgc_annotate"]["curated_collinearity_min_pairs"]` (3) positioned pairs, with a `reason`. Written by `reference_homology` on each `funbgcs_entry_similarity` row and by the merger on each judged KnownClusterBlast hit (`MibigHit.collinearity` beside the T479 metrics, `annotate_hit(query_genes=...)`, `derived_by.collinearity`; absent from a report written before, which the web says is not recorded).
- **Web**: `utils/syntenyPairs.ts` is the one reader of both references' pairs and of the collinearity record (`mibigPairs`, `curatedPairs`, `referenceView` with the basis, `syntenyCaption`, `syntenyExportSubtitle`, `collinearityView`, `pickReference`); `utils/annotationRecord.ts` reads the FunBGCs rows (`funbgcsMatchesFromResponse`, `inlineFunbgcsMatches`, `FunbgcsMatchView`), fetched as BGC-level rows by `utils/useBgcFunbgcsMatches.ts` (no request for a cluster BGC Annotate did not summarise). `SyntenyTab` draws the FunBGCs ladder with the MIBiG geometry, a source switch when both references exist, an entry chooser when the BGC matches several entries, the position basis in the caption ("gene order only" for an entry with no GenBank record, whose boxes print the gene's place in the entry and which draws no position), the curated gene names on the reference boxes, a collinearity line for both references and the entry's genes that no pair reaches; `SyntenySourceParts.tsx` holds the switch, the FunBGCs heading, the chooser and the rows note.
- **Tests**: `tests/test_curated_synteny.py` (66), the FunBGCs rows' schema and collinearity in `tests/test_funbgcs_entry_similarity.py`, `web/src/tests/syntenyPairs.test.mjs` (both sources, the order-only case, the words), `syntenyRender.test.mjs` (the real tab rendered over the real records `curatedSynteny.records.json`, both sources, the order-only case, T598's draft shape, the loading and file states), `dataIngestion.test.mjs` (the contract in the three places) and the T599 scan of `frontendGuidelines.test.mjs` with 24 mutants; `tests/fixtures/curated_synteny/build_web_records.py` rebuilds the records.

### Measured (2026-10-31, a COPY of the user's `results/NC_007199.1` re-derived from its cached rows, no tool run; the user's installed `third_party/curated_bgc`, builder version 2)

Acceptance 1: BGC_007a shows two ladders, KnownClusterBlast BGC0003307.1 and FunBGCs FBGC00058, **12 pairs each, |tau| = 1.0 for both** (one collinear block of 12, 0 inversions, 0 genes inside the span with no pair; both references are stored the other way round, `reference_direction` `reverse`). BGC_003 FBGC00189 7 pairs, BGC_008 FBGC00343 5, BGC_009 FBGC00001 9: |tau| 1.0, one block. **FBGC00592, an entry T479's rule calls eligible for BGC_007a, has |tau| 0.17 in 5 blocks with 15 inversions: the case the collinearity is for (an input for T600).** Matches of 2 genes (BGC_007b's FBGC00426, BGC_003's KnownClusterBlast hit) have no order metric, and say so. Acceptance 2 (an entry with no GenBank record) has no real instance in NC_007199.1 (no FBGC00801+ entry is hit): it is verified on the real row of FBGC00058 made order-only the way the producer writes one (in the unit render test and in headless Chrome by wrapping the page's `fetch`).

### Verify

`python -m pytest -m "not integration" -q` (`PYTHONPATH=<worktree>/src`): **10,351 passed**, 0 failed, 217 deselected, run after the last code change (the data dictionary's `derived_by` row, the card files and this text were edited after it and re-checked by `tests/test_docs_layout.py` and `dataIngestion.test.mjs`). `ruff check src workflow tests`: 0. `npm --prefix web test`: 2,287 tests, 2,269 pass, 0 fail, 18 skipped; `npm --prefix web run build` ok. Headless Chrome (served from the scratch copy, `#/bgcs/<id>?tab=synteny` of BGC_007a, BGC_007b and the order-only case, 1280 and 390 px, light and dark, 20 states): the switch, both ladders, the chooser, the captions, the collinearity line, every SVG text 12.33 px, no sideways page scroll (a first run found 24 px at 390 px from the FunBGCs header's chooser: fixed with `w-full sm:w-auto` and re-measured), 0 console errors. No workflow file changed (Snakemake and snakefmt not run).

### Design decisions to review

1. **`identity`, `q_coverage` and `t_coverage` of a FunBGCs pair are percents** (T598's draft kept DIAMOND's fractions): one unit for the two sources' `identity`.
2. **`inversions` is min(concordant, discordant)**, so a reference stored on the other strand has none; the signed `kendall_tau` and `reference_direction` stay in the record. The web says "the whole reference lies the other way round" only for one collinear block, because the sign of a tau near zero is noise.
3. **The MIBiG collinearity is written by the consolidation** (BGC Mining's output gains an additive `collinearity` key on each judged hit; `synteny_genes` is untouched). A tree consolidated before has none until `funsuite consolidate` runs again; BGC Annotate's `mibig_hit` rows (ranked references) and T480's `mibig_entry_similarity` rows do not get it yet: card T615.
4. **The FunBGCs ladder needs the BGC-level rows**, fetched like the BGC Annotate tab's (about 0.1 to 0.3 MB for a BGC; one request per BGC the tab shows, none for a cluster without a summary). The MIBiG figure does not wait for it.

### Follow-ups noticed, not done

- T615 (new card): the same schema and collinearity for T480's `mibig_entry_similarity` rows (their `pairs` keep T480's shape and no position; the curated MIBiG table of T596 has the entry's loci) and for the ranked KnownClusterBlast references of `antismash_harvest`.
- T600: the label rule can call an entry with scattered best hits (FBGC00592) eligible; the collinearity gives it a number to read.
- The SyntenyTab still draws one figure whose pairs carry a role-coloured query gene per row; a view that overlays both references is not asked for.
