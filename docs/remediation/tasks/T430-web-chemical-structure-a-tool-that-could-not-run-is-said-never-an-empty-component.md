# T430 · Web: the Chemical Structure page and tab say which tool could not run and draw no empty component

**Status:** todo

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

(empty until the card is run)
