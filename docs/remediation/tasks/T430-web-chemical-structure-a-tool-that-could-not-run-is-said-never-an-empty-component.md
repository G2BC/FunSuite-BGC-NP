# T430 · Web: the Chemical Structure page and tab say which tool could not run and draw no empty component

**Status:** done (branch `t430-web-chemical-structure-tool-states`, <this commit>; scope: the Chemical Structure page `#/chemical-structure`, the BGC page's Chemical Structure tab and the Explorer's three Chemical Structure columns; `npm --prefix web test` 1617 tests / 1599 pass / 0 fail / 18 skipped (base 1537 / 1519), `npm --prefix web run build` green, `python -m pytest -m "not integration" -q` 5641 passed, `ruff check src workflow tests` 0; measured in headless Chrome 155 on real trees made by the real producers, base `origin/main` `70d5d58a` against the branch, light and dark, 1280 / 390 / 320 px: 524 findings on 192 of 224 page states on the base, 0 on the branch, the tool that gave nothing named with its recorded reason in 78 of 78 checks (base 22); not run: Firefox, Safari, a real phone, a whole-genome sample, a web job end to end, a real BGC-MAP failure from the driver (the pre-flight failure is real, the driver's own is not); follow-up card T434)

**Feature:** Five steps (web)

Web, phase 1 · effort L · depends on: T429 (its branch: `utils/toolStates.ts`, `components/common/ToolStateNote.tsx`, `web/src/tests/resultStates.test.mjs` and `htmlReader.mjs` are the pieces to extend) · decision 52

## Why this card exists

T429 applied the user's rule of 2026-10-22 ("when a tool as classyfire is not able to run. This information must be shown in the web
interface. do not show empty frontend components.", board decision 52) to the Chemical Classification and Bioactivity & Properties
pages and tabs and built what the other steps need: one reader of every tool's state, three components that say it, and a test
that renders the real components and fails an empty one. It split the other three steps into T430 (this card), T431 (BGC Mining)
and T432 (BGC Annotate), each with the inventory below, read from the code on `origin/main` `521bf707` (2026-10-22).

## Decided (decision 52, as T429 worded it)

1. A page, card, tab, table cell, tree, chart or chip whose tool did not run, failed, was skipped or was withheld says so: the tool's
   name, a state word and the reason the producer recorded, in the record's own words (T125: nothing inferred, no default, "The
   record gives no reason." when a producer records none).
2. No empty component: a component with nothing to show is not drawn, and the page or tab says it with the shared pieces. A tool that
   gave no answer for every cluster is said ONCE at page level; a row or cell carries only the state word and points at it. An
   opt-in tool the run did not ask for (PARAS here) is one plain line, never a card or a row.
3. Read the states through the existing one-reader helpers (`serviceReasons.ts` for every `<tool>_error`, `structureCompleteness.ts`
   for `metadata.withheld`, `structureRoute.ts`, `chemicalStructureRecord.ts`, `chemicalStructureProblems.ts`) and extend
   `utils/toolStates.ts`; do not add a second reader. A Python producer that truly records nothing gets a small additive record
   field, wired `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs` together (T429 did this for
   `metadata.bgc_mac_error` and `metadata.admet_ai_error`).

## What the step shows today (verdicts: OK says tool + state + recorded reason; PARTIAL says something less; EMPTY says nothing)

State legend: S1 answered; S2 the route holds no structure engine (Homology analog, Class only, Needs review, Skipped); S3 Partial
route (building blocks, no SMILES); S4 a tool failed with a recorded warning (`metadata.chemical_structure_warnings[]`); S5 partial
structure withheld; S6 failed, skipped or not asked with no per-record reason; S7 opt-in not requested (PARAS); S8 older report;
S9 routing failed; S10 no Chemical Structure record for the BGC.

| # | Component (page or tab) | Tool | States | Today with no data | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| A1 | `TractabilityFunnel` "Synthesized Structures" stage (`#/chemical-structure`) | RAIChU | S1-S4, S6, S10 | always a card, even at 0 ("0", "of N", "RAIChU 2D chemical scaffolds"); no state, no reason | PARTIAL |
| A2 | `TractabilityFunnel` "Drug-Like Scaffolds" and "High Bioactivity Hits" stages | ADMET-AI, bioactivity scores | - | dashed note: "Not computed: ADMET-AI produced no QED for this sample." / "...no bioactivity predictor is wired." (page constants) | PARTIAL |
| A3 | `TractabilityFunnel` route strip (six route buttons) | structure routing | S2, S3, S8-S10 | zero-count routes drawn as buttons with "0"; **a routing-failed record (S9) is counted in the older-report group** ("Bypassed (route not recorded)") | OK for S2, S3, S10; wrong for S9 |
| A4 | `PartialStructureSummary` | RAIChU, BGC-MAP | S5 | `null` unless partial; then a note | OK |
| A5 | `MoleculeGallery` empty card ("No 2D Synthesized Structures Found") | RAIChU | S2-S4, S6, S10 | animate-pulse icon card; with a route filter "N clusters are Class only and hold no structure"; else "No clusters currently match the active filter or have pre-computed RAIChU chemical structures." Neither says whether RAIChU ran or failed | PARTIAL (a card with only a sentence) |
| A6 | `MoleculeGallery` card drawing | RAIChU | S1, S4, S5 | no SVG: the SMILES as text, nothing about the diagram (`raichu_details.svg_error` unread here) | PARTIAL |
| A7 | `MoleculeGallery` "BGC-MAP" tile | BGC-MAP | S1, S3, S5, S6 | score, or "Not scored" + recorded reason (S5), else the bare text "N/A" | EMPTY for S3, S6 |
| A8 | `MoleculeGallery` "QED Score", "Top Bio", chemotaxonomy line | ADMET-AI, NP-Classifier, ClassyFire | - | "N/A", inline "Not computed", **the invented fallback text "Synthesized Natural Product"** | PARTIAL; the fallback says something the record does not |
| B1 | BGC page tab label chip (count of A domains) | A-domain predictors | S1-S3 | a bare number, "0" for a Partial or RiPP record | PARTIAL |
| B2 | `ChemicalStructureViewer` no-record card | Chemical Structure step | S10 | card "No Chemical Structure Prediction Available" / "This BGC has no Chemical Structure record." | PARTIAL |
| B3 | viewer header: route badge, subtitle, `StructureRouteNote` | structure routing, RAIChU | S1-S3, S8, S9 | route word, the deciding reason verbatim; **S9 is worded "Route not recorded: this report was written before the structure routing"** | OK for S1-S3; wrong for S9 |
| B4 | `BypassedNotice` | structure routing | S2, S8, S9 | route word + `metadata.reason`; for S8 and S9 "The Tractability Gate bypassed its class" (the gate is retired) | OK for S2; PARTIAL for S8, S9 |
| B5 | `PartialStructureNotice` | RAIChU, FunSuite wildcard check | S5 | `null` unless partial; then the recorded reason and provenance | OK |
| B6 | `ChemicalStructureProblemsNotice` (inside the viewer) | RAIChU, RiPP hunter, antiSMASH files, routing evidence, PIKAChU hint drawing, PARAS join | S4, S9 | `null` when none; else "N problems" with each `chemical_structure_warnings` message verbatim. **The only place a recorded failure reason appears** | OK |
| B7 | viewer canvas | RAIChU | S1-S4, S6 | no SVG, a SMILES card; or "No chemical scaffold was generated on the {Route} route." (S2) / "...for this cluster." (S3, S4, S6: names neither tool nor state) | PARTIAL |
| B8 | viewer tiles "Monomers", "Cyclization" | RAIChU, RiPP hunter | S1-S3, S8 | S2 "Not predicted: {Route}" / "Not run: {Route}"; **S3 prints the value "0 units"** (an empty list worded as a finding) | PARTIAL |
| B9 | viewer tile "BGC-MAP Match" | BGC-MAP | S1-S3, S5, S6 | score, "Not scored" + reason, "Not run: {Route}", else bare "N/A" | EMPTY for "N/A" |
| B10 | viewer tile "Synthesis Engine" | RAIChU, antiSMASH, Stachelhaus-NN, PARAS, MASPR, RiPP hunter | S1-S3, S8 | `tools_executed`, else "Not recorded", S2 "Not run: {Route}" - **which contradicts `tools_executed` when a fused PKS-NRPS in a Homology analog locus had its A domains called** | PARTIAL |
| B11 | `BgcMapScorecard` (always drawn, S10 too) | BGC-MAP | S1-S3, S5, S6, S10 | S5/S2 say it in the record's words; **S3, S6, S10, RAIChU failed: a grey gauge with "N/A", badge "Not Evaluated" and a static description** | EMPTY for S3, S6, S10 |
| B12 | `RippPrecursorViewer` | RiPP hunter (FunSuite regex) | S1, S3, S4, S6 | "The precursor search did not run: {raichu_details.error}" (recorded); "The RiPP precursor hunter did not run for this cluster." (the recorded `ripp-hunter` warning with its reason sits only in B6); "No motif supported a leader/core boundary for this cluster." (web-worded, the producer records no reason) | PARTIAL |
| B13 | `FunbgcexRippCallBlock` | FunBGCeX RiPP call | S1, S3 | `[]` -> "FunBGCeX called no RiPP precursor in the clusters of this BGC." **ambiguous in the producer: also written when FunBGCeX has no cluster for the BGC or no analysis file** | PARTIAL |
| B14 | `ChemicalStructureRoutingPanel` | - | S8, S9 | `null` for a record with no route: no panel, no note | silent |
| B15 | `CoreRouteTable` (reasons, per-core table, Details) | structure routing; antiSMASH, FunBGCeX, f-BGM; A-domain predictors | S1-S3 | verbatim reasons, "No routing tool ... named a core enzyme"; cells "antiSMASH 3 / FunBGCeX not counted" (does not say whether FunBGCeX ran); KS "-" with sr-only "none recorded" | OK for reasons; PARTIAL for the tool columns |
| B16 | `AnalogHitBlock` | MIBiG KnownClusterBlast, FunBGCeX Similar BGC | S1, S8 | `[]`: "No characterised cluster is recorded as similar to this one (...)" - names the tools, no reason (the producer records none) | PARTIAL |
| B17 | `HintSmilesBlock` (text) | antiSMASH nrps_pks core structure | S1, S8 | `[]`: "No antiSMASH core structure is recorded for this cluster's region." (no reason: the record does not tell no region, no JSON, no prediction) | PARTIAL |
| B18 | `HintDrawing` | PIKAChU | S1, S4, S8 | "Not drawn: the Chemical Structure step recorded no drawing of this SMILES (the ... warnings name a SMILES PIKAChU could not draw)" - the PIKAChU message itself shows only in B6 | PARTIAL |
| B19 | `AssemblyRibbon` | RAIChU, A-domain predictors | S1-S4 | S2 names the route; S3/S4/S6 "No collinear assembly monomers predicted for this cluster." (reads as a finding); constant caps "Loading Initiation" / "Release TE / Cyclization" | PARTIAL |
| B20 | `CatalyticDomainTable` | antiSMASH, Stachelhaus-NN, MASPR, PARAS | S1-S3, S6 | empty: "...recorded no adenylation (A) or acyltransferase (AT) domains..."; a domain nobody called shows "N/A" x3 and "-" | PARTIAL (EMPTY for the N/A cells) |
| B21 | PARAS surface (B6, B10, B15, B20) | PARAS (opt-in) | S4, S7, S1 | not requested: nothing drawn (intended); join refused: a line in B6; nothing says "PARAS was requested" | OK |
| B22 | MASPR surface | MASPR (CLI only) | S1, S6 | a domain MASPR failed on shows "N/A"; `maspr_note` and the report-level `maspr.warnings` never read | EMPTY (unreachable from a web job) |
| C1-C3 | `BgcDataGrid` columns "Structure route", "Structure", "BGC-MAP" (`#/bgcs`) | structure routing, RAIChU, BGC-MAP | S1-S5, S9, S10 | route badge or "No Chemical Structure record"; "2D Model"/"Partial model" else a bare "-"; score / `WithheldValue` else a bare "-" (S9 shows the old tier word) | PARTIAL; "-" is EMPTY |

## Recorded by the producer, never read by the web (the merged dataset carries only each BGC's `structure_prediction`)

`metadata.bgc_map_warnings[]` (the only reason BGC-MAP produced no score), `bgc_map_skipped`, `bgc_map_scored`, `bgc_map_withheld`,
`metadata.bgc_map_method`, `raichu_structures_failed`, `hint_svgs_failed`, the sample-wide warnings with `bgc_id: null` (copied per
BGC only for records that have domains or hints: a Class-only record never carries the antiSMASH-file warnings), the domain
`metadata` (`maspr_note`, `paras_note`, `low_confidence_reason`, `sequence_note`), the report's `metadata.maspr` and `metadata.paras`
(so the web cannot say "PARAS was requested"), `structure_alternatives[]`, `alternatives_search`, `structure_source`,
`raichu_pathway_svg`.

## Tools and states for which the producer records NO reason

BGC-MAP per record (not asked for a Partial or bypassed route, not asked because RAIChU gave no SMILES, failed, skipped: only
`bgc_map_match_score = null` and `bgc_map_method = not_computed`; the failure reasons are in the report-level list); RAIChU skipped
(`--skip-raichu`, `--engine maspr|antismash`); the RiPP hunter skipped (`--skip-ripp`) or run with no finding; `hint_smiles == []`,
`analog_hit == []` and `funbgcex_ripp_calls == []` (no region / no JSON / no prediction / not run are one value); `module_counts.funbgcex
== null`; an A domain nobody called (only MASPR and PARAS record `*_note`); PARAS "requested" as a per-record field.

## Task

1. **Python, small and additive, one `models.py` -> `bgc.ts` -> dictionary -> `dataIngestion.test.mjs` change** in the way of T429's
   `bgc_mac_error`: `metadata.bgc_map_error` (`skipped (--skip-bgc-map)`, the report's `bgc_map_warnings` text for the BGC, or the
   run-wide one); a recorded state for "RAIChU not run" and "RiPP hunter not run" with the flag that skipped it; make the empty-list
   cases of B13, B16 and B17 distinguishable if the producer can (`null` = not looked up versus `[]` = looked up, nothing found) -
   or say in the Outcome that it cannot and word the three components as "none recorded".
2. **Extend `utils/toolStates.ts`** with the Chemical Structure tools (RAIChU, BGC-MAP, antiSMASH / Stachelhaus-NN A-domain calls,
   MASPR, PARAS (opt-in), the RiPP hunter, PIKAChU's hint drawing) and the structure route as the reason of a route that runs no
   engine (`structureRoute.ts` stays the only reader of the route words; a route reason is its word, not `A_ASSEMBLE`).
3. **The page** (`#/chemical-structure`): a `ToolStatesPanel` for the step; the funnel's stage cards, the gallery card and the
   BGC-MAP tile say a state or are not drawn; an empty gallery is the page's statement, not a card with a sentence; no
   "Synthesized Natural Product" fallback; the route strip does not draw a zero-count route as a button with a number unless the
   route filter needs it (decide with the funnel's own tests) and counts S9 as "routing failed", not as an older report.
4. **The tab**: `BgcMapScorecard` and the viewer's tiles draw a value or are replaced by the list of what gave nothing
   (`ToolStatesList`), with BGC-MAP's recorded reason; "0 units" and the "N/A" cells go; the Synthesis Engine tile stops
   contradicting `tools_executed`; S9 gets its own words (the recorded `metadata.reason` and the `routing` warning, not "written
   before the structure routing"); the constants that stand in for results (ribbon caps, domain-table header, "Synthesized Natural
   Product") are said as what they are or removed.
5. **Tests**: register every result component of `components/structure/` and `components/discovery/` in the scan of
   `frontendGuidelines.test.mjs` (T429's `RESULT_COMPONENTS`), render them with real records in `resultStates.test.mjs` (real
   Chemical Structure records of a tree whose BGC-MAP failed and one with `--skip-bgc-map`, made by the real producer), and update the
   T188, T203, T231, T236, T239, T244 scans that pin the sentences this card changes. Re-measure base against branch in headless
   Chrome as T429 did (empty components and missing reasons on each side, 1280 / 390 / 320 px, light and dark).
6. Documentation: `docs/chemical_structure.md`, `docs/data_dictionary.md` §7, README, CLAUDE.md's Frontend stack, the Help page.

Verify: `python -m pytest -m "not integration" -q`, `ruff check src workflow tests`, `npm --prefix web test`, `npm --prefix web run build`,
the headless measurement. Commit: `feat(web): say which Chemical Structure tool could not run and draw no empty component`

## Outcome

**What changed.** The Chemical Structure page and tab follow decision 52 (T429's rule): a card, tile, gauge, ribbon, table or block is drawn only for a result, and every
tool that gave a cluster, or the sample, nothing is named once with a state word and the reason the producer recorded.

| Component (card inventory row) | Before | Now |
| :--- | :--- | :--- |
| A1 funnel "Synthesized Structures" | a card "0 of 9" whatever RAIChU did | RAIChU's state over the sample (`StageToolState`) when no cluster holds a structure |
| A2 funnel "Drug-Like Scaffolds" / "High Bioactivity Hits" | page constants ("ADMET-AI produced no QED") | the state and recorded reasons of ADMET-AI and of the scores |
| A3 route strip | six buttons with their zeros; a routing failure counted as "Bypassed (route not recorded)" | a button only for a route some cluster took (the chosen one stays); **Routing failed** is its own group |
| A5 gallery empty card | animated icon + a sentence | not drawn (the page's panel says it); with a filter, one plain statement |
| A6 gallery card without a diagram | the SMILES alone | "No diagram: <raichu_details.svg_error | The record gives no reason.>" |
| A7 / B9 / B11 BGC-MAP tile, tile and gauge | "N/A", "Not Evaluated", a gauge, a static description | the tile is the state word (pointing at the page row); the gauge is drawn for a score only |
| A8 QED / Top Bio tiles, chemotaxonomy line | "N/A", "Not computed", the invented "Synthesized Natural Product" | a tile only for a value; no invented label |
| B1 tab label count | "0" for a Partial or RiPP record | none |
| B2 no record | a card "No Chemical Structure Prediction Available" | the list of tools, each "Not run" |
| B3 / B4 route words, S9 | a routing failure read as an older report ("Route not recorded", "Tractability Gate") | "Routing failed", the producer's `metadata.reason`, its warning in the problems notice and the list |
| B7 canvas, B8 / B10 tiles | a sentence in an empty canvas; four tiles of "Not run: Class only"; "0 units"; the engine tile contradicting `tools_executed` | no canvas without a drawing or a SMILES; a tile only for a value; the engine tile is read from the record whatever the route |
| B12 RiPP card, B13 FunBGCeX block | a card of "Family not determined" for a hunter that did not run; "called no RiPP precursor" | drawn for a hunter candidate or a FunBGCeX call only |
| B14-B17, B19, B20 routing panel, ribbon, domain table | frames with sentences; "N/A" cells; constant caps "Loading / TE / Cyclization" | not drawn when empty; the evidence the record holds none of is ONE line; a domain nobody called says "No call" with `sequence_note` / `maspr_note` / `paras_note`; the caps are "Start" and "End" (+ RAIChU's own release word) |
| B18 hint not drawn | a pointer to the warnings | the PIKAChU warning printed |
| B21 PARAS | silent | a row when requested, else one plain "Not requested (opt-in)" line |
| C1-C3 Explorer columns | route badge, "-", "-" | the route badge ("Routing failed" for S9), a state word with the reason as tooltip |

**Python (small, additive; one `chemical_structure.py` -> `models.py` -> `bgc.ts` -> `data_dictionary.md` §7.B -> `dataIngestion.test.mjs` change).**
`metadata.bgc_map_error` (`record_bgc_map_misses`, after the driver run: `skipped (--skip-bgc-map)`, else the report's BGC-MAP warnings of that BGC and the run-wide
ones; none for a partial structure, which keeps `metadata.withheld.bgc_map`, and none for a miss with no warning), `raichu_error` (`skipped (--skip-raichu)` /
`skipped (--engine <engine> runs no RAIChU)`), `ripp_hunter_error` (`skipped (--skip-ripp)` or the `ripp-hunter` warning text) and `paras_requested` (`true` only on a
`--paras` run; a report without the flag is byte for byte what it was). Ten tests in `tests/test_chemical_structure.py` and four assertions in `tests/test_ripp.py`.

**Web.** `toolStates.ts` gains six tools and `structureToolState()` (a tool that does not apply to a record returns `null`: not counted, not listed);
`structureRoute.ts` stays the only reader of the route (`routingFailed`, `routeHoldsNoStructure`, `partialRouteReason`, `parasCalled`, the `ROUTING_FAILED` group, the hint
drawing's reason); `ChemicalStructureTab` composes the tab (the page keeps the selected domain); `noEngineWords()` shrank to the route, the subtitle and the one
sentence the list gives RAIChU, BGC-MAP and the A-domain predictors of a record whose route runs no engine; `ToolStatesList` gained `groupSame` (tools sharing a state and a
reason are one row), and `ToolStateNote.tsx` three pieces (`ToolStateInline`, `StageToolState`, `NothingRecordedLine`).

**Tests.** `chemicalStructure.scenarios.json` (760 KB: eight runs, the real records, merged by the server's own `merge_step_reports`; the drawings stored once);
`toolStates.test.mjs` (+41 tests, 27 mutants of the module), `resultStates.test.mjs` (+20: every page and tab of every situation, no empty component),
`chemicalStructureRecord.test.mjs` (rewritten: 48 tests, 39 mutants), `structureRoute.test.mjs` (+8 mutants and the failed-routing checks), `frontendGuidelines.test.mjs` (a T430 block: every component of
`components/structure` and `components/discovery` registered with its guard, 20 mutated sources; the T113, T175, T188, T203, T205, T231, T233, T236, T239, T244, T253 scans
updated to the new shape), `dataIngestion.test.mjs` (the four keys).

**Real trees (method (b)).** One sample (Af293 chromosome 6, 9 BGCs, one Assembled), the real `funsuite chemical-structure` of this branch in `funsuite-raichu` on APFS clones of
T429's tree: `skipmap` (`--skip-bgc-map`), `skipall` (`--skip-raichu --skip-bgc-map --skip-ripp`), `paras` (`--paras`); the same `process_sample` called from Python for
`mapnotready` (BGC-MAP asked with an empty asset directory: the real pre-flight text, 1,749 characters, recorded on the record) and `routefail` (the route of every cluster
raises: the real routing-failed record); `older` (T429's tree: code that predates the keys) and `mapok` (T429's `mac` tree: a real BGC-MAP score, 0.3018). The demo's RiPP
BGC_002 really records "no antiSMASH region of scaffold NC_007199.1 overlaps the BGC's span ..." for the hunter. `nostep` is the tree with no Chemical Structure report.

**Measured (method (c)), headless Chrome 155, the base `origin/main` `70d5d58a` against the branch, 9 trees x the page, the Explorer and the Chemical Structure tab of six
clusters, light and dark at 1280 px, and `skipmap` / `routefail` / `mapnotready` also at 390 and 320 px (224 page states per side).** Findings are the in-page probe's
(an empty list or table body, a card with only its title or only a placeholder, and the sentences and placeholders the card replaced):

| | Base | Branch |
| :--- | :--- | :--- |
| findings | 524 on 192 of 224 page states: "Not run: ..." 96, "Not predicted: ..." 96, `N/A` 74, "Not Evaluated" 58, "Not recorded" 42, "0 units" 40, "No collinear assembly monomers predicted" 40, "Family not determined" 26, "No 2D Synthesized Structures Found" 8, "No motif supported" 6 | 0 |
| the tool that gave nothing named with its recorded reason | 22 of 78 checks | 78 of 78 |
| sideways page scroll | 0 | 0 |
| text of the new components under 12.3 px or under 4.5:1 against its composited background | not applicable | 0 |

The `CASSIS boundaries` card of the BGC page (a collapsed disclosure, a button with `aria-expanded`) is not counted on either side.

**What stays unverified.** Firefox, Safari, a real phone; a whole-genome sample (the page's many-reasons disclosure was exercised with the nine routing failures); a web job end to end
(the web runner runs the same `funsuite structure` and `process_sample`); a BGC-MAP that failed inside the driver (its pre-flight failure is real, the per-BGC upstream error is the
producer's code under a unit test); keyboard use of the new pieces (they hold no control of their own: the cells and the list are text, the disclosures are T429's).

**Found and not done.** (1) `analog_hit`, `hint_smiles` and `funbgcex_ripp_calls` are one empty list whether the search found nothing or could not run, so the tab says in one plain
line that the record holds none and does not say why (T434 asks for a record field that tells them apart). (2) The Explorer prints a state word in each cell of its Structure and
BGC-MAP columns; a column nobody filled should be said once above the grid, which is one decision with T431 (T434). (3) `CoreRouteTable`'s A-T module cells keep "FunBGCeX not
counted": the record carries `null` and not whether FunBGCeX ran. (4) The CLAUDE.md and README T429 bullets still say the Chemical Structure views are owed to T430; I added a T430 bullet
beside each instead of editing the shared sentence (T431 and T432 edit it too): reconcile when the three merge.

**Decision needed from the user.** None.
