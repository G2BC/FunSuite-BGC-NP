# Open cards by feature

> **Superseded on 2026-11-04 by [`open_cards_2026-11-04.md`](open_cards_2026-11-04.md)** (board decision 77), and before that on 2026-10-23 by [`development_plan_2026-10-27.md`](development_plan_2026-10-27.md), which orders every open card, the scientific assessment's included. The text below is the state of 2026-10-08.

This file is the **feature view of the open cards**: the small cards that are still `todo`, grouped by the part of the product they touch, so one agent can take a whole feature in one go (the cards of a feature share files, test scans and measurement setups). It is not the status board. **Status lives in each task file**, in the `**Status:**` line right under the card's title; the board ([README.md](README.md)) is the history of the audit and the user's decisions. Every card listed here also carries a `**Feature:** <name>` line under its `**Status:**` line. This file is maintained by board-maintenance tasks only, never by a card branch (a finished card leaves the list when the next maintenance task removes its row, and a new follow-up card gets its `**Feature:**` line and a row here the same way).

List the open cards, and one feature's cards:

```bash
grep -H -m1 '^\*\*Status:\*\*' docs/remediation/tasks/T*.md | grep todo
grep -l '^\*\*Feature:\*\* Genomic track' docs/remediation/tasks/T*.md
```

State on 2026-10-08 (the 14 cards of 2026-10-07, 13 open and one in progress, plus the 11 cards of Structure routing: T226 `done`, approved by the user on 2026-10-08; T227 to T231 and T233 to T236 `todo` and ready; T232 `todo`, later). Next free card id: T237. "Decision" says whether the card waits for the user (**NEEDS A USER DECISION**) or states its own fix; a card that needs a decision can still be prepared up to the decision. One card is still one branch and one commit: "take a feature" means one agent works its cards in the order given, on stacked branches.

Structure routing is the one feature whose cards are meant to be taken in a fixed order, as a stack; its first card, the user's approval (T226), is done; its web cards (T231, T236) edit files that the Structure viewer and Step 2 tab cards also edit, so take those first. Taking features in parallel: the source files of Chemical-space scatter, Structure viewer and Step 2 tab, Figure export and Consolidated exports do not overlap, so different agents can take them at the same time. Every web card also extends `web/src/tests/frontendGuidelines.test.mjs`, so two web branches that run side by side meet in that one file (stack them or expect a textual conflict there). SVG focus ring shares `GenomicTrackCanvas.tsx` with Genomic track and `GcfNetworkGraph.tsx` with GCF network: take it after both.

## Genomic track

The `GenomicTrackCanvas` of the BGC page (Tracks 1 to 3, the locus tags, the popover, the keyboard and the phone).

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| 1 | [T208](tasks/T208-web-track-3-tool-names-take-two-fifths-of-a-phone-canvas.md) (M) | Track 3's tool names keep 94 of the 244 units of a 320 px canvas | Below a canvas width chosen with the render (about 376 units), draw each tool name on its own line above its row and start the data area at the canvas's left edge. | Stated fix |
| 2 | [T209](tasks/T209-web-track-cannot-be-panned-by-touch.md) (S) | The track pans by mouse only, so a phone cannot drag or pinch it | Replace the mouse handlers with Pointer Events and `touch-action: pan-y`, so a horizontal drag pans and two pointers zoom about their midpoint, the mouse unchanged. | Stated fix (unverified on a real touch device) |
| 3 | [T221](tasks/T221-web-forced-locus-tag-squeezed-to-a-smear-is-left-out.md) (XS) | A selected gene's locus tag with 8 to 20 px of room is squeezed to a smear | Hold a selected gene's squeezed tag to the same 20 px of room as an unselected one (the author's option B; A leaves T207's rule, C is a half-width rule). | **NEEDS A USER DECISION** (A, B or C) |
| 4 | [T220](tasks/T220-web-named-gene-popover-and-accessible-name-carry-the-locus-tag.md) (XS) | A named gene's popover and accessible name omit its locus tag | Add the locus tag after the name in the accessible name and as a `Locus tag:` row of the popover for a gene whose name is not its tag. | **NEEDS A USER DECISION** (the card is a proposal: "the user decides") |

