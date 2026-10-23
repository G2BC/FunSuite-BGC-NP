# T431 · Web: the BGC Mining pages and tabs say which tool could not run or was not asked, and draw no empty component

**Status:** done (branch `t431-web-bgc-mining-tool-states`, <this commit>; BGC Mining pages and tabs: the dataset says what each of nine tools did, a tool that gave nothing is a statement and never an empty component; `npm --prefix web test` 1594 tests / 1576 pass / 0 fail / 18 skipped (base 1537 / 1519), `npm --prefix web run build` green, `python -m pytest -m "not integration" -q` 5647 passed, `ruff check src workflow tests` 0; measured in headless Chrome 155 on real trees made by the real consolidation, base `origin/main` `70d5d58a` against the branch, 1280 / 390 / 320 px, light and dark: branch 900 page states with 0 findings and every tool that did not answer named with its recorded reason in 138 of 138 checks, base 450 page states of which 213 carry a finding and 9 of 69 checks pass; not done: the per-BGC status of the MIBiG search (counts only), a record of which mining tools a command-line run asked for, the CASSIS island and `CassisBoundariesCard` for a BGC with no list, the Explorer's Structure and BGC-MAP cells (T430); not run: Firefox, Safari, a real phone, a whole-genome dataset, a real CoreFinder failure (the failure record is the consolidation's own, the tool is stood in for))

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

**Scope.** The BGC Mining pages and tabs: the Dashboard (tiles, class and captain charts, overlap matrix, top hits), the BGC Explorer (columns, filters, cells), the GCF network (caption, empty page, drawer) and the BGC page (header, tracks, Mobilome, Tool Consensus, MIBiG Synteny, Gene tabs). The inventory's 35 rows: rows 1 to 9, 11 to 14, 15b, 16 to 20, 22, 26 to 28, 30 and 31 are done; row 10 prints the producer's `boundary_note` under "anchor gene only"; row 21 draws no mini-map and says it on Track 1 for a BGC with `genes: []` (the role provenance of Track 1 still says "BGC Mining tools": that is card T371's wording and was left); row 23 is said on the Tool Consensus tab, not as a row of Track 3; rows 24, 25 and 33 (the CASSIS island, `CassisBoundariesCard`, `FunbgcsEntryCard`) stay not drawn when the BGC has no such data, and the Dashboard says whether CASSIS and FunBGCeX ran; rows 15, 29, 32, 34 and 35 needed nothing (filter states, a fixed single-genome note, a pair-less hit that already says so, the Progress page and the launcher).

**Python (small, additive; one code path for the CLI, Snakemake and the web job).** `metadata.mibig_blast` is new (`models.MibigBlastMetadata`, written by `ConsolidationEngine.consolidate_sample`): `completed` with `summary` (the sentence `describe_mibig_search` already printed in the run log, so the web words the search in the producer's own text), `outcome` and the counts, or `skipped` with the reason (`the MIBiG search was skipped on request (--skip-mibig-blast)`, or `no candidate BGCs to search`). `--skip-bigscape` is now recorded as `metadata.bigscape` `skipped` with the reason (`BiG-SCAPE was skipped on request (--skip-bigscape)`) instead of leaving the key absent. `metadata.corefinder` is typed (`models.CorefinderMetadata`; the producer's record is unchanged). Both models are checked on load, so a report written before them loads unchanged. `bgcs_*` counts come from the search's own diagnostics block; a search that returned none (a stand-in in a test) is recorded as `outcome: not_recorded` with no invented count. Wired `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` §1.A / §1.E / §1.F -> `dataIngestion.test.mjs`. Not recorded, and said so in the views: which mining tools a command-line or Snakemake run asked for (`consolidate` cannot know it; a web job's `metadata.parameters.bgc_mining` does), the CoreFinder "not asked" state on the Snakemake route (that route writes no `metadata.corefinder`; recording one would be false there), and the per-BGC status of the MIBiG search (the counts are in the report, the rows stay in `consolidated/<sample>_mibig_blast.json`).

**The states, in one place.** `web/src/utils/toolStates.ts` (the BGC Mining section; the helper T429 made, extended, no second reader): `miningStates` / `miningToolState` give each of nine tools one of seven states (`ran`, `ran_empty`, `failed`, `skipped`, `not_found`, `not_requested`, `not_in_report`) with the recorded sentence; `starfishRunState` and `STARFISH_RUN_STATE_TEXT` moved there from `MobilomeDeepDive.tsx` (re-exported, and the inferred "starfish was not run for this sample" is gone: a report with no starfish and no job parameters is "not in this report"). `toolStates.test.mjs`'s mutation harness now copies the imports of the module transitively instead of a list.

**The pieces that say it** (`components/common/MiningToolStates.tsx`, a new file so the shared `ToolStateNote.tsx` stays as T429 left it): `MiningStatesPanel`, `MiningStateLines`, `ExplorerStatesNote` (`explorerColumns` decides which optional Explorer columns are drawn), `NoMibigHitCell` / `NoGcfCell` / `NoQedCell`, `MiningCallsNote`, `StarfishStateStatement`; `trackRows({ captainTrack })` for Track 2; `anchorOnlyNotes` in `boundaryProvenance.ts`.

