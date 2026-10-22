# T431 · Web: the BGC Mining pages and tabs say which tool could not run or was not asked, and draw no empty component

**Status:** todo

**Feature:** Five steps (web)

Web, phase 1 · effort L · depends on: T429 (its branch: `utils/toolStates.ts`, `components/common/ToolStateNote.tsx`, `resultStates.test.mjs`) · decision 52

## Why this card exists

T429 applied the user's rule of 2026-10-22 ("when a tool as classyfire is not able to run. This information must be shown in the web
interface. do not show empty frontend components.", board decision 52) to the Chemical Classification and Bioactivity & Properties
steps and left BGC Mining, Chemical Structure (T430) and BGC Annotate (T432) to their own cards. This is the inventory of BGC Mining
read from the code on `origin/main` `521bf707` (2026-10-22), with the decision's rules.

## Decided (decision 52, as T429 worded it)

1. A page, card, tab, table cell, tree, chart or chip whose tool did not run, failed, was skipped or was withheld says so: the tool's
   name, a state word and the reason the producer recorded, in the record's own words (T125: nothing inferred; where a producer records
   none, "The record gives no reason.").
2. No empty component: a component with nothing to show is not drawn and is replaced by that statement. A tool that gave nothing for
   every BGC is said ONCE at page level; rows and cells carry the state word and point at it. An opt-in tool the run did not ask for
   (starfish, f-BGM, CASSIS and CoreFinder are off in the launcher's defaults) is one plain line naming it, never a card, a track or a row.
3. Read the states through the one-reader helpers (`toolRuns.ts`, `boundaryProvenance.ts`, `captainOrientation.ts`, `novelty.ts`,
   `mibigScore.ts`, `cassisBoundaries.ts`, `bigscapeNetwork.ts`, `serviceReasons.ts`) and extend `utils/toolStates.ts`; add no second
   reader. A Python producer that truly records nothing gets a small additive record field wired through `models.py` -> `bgc.ts` ->
   `docs/data_dictionary.md` -> `dataIngestion.test.mjs` together, or the card says it records nothing.

## What the step shows today

Mining state in the loaded dataset: `tools_detected`, `metadata.tool_runs[tool].{predictions,notes}`, `metadata.bigscape`
(`status`, `reason`), `starfish_captains`, `metadata.captain_max_distance_bp`, each evidence's `metadata.boundary_method` and
`boundary_note`, `mibig_top_hit`, `funbgcs_similar_bgc`, `gcf_id`, `cassis_boundaries`, `cassis_boundary_evidence`. **Read by no
view:** `metadata.corefinder` (`status`, `reason`, `error`), `metadata.parameters.bgc_mining` (web jobs only: the only field that
separates "not requested" from "requested and absent", and the only dataset trace of the MIBiG search being skipped),
`metadata.total_raw_predictions`, per-gene `annotations.corefinder_*` and `origins[]`. A mining-tool failure mostly aborts the run
(`discover_bgcs` and BiG-SCAPE raise), so only CoreFinder's failure reaches a dataset.

| # | Component (page or tab) | Tool | Today with no data | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `NoBgcNotice` (every results page with no BGC) | every parsed mining tool | "Tools that reported, with what each one produced:" and `ToolRunsList` ("antiSMASH: ran, 0 predictions" + notes); a tool absent from `tools_detected` is not mentioned | PARTIAL |
| 2 | `KpiBanner` "Consolidated BGCs" | consensus | counts (+ "N BGC(s) is an anchor gene only") | OK |
| 3 | `KpiBanner` "Multi-Tool Agreement" | all mining tools | "0.0%" and "0 BGCs backed by >=3 tools": never says which tools were in the run | PARTIAL |
| 4 | `KpiBanner` "Candidate captain" tile | starfish | count / "0" / "-"; subtext "starfish found no candidate captain in this genome." / "starfish was not run for this sample." (inferred from absence in `tools_detected`) / "ran, but this report was consolidated before FunSuite recorded candidate captains" | PARTIAL: "not run" is inferred; an opt-in tool gets a tile |
| 5 | `KpiBanner` "GCF Clusters & Novelty" | MIBiG KnownClusterBlast; BiG-SCAPE | "X% Novel" + "BiG-SCAPE skipped" (without `bigscape.reason`) / "BiG-SCAPE not run"; **"Novel" is computed from the absence of a hit, so a skipped MIBiG search reads "100.0% Novel"** | BiG-SCAPE half PARTIAL; MIBiG half EMPTY |
| 6 | `ClassDistribution` | consensus class | donut + legend | OK |
| 7 | `MobilomeRadar` "Candidate captains by family" (also the zero-BGC branch) | starfish | a card with the run-state sentence and the fixed "Starship elements ...: Not computed" line | PARTIAL: a card for a possibly un-requested tool |
| 8 | `ToolOverlapMatrix` chart | antiSMASH, CoreFinder, f-BGM, FunBGCeX, SMIPS, CASSIS, ICSBGC | rows only for tools with a prediction on >=1 BGC; with none, a card titled "Multi-Tool Consensus Overlap Matrix": "No multi-tool prediction overlaps detected in the active dataset." (which also drops the Tool runs list). SMIPS is still listed in `standardTools` though it is no longer a Step 1 producer | PARTIAL / EMPTY |
| 9 | `ToolOverlapMatrix` "Tool runs" (`ToolRunsList`) | every parser that found output | "ran, 0 predictions" / "n predictions" / the name alone (CoreFinder, older report) + notes; omitted when `tool_runs` is absent; a tool not selected or not detected is never listed | PARTIAL |
| 10 | `AnchorOnlyNote`, `ConsensusBadge` (coordinates cell, track header) | icsBGC and any anchor-only evidence | "Anchor gene only" / "anchor-only evidence: no boundary computed"; the recorded `boundary_note` (the reason) is not printed there | PARTIAL |
| 11 | `NearestCaptainCell` (top hits, Explorer) | starfish | short text when captains exist ("None on this contig"); in the other states a bare "-" (`aria-hidden`; the sentence only in title and sr-only) | PARTIAL |
| 12 | "Top MIBiG Hit" cell + `FunbgcsEntryChip` | MIBiG KCB, FunBGCeX Similar BGC | italic "Novel candidate" for ran-no-hit, skipped and not-run alike | EMPTY for state |
| 13 | Explorer "GCF ID" | BiG-SCAPE | italic "Unclustered" for singleton, skipped and not-run alike (`metadata.bigscape` unread) | EMPTY for state |
| 14 | `FacetedFilters` | MIBiG | the "Min MIBiG hit score" slider is always drawn, even when no BGC has a hit | PARTIAL |
| 15 | `BgcDataGrid` empty body row, "No biosynthetic gene clusters match the active filters." | - | filter state, not a tool state | OK (n/a) |
| 15b | `BgcDataGrid` columns "QED" and "Top Bioactivity" (Explorer; they show the Bioactivity & Properties tools' results, left to this card because PR #325 (T368) edits the same file) | ADMET-AI, bioactivity scores | "Withheld" + recorded reason, else a bare "-"; "Top Bioactivity" is "Not computed" in **every** row (a column nobody can fill) | EMPTY for "-" and for the Top Bioactivity column: draw the column only when a cluster has a score and print `bioactivityToolState(bp, 'admet_ai').word` in the QED cell (T429's `utils/toolStates.ts`) |
| 16-18 | `GcfNetworkGraph` caption, "No Gene Cluster Families" card, no-edge overlay, drawer, legend | BiG-SCAPE | completed / skipped (with the recorded reason) are said; **absent: "No BiG-SCAPE run recorded" with two guessed causes, neither recorded** (`parameters.bgc_mining.bigscape.run` unread); the stats line "GCFs: 0 Families..." is always printed | OK for completed and skipped; PARTIAL for absent |
| 19 | `GcfNetworkGraph` drawer rows "MIBiG hit", "FunBGCs entry" | MIBiG, FunBGCeX | italic "Novel candidate"; the FunBGCs row omitted | EMPTY for state |
| 20 | `GcfNetworkGraph` canvas when a filter excludes every node | - | an SVG with no node and no on-canvas message ("No BGC matches the active filters." only inside the closed node list) | EMPTY (filter state) |
| 21 | Track 1 (`GenomicTrackCanvas`), `MiniMap` | antiSMASH gene kinds, CoreFinder labels | role source is the word "BGC Mining tools" (names neither tool); with `genes = []` Track 1 has only its title, the minimap a baseline, no message | EMPTY for `genes = []`; PARTIAL provenance |
| 22 | Track 2 "Candidate captain" | starfish | the run-state sentences or "No candidate captain on contig X." | PARTIAL (track drawn for a possibly un-requested tool) |
| 23 | Track 3 "Individual Tool Evidence (N tools)" | each tool with a prediction | one row per tool with a prediction; no row or word for a tool that ran (`tool_runs`) and did not predict this BGC, or was not in the run | PARTIAL |
| 24 | Track 1 CASSIS island bracket | CASSIS | drawn only when set; otherwise nothing and no word | EMPTY (silent) |
| 25 | `CassisBoundariesCard` | CASSIS, antiSMASH's CASSIS | `null` when the list is absent and when no entry is readable | EMPTY (null) |
| 26 | `GeneFeatureTable` | antiSMASH, CoreFinder | with `genes = []`: chip "0 genes" and a table with only its header | EMPTY |
| 27, 28 | `MobilomeDeepDive` "Nearest candidate captain" and the captain table | starfish | chip + list when in range; else `captainNoneWithin` or the run-state sentences; the YRsuperfams footnote is printed even when starfish was not run | PARTIAL (three sections for a possibly un-requested tool) |
| 29 | `ElementNotComputed` | starfish | fixed "Not computed. starfish delimits Starship elements by finding the same site empty in another genome; FunSuite analyses one genome." | OK |
| 30 | `ToolConsensusMatrix` | every tool with a prediction | rows with "Not computed" / "Delimited" / "Tool's own span"; with 0 predictions a header-only table (not reachable from the merger) | OK for rows; EMPTY for 0 |
| 31 | `SyntenyTab` no-hit card ("No MIBiG Homolog Recorded") | MIBiG KCB | "No MIBiG reference cluster passed the DIAMOND search for this locus" - asserts a DIAMOND search in every case, including skipped, not run, or a hit made by antiSMASH | PARTIAL |
| 32 | `SyntenyTab` hit with no pairs / unplaced pairs | MIBiG KCB | "No Gene Pairs Recorded ..." / "Query Gene Not in This BGC (n)" | PARTIAL |
| 33 | `FunbgcsEntryCard` | FunBGCeX Similar BGC | renders nothing when absent | EMPTY (silent) |
| 34 | Progress page tool cards and `CompletionResults` | all mining cards, MIBiG search, BiG-SCAPE, CoreFinder | status + snippet; "bypassed" reasons ("not selected", "MIBiG search skipped[: reason]", "BiG-SCAPE skipped: <reason>", "CoreFinder skipped: <reason>"); job memory only | OK (gone after a restart; absent when a dataset is opened from disk) |
| 35 | Launcher tool cards | selectable tools | "Not available on this server: <errors[0]>" | OK (pre-run availability) |

## Tools and states for which the producer records NO reason

Not requested / not selected / skipped by option (FunBGCeX, icsBGC, f-BGM, CASSIS, starfish, CoreFinder, `--skip-mibig-blast`,
`--skip-bigscape`): nothing in the dataset on the CLI and Snakemake paths, only `parameters.bgc_mining.*` on a web job (unread). The
MIBiG search has no report-level state on any path (ran, skipped, reused) and a BGC with no hit has no reason (no query proteins,
DIAMOND returned nothing, rows filtered, a parser hit kept: `consolidated/<sample>_mibig_blast.json` has the per-BGC `status` but is
not merged). A tool selected but not detected has no record. CoreFinder through the Snakemake `corefinder_annotation` route writes
no `metadata.corefinder`. f-BGM's `run_notes()` is always `[]`; antiSMASH has notes only for unreadable files; a null
`captain_family` has its reason only in web text; `gcf_id = null` (singleton, skipped, not run); a BGC with `genes: []`; the absent
per-BGC fields (`funbgcs_similar_bgc`, `cassis_boundaries`, `cassis_boundary_evidence`, `mobilome.nearest_captain`); predictions
dropped for having no span (only the remaining count is recorded).

## Task

1. **Python, small and additive** (the producers that record nothing): a dataset-level record of what the run asked for and found
   per tool (use `metadata.parameters.bgc_mining` where a web job wrote it, and write the equivalent on the CLI and Snakemake paths
   from `consolidate`'s own options), the MIBiG search's per-BGC status (`searched` / `no_query_proteins` / `skipped_parser_hit`) and
   the search's own state into the dataset, `metadata.corefinder` typed in `ReportMetadata`. Anything the producer cannot know stays
   "records no reason": say so in the Outcome rather than invent it.
2. **Extend `utils/toolStates.ts`** with the mining tools and one reader of the dataset's run state; stop inferring "not run" from
   absence in `tools_detected` (`STARFISH_RUN_STATE_TEXT`, `starfishRunState` move into the helper).
3. **Pages and tabs**: a `ToolStatesPanel` on the BGC Mining page (what each mining tool was asked, did and produced, once, with the
   notes and reasons; the opt-ins a run did not ask for as one line); the dashboard tiles and radar for a tool that was not asked
   drawn as nothing; "Novel" never computed from a skipped search; the Explorer's GCF ID, Top MIBiG Hit and Nearest captain cells
   print a state word where the tool did not run; the Track draws Track 2 and the island only for a tool that produced something and the
   captions say the role provenance's real source; `CassisBoundariesCard`, the gene table and Track 1 for `genes = []` say it; the
   MIBiG Synteny no-hit card says what the record knows; the three starfish sections of the Mobilome tab are one statement when
   starfish was not asked.
4. **Tests** as T430 task 5 (register the components of `components/dashboard`, `explorer`, `inspector`, `network`, `visualizer`; render
   them with real trees: a run without MIBiG, without BiG-SCAPE, with a failed CoreFinder, starfish not requested), update the pinned
   scans, re-measure base against branch.
5. Documentation: README, CLAUDE.md, `docs/step_01_bgc_mining.md` / `docs/bgc_mining.md`, `docs/data_dictionary.md`, the Help page.

Verify: as T430. Commit: `feat(web): say which BGC Mining tool could not run or was not asked and draw no empty component`

## Outcome

(empty until the card is run)