- **Shared files:** `web/src/components/visualizer/GenomicTrackCanvas.tsx` (T208, T209, T220), `web/src/utils/trackLayout.ts` and `web/src/tests/trackLayout.test.mjs` (T208, T209, T221), `web/src/tests/frontendGuidelines.test.mjs` (all four; T220 and T221 must update the T207 scan that pins the current name, title and floors).
- **Order:** T208 first, because it changes how wide a gene arrow is on a phone, and the 390 and 320 px numbers of T220 and T221 (which genes have room for a tag) are measured on the final layout; T209 second (same canvas, same viewports); T221 and T220 when the user has answered.
- **Batch:** one session for T208 + T209 (both are how the canvas serves a phone: the same files and the same CDP harness at 390 and 320 px, touch emulation for T209), then T221 + T220 together once the user has answered both (the same arrow-tag and popover area, one answer round).

## Chemical-space scatter

The Discovery page's `ChemicalSpaceScatter` (the molecular-weight and QED figure).

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| 1 | [T210](tasks/T210-web-scatter-hover-popover-is-placed-from-drawing-units.md) (S) | The hover popover is placed from drawing units, away from its point | Compute the popover's `left` / `top` in the card's px from the SVG's offset, centre it on the point, clamp it to the card (flip it below when there is no room) and show it for the keyboard focus too, or say why not. | Stated fix |
| 2 | [T211](tasks/T211-web-scatter-axis-ticks-stop-at-800-and-a-point-on-an-axis-covers-a-label.md) (S) | MW ticks stop at 800 Da and a point on an axis covers a tick label | Draw the x ticks every 200 Da to the axis' end (thinned when they touch) and decide how a point near an axis stays clear of the labels (pad the domain, more margin, or keep it as a note). | Stated fix for the ticks; item 2 has three options left to the implementer (a padded domain changes what the axis states: ask the user if it is chosen) |