**Tests.** `miningStates.test.mjs` (33: oracle tables over the eight real datasets in `miningStates.scenarios.json`, `miningScenarios.mjs` builds the three web jobs from the real runner's parameters, 15 mutants of the module); `resultStates.test.mjs` (+16: Vite SSR renders of the Dashboard, Explorer, network, and the starfish, consensus, synteny and genes components over every dataset, with `emptyComponents` and the sentences the change replaced); `frontendGuidelines.test.mjs` (+3: each component's guard, the page wiring, the one-reader rule, 31 mutated sources); `trackLayout.test.mjs` (+3: `trackRows` without Track 2); `dataIngestion.test.mjs` (+2); `tests/test_consolidation.py` (+16: `MibigBlastMetadata`, `CorefinderMetadata`, what the consolidation records for each option). Existing tests whose pins changed with the behaviour were updated, each listed in the diff: the T67 list of components that still draw `<BioactivityNotComputed>` (the Explorer left it), the T141 "Tool runs" pin (moved to the Dashboard's panel), the T193 / T368 column counts (four columns are now conditional), the T125 / T197 Track pins (`Track {toolTrackNumber}`, `captainTrack`, two more texts), the T261 cell count.

**Real datasets (method (b)).** Af293 chromosome 6 (`NC_007199.1`, 9 BGCs, 3 candidate captains): the demo's real Step 1 output (antiSMASH, FunBGCeX, f-BGM, icsBGC, starfish) copied, then this branch's `funsuite consolidate` (the MIBiG DIAMOND search and BiG-SCAPE 2.0.3 really run, `--cpus 2`): `full`, `nomibig` (`--skip-mibig-blast`), `nobigscape` (`--skip-bigscape`), `minimal` (`--only antismash`, both skipped), `twotools` (`--only antismash,funbgcex`), `zerobgc` (`--only starfish`, no BGC), `old` (T429's tree, written before T431: CoreFinder completed, no MIBiG record), `corefinder_failed` (the consolidation's own `_record_corefinder_failure`; the CoreFinder tool itself is stood in for by a call that raises, because a real CoreFinder run on a changed BGC set is 15 minutes and 8 GB), and three web jobs (`webjob`, `webjob_notfound`, `webjob_nomibig_noparams`) whose `metadata.parameters` is what `pipeline_runner.job_parameters` writes, written over the two-tool and the no-search datasets with `record_job_parameters` (the `notfound` one asks for f-BGM, starfish and CoreFinder over a dataset that holds none: a mismatch made on purpose, not a producer's output).

**Measured (method (c)), headless Chrome 155, base `origin/main` `70d5d58a` against the branch, served on separate ports from the same trees.** Branch: 900 page states (ten datasets x the Dashboard, the Explorer, the network and three BGCs x four tabs x 1280 / 390 / 320 px x light and dark) plus a re-run of 96 after the last edits: 0 empty components (an empty list, table body, chip row, card with only its title or a placeholder, a bare dash standing for a tool in a BGC Mining cell), 0 of the replaced sentences, 0 sideways page scroll, 0 text of the new components under 12.3 px or under 4.5:1 against its composited background, and every tool that did not answer named with its recorded reason in 138 of 138 checks (the `--skip-*` options, the CoreFinder error, "No output", "Not requested", "Not in this report", the starfish sentences, the search's own sentence). Base: 450 page states (ten datasets, 1280 / 390 / 320 px, light; the dark theme adds no structure), 213 of them with a finding: the inferred "starfish was not run for this sample" in 168, the "passed the DIAMOND search for this locus" assertion in 33, the "Tool runs" list the Dashboard's panel replaces in 27 (that one is not an empty component, it is the old home of what the panel says), and on the 15 network pages that have no family an empty row of chips and a card with only its title (15 each: the legend of a graph with no node); 9 of the 69 "named with its recorded reason" checks pass. The 888 dash cells the probe sets aside on the branch are the Explorer's Structure and BGC-MAP columns (Chemical Structure, card T430). Screenshots of the Dashboard, the Explorer, the Mobilome tab and the empty network were read in both themes at the three widths.

**Verified.** `npm --prefix web test`: 1594 tests, 1576 pass, 0 fail, 18 skipped (base: 1537 / 1519 / 0 / 18). `npm --prefix web run build` green. `python -m pytest -m "not integration" -q`: 5647 passed. `ruff check src workflow tests`: 0. Not run: `snakemake -n` and `snakefmt` (no workflow file changed).

**What stays unverified.** Firefox, Safari, a real phone; a whole-genome dataset (the Explorer's note and the Dashboard's panel were exercised on 9 BGCs and nine tools); a real CoreFinder failure; the keyboard order and ring of the new disclosures (`details`, the T429 pattern) were not driven with real key events; the 4.5:1 and 12.3 px probe reads the new components only.

**Found and not done.** (1) The Chemical Structure cells of the Explorer ("Structure", "BGC-MAP") still print a bare dash: T430. (2) `GeneRole` provenance on Track 1 says "BGC Mining tools" and names neither antiSMASH nor CoreFinder (T371's wording, decision C353). (3) A web job's Dashboard says a tool the job did not ask for as one line; the Progress page of a job that has since been restarted no longer holds the job (not this card). (4) The port 8432 collided with another card's server while I started my base server on it; recorded in the host note.

**Decision needed from the user.** None. (A recommendation: merge T429 and T430 first, then rebase; the shared files this branch edits are `frontendGuidelines.test.mjs` and `resultStates.test.mjs` (appended blocks plus the edited pins above), `toolStates.ts` (a section appended), `docs/data_dictionary.md` and `BgcDataGrid.tsx` (the QED, Top Bioactivity, captain, GCF ID and MIBiG cells).)