- **Shared files:** `web/src/components/discovery/ChemicalSpaceScatter.tsx`, `web/src/utils/scatterLayout.ts`, `web/src/tests/scatterLayout.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.
- **Order:** T210 then T211 (T211's option of padding the domain moves the points, so measure T210's popover again after it).
- **Batch:** both in one go: the same files and one measurement setup (the demo, the 40-point variant and the three-point variant at 1280, 1024, 768, 390 and 320 px, light and dark).

## Structure viewer and Step 2 tab

The Step 2 tab of the BGC page: `ChemicalStructureViewer`, `AssemblyRibbon`, `CatalyticDomainTable`, `RippPrecursorViewer`.

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| 1 | [T213](tasks/T213-web-tier-a-step2-tab-states-constants-where-the-record-holds-the-value.md) (S) | A Tier A cluster's Step 2 tab states constants where its record holds the value | Word the RiPP viewer's "not found", the ribbon's Release and Initiation caps and the domain table's header and line from the record (`ripp_hunter_method`, `termination_domain_present`, each row's `tool`). | Stated fix |
| 2 | [T214](tasks/T214-web-structure-viewer-status-badge-and-subtitle-cannot-break-a-long-recorded-token.md) (S) | The status badge and subtitle cannot break a long recorded token | Give the badge and the subtitle `[overflow-wrap:anywhere]` and extend T205's wrap scan to `ChemicalStructureViewer.tsx` and the other components of the tab. | Stated fix |
| 3 | [T219](tasks/T219-web-fullscreen-structure-viewer-is-not-modal-so-tab-reaches-the-covered-page.md) (S) | The Fullscreen structure viewer is not modal: Tab reaches the page it covers | Make the Fullscreen state a modal layer: `role="dialog"` with `aria-modal`, focus moves in and returns, Tab stays inside (or the page is `inert`), Escape closes. | Stated fix |

- **Shared files:** `web/src/components/structure/ChemicalStructureViewer.tsx` (T214, T219), `AssemblyRibbon.tsx` and `CatalyticDomainTable.tsx` (T213, and T214's scan fixes what it finds there), `web/src/tests/frontendGuidelines.test.mjs` (all three). T213 also touches `RippPrecursorViewer.tsx`, `utils/step2Record.ts`, `pages/VisualizerPage.tsx` and `docs/step_02_structure_prediction.md` §2.3; T219 also `README.md` (the T180 note on the fullscreen panel) and `.claude/rules/frontend.md`.
- **Order:** T213, T214, T219. T214's scan runs over the components T213 changes, and T219 edits the file T214 edits.
- **Batch:** T213 + T214 in one session (the same tab, the same copy of the demo plus a verification-only variant sample at 320, 360, 390, 768 and 1280 px); T219 right after them in the same session if the time allows, otherwise on its own (a keyboard probe on BGC_003, not a layout one).

## SVG focus ring

The three-stroke `SvgFocusRing` that every SVG figure draws for a keyboard-focused shape.

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| 1 | [T222](tasks/T222-web-svg-focus-ring-11-rays-still-under-3-to-1-over-text-and-dashed-edges.md) (S) | 11 of 43,856 rays of the focus ring still read under 3:1 | Choose between accepting them and measuring the ring by its whole perimeter, keeping the Track title and the network's id labels out from under the ring, or a fourth stroke. | **NEEDS A USER DECISION** (a, b or c) |

- **Shared files:** `web/src/components/common/SvgFocusRing.tsx`, `web/src/utils/selectedStroke.ts`, `web/src/components/visualizer/GenomicTrackCanvas.tsx` (the title text) and `web/src/components/network/GcfNetworkGraph.tsx` (the dashed edges and id labels), `web/src/tests/frontendGuidelines.test.mjs`.
- **Order:** after the user's answer and after T225 has landed (it edits `GcfNetworkGraph.tsx`); with option (b) also not beside the Genomic track cards.
- **Batch:** none; it is one card. The measurement scripts of T200 may have been wiped, so budget the capture pair (ring on and ring off, a ray every 0.25 px, both pixel ratios) as part of the card.

## Figure export

`ExportButton` and `utils/exportUtils.ts` (the SVG and PNG of the Track, the scatter and the network).

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| 1 | [T223](tasks/T223-web-exported-svg-carries-the-pages-interactive-scaffolding.md) (S) | The exported SVG carries the page's hit circles, tab stops and button roles | Strip `tabindex`, `role="button"`, `aria-expanded` / `aria-controls`, the interaction classes and fully transparent hit shapes from the export clone, once in the exporter; keep the `<title>` and `aria-label` texts. | Stated fix |
| 2 | [T224](tasks/T224-web-png-export-of-one-sheet-has-two-variants-in-its-header-band.md) (S) | The PNG of one sheet has two variants in its header band | Reproduce the two variants across fresh Chrome processes, find the cause (font fallback, text rendering of an SVG image, decode timing) and fix it in the sheet's markup, or record that the page cannot control it. | Stated investigation; it may end as "cannot be controlled from the page" (the card allows it); no user decision |

- **Shared files:** `web/src/utils/exportUtils.ts` (both), `web/src/utils/exportSheet.ts` (T223 if a pure rule can be written), `web/src/tests/exportSheet.test.mjs` (both), `web/src/tests/frontendGuidelines.test.mjs` (T223).
- **Order:** T223 then T224, so T224 measures the PNG of the final SVG.
- **Batch:** both in one session: one file, and one render setup (Export on the Track, the scatter and the network of a copy of the demo results).

## Consolidated exports

The files `funsuite consolidate` writes (`fungi_bgc_consolidated.json`, `.tsv`, `.gff3`, `.gbk`).

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| 1 | [T217](tasks/T217-genbank-export-reads-back-a-long-unbroken-qualifier-value-with-a-blank.md) (S) | A long unbroken GenBank qualifier value reads back with a blank | Either (a) a small `GenBankWriter` subclass that writes an unbroken value on one over-long line, or (b) keep Biopython's wrap and state in the dictionary that such a value reads back with a blank; tests pin IDs of 20, 41 and 120 characters. | **NEEDS A USER DECISION** (a or b: "the user decides if (a) is wanted") |

- **Shared files:** `src/funsuite_bgc_np/consolidation/genome_io.py`, `tests/test_consolidation.py`, `docs/data_dictionary.md` §4.C and §11.
- **Noted, no card:** the GFF3 writer (`ConsolidationEngine._export_gff3` in `consolidation/etl.py`) never percent-escaped its older attributes (`tools=a,b`, `function=...`, and with them `organism=`, `strain=`, the ids and the comma-joined lists of a gene): only the five captain attributes of T195 go through `gff3_attribute_value`. A `;`, `=`, `&`, `,` or `%` inside one of those older values would be read as GFF3 syntax by a strict reader. UNMEASURED here: no demo report was checked for such a character. If the user opens a card for it, it belongs in this feature and should be taken with T217 (the GFF3 tests are in `tests/test_consolidation.py`, beside T217's).
- **Batch:** T217 alone for now (it waits for the user); add the GFF3 card to it if one is opened.

## GCF network

The GCF network page (`GcfNetworkGraph`, its details drawer).

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| (running) | [T225](tasks/T225-web-gcf-drawer-left-open-can-still-hide-a-keyboard-focused-node.md) (S) | In progress: the open details drawer can hide a keyboard-focused node | Being executed now by a separate code card; its file is not edited here and the row is removed by the next maintenance task once its `**Status:**` leaves `todo`. | In progress |

- **Shared files:** `web/src/components/network/GcfNetworkGraph.tsx` (also T222), `web/src/utils/graphNavigation.ts`, `web/src/tests/frontendGuidelines.test.mjs`.

## Structure routing

The per-core routing of Step 2: each core enzyme gets a route (`A_ASSEMBLE`, `A_PARTIAL`, `B_HOMOLOGY`, `B_CLASS`, `REVIEW`, `SKIP`) from the files Step 1 already wrote, the locus rolls them up, and the engines, Steps 3 and 4, the exports and the pages follow. Decided and approved by the user on 2026-10-08 (D1 to D18; the 29 answers of the approval are recorded in T226) and not implemented. The design is [`docs/step_02_structure_routing.md`](../step_02_structure_routing.md) (decisions, the workflow of each route, gates, data contract, errata of the reference card, open questions), the per-BGC impact on the 116 BGCs of the author's host is [`docs/step_02_structure_routing_impact.md`](../step_02_structure_routing_impact.md), and the approved label mapping and iterative-NRPS lists are in `docs/step_02_structure_routing_mapping.md` (authoritative for the class names; the per-BGC impact was recomputed under it: 1 `A_ASSEMBLE`, 20 `A_PARTIAL`, 18 `B_HOMOLOGY`, 27 `B_CLASS`, 10 `REVIEW`, 40 `SKIP`). Every code card is `todo` and ready, each stating its place in the merge order; T232 waits for the user's go.

| Order | Card file | Title | Proposal | Decision |
| :-- | :-- | :-- | :-- | :-- |
| 1 | [T226](tasks/T226-the-user-approves-the-label-mapping-and-the-iterative-nrps-list.md) (S) | The user approves the label mapping and the iterative-NRPS list | Done on 2026-10-08: the user approved all 29 recommendations (the mapping's 22 questions and the design's Q1 to Q10); the answers are recorded in the card, the mapping and the design, and the code cards read them. No code. | **Done** (approved 2026-10-08); leaves this list at the next maintenance task |
| 2 | [T227](tasks/T227-step2-per-core-evidence-harvest-and-data-model.md) (M) | Step 2 harvests per-core routing evidence from the files on disk | Read the antiSMASH region GenBank (`aSModule`, KS subtype, `contig_edge`), the JSON `active_site_finder`, FunBGCeX's per-protein file and f-BGM's labels; record `cores` and `predictor_calls`; no routing. | Stated; ready (T226 is done) |
| 3 | [T228](tasks/T228-step2-classes-gates-and-roll-up-recorded-beside-the-old-gate.md) (L) | Classes, gates G1 to G6 and the roll-up, recorded beside the old gate (shadow) | The approved mapping as data, a test that every rule is classified, the pure router, `structure_route` / `route_reasons` / `mixed_locus` on the record; engines and `tractability_tier` untouched. Split from the user's T228. | Stated; ready (T226 is done) |
| 4 | [T229](tasks/T229-step2-analog-hit-and-hint-smiles-records.md) (S) | The analog hit and `hint_smiles` as separate objects | Names and similarity from the MIBiG top hit and the FunBGCeX Similar BGC (no structure); antiSMASH's `region_predictions` as `hint_smiles`, wildcard fragments flagged. | Stated; ready (T226 is done) |
| 5 | [T233](tasks/T233-step2-the-route-drives-the-engines.md) (L) | The route drives the engines; `tractability_tier` is a derived alias; T204's rule retires | RAIChU only for `A_ASSEMBLE`, MASPR only where the route needs it, RiPP and NRPS-like lose their SMILES, the alias derived in one place, T204's tests rewritten, A/B on the four samples. Split from the user's T228. | Stated; ready (T226 is done) |
| 6 | [T234](tasks/T234-step2-assembly-alternatives-up-to-the-cap-of-8.md) (M) | Alternative assemblies up to the cap of 8 | Where predictors disagree on an assembled core, try the alternatives (RAIChU), record them, flag a larger set. | Stated; ready (T226 is done) |
| 7 | [T230](tasks/T230-steps-3-and-4-carry-the-structure-route.md) (M) | Steps 3 and 4 carry the route | `structure_route` and a reason on the Step 3 and 4 records and TSVs; an empty compound-level value names the route; BGC-level tools unchanged for every route. | Stated; ready (T226 is done) |
| 8 | [T235](tasks/T235-cli-snakemake-and-web-runner-carry-the-structure-route.md) (M) | CLI, Snakemake and the web runner carry the route | The summary line, `structure_routes.tsv`, the rule's output, the web card and the job parameters. Split from the user's T230. | Stated; ready (T226 is done) |
| 9 | [T231](tasks/T231-web-the-interface-says-the-route-in-plain-words.md) (M) | The interface says the route in plain words | The five `=== 'Tier A'` comparisons, the funnel and the grid read the route; the stale Help entry "Tractability Tier B & C" goes. | Stated; ready (T226 is done) |
| 10 | [T236](tasks/T236-web-the-step-2-tab-shows-the-cores-their-routes-and-reasons.md) (M) | The Step 2 tab shows the cores, routes and reasons | A per-core table, the route notice, the analog-hit block and the `hint_smiles` block. Split from the user's T231. | Stated; ready (T226 is done) |
| later | [T232](tasks/T232-paras-parasect-local-a-domain-predictor-wrapper.md) (L) | A PARAS/PARASECT wrapper | A local A-domain predictor in its own env, models fetched at setup; opened only on the user's go. | Later; the user opens it |

- **Shared files:** `src/funsuite_bgc_np/step2_structure_predictor.py` (T227, T228, T229, T233, T234, T235), `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` (T227, T228, T229, T230, T234), `docs/step_02_structure_prediction.md` (T227, T228, T229, T233, T234, T236; its §2.3 is also edited by T213), `web/src/tests/frontendGuidelines.test.mjs` (T231, T233, T236 and every web card), `tests/test_step2_iterative_pks.py` (T233 rewrites it), `web/src/components/structure/ChemicalStructureViewer.tsx` (T231, T236; also T214, T219 of Structure viewer and Step 2 tab).
- **Order:** T226, T227, T228, T229, T233, T234, T230, T235, T231, T236, stacked (each on the branch of the card it depends on); T232 whenever the user opens it, after T233. T226 (the user's approval) is done, so the code cards start in this order.
- **Batch:** phase 1 as one stack (T227 to T229, then T233 and T234), phase 2 (T230 then T235) next, phase 3 (T231 then T236) last and after T213, T214 and T219 so the Step 2 tab is not edited by two stacks. Each card is still one branch and one commit.
