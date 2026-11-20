# T813 · Web: the helpers that only the retired step pages read, and what T808 could not place

**Status:** done (items 1 and 2 on t813-dead-helpers-of-the-retired-pages, #550; item 3 answered by the user on 2026-11-20: sub-items 1 and 3 left with no card, sub-item 2 built on t813-host-context-tooltip, one commit; see the Outcome)

**Feature:** Web app · the tail of stage 5

TypeScript · effort S · depends on: T808 · spec: `docs/redesign/proposal.md` §6.5 (rows named below)

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**.

## Why this card exists

T808 deleted the three whole-sample step pages and the 23 files only they used (its Outcome lists them). It left two kinds of thing so that
card stayed one reviewable change: helpers of `web/src/utils/` that only a retired file called (each has its own unit tests, so removing one
means removing its tests too), and three rows of §6.5 whose new home does not draw what the old page drew.

## What to do

1. Delete the exports of `web/src/utils/` that no app file reads any more, with their tests (a test of a helper that nothing calls pins nothing).
   Found by comparing each export with its readers at the commit before T808 (`b10457aa`): `annotationRecord.ts` `overviewWords`,
   `annotationSample`; `bigscapeNetwork.ts` `bgcsWithReferenceFamily`; `bioactivityScores.ts` `isHighBioactivity`; `captainOrientation.ts`
   `captainCount`; `chemicalSpace.ts` `drugLikeBasis`, `drugLikeCount`, `anyQed`; `classyfireMatch.ts` `showsStereoFreeClass`;
   `evidenceTier.ts` `tierRank`; `finalOutputFiles.ts` `FINAL_DIR`, `FINAL_NOT_SERVED`; `knownCluster.ts` `knownClusterCounts`,
   `curatedMatchSources`; `sequenceGenes.ts` `SequenceGeneRow`, `SequenceBand`, `SequenceGenesView` and the fields of the view that only the
   retired track read (`bands`, `splitWords` and the like); `structureGallery.ts` `galleryEntries`, `GalleryEntry`, `CURATED_BADGE_WORDS`,
   `drawingMissingWords`, `curatedStructureCount`, `listsClustersWithoutStructure`; `structureRoute.ts` `routeFilterGroup`,
   `routeFilterEmptyNote`; `toolStates.ts` `hasAnyAnswer`, `structureToolState`, `starfishCellWord`, `starfishRunStateText`;
   `trackLayout.ts` `TextBox`; `wholeSequence.ts` `wholeSequenceTileNote`. A search of `web/src` for each name (a script that reads every export
   against every other file) is the check; a name a test of another helper imports is the only reason to keep it.
2. `GcfNetworkGraph.tsx` kept the locals that its removed empty states read (`bigscapeWhy`, `bigscapeLabel`, `cutoff` and the strings built
   from them): remove what no JSX reads.
3. Three rows of §6.5 have a home that is smaller than the page they replace; the user decides whether each is worth a card. **The user's answer of 2026-11-20: "leave 1 and 3, do the item 2 tooltip"** (the reference families count and the per-tool failure reasons for a report written before the step status are left, no card; the host-context tooltip is built, see the Outcome):
   - **The reference families of a single genome** (the table of MIBiG entries in each cluster's BiG-SCAPE family, `ReferenceFamilyTable`,
     which the `GCF Network` page showed instead of the families): the `MIBiG reference family` column of the Overview set of `Clusters`
     holds each cluster's entries; no line counts them on a dashboard.
   - **The host context and the resistance value** (`VirulenceRunLine`, `ResistanceRunLine`: a chip with the declared host context and why a
     tool was not requested, and the count of candidate genes with its tooltip): the dashboards print the host context only when one was
     declared and the counts as data; the tooltip that said why `EffectorP` or `FunVFPred` did not run, and the closed release gate, is not
     drawn anywhere (the About page says it).
   - **Per-tool failure reasons for a report written before the step status** (the Chemical Structure, Chemical Classification and Bioactivity &
     Properties pages listed each tool's state from the records; the new views draw the step status chip and one line for each tool that lacks
     a result): a report with no `step_status` shows no line for a tool that failed.

## Files

`web/src/utils/*.ts` named above and their tests, `web/src/components/network/GcfNetworkGraph.tsx`.

## Tests

`npm --prefix web test` with the tests of the deleted helpers removed and a count of them in the Outcome; a scan that no export of
`web/src/utils/` is read by no app file and by no other test than its own (the script of item 1, kept as a test).

## Done when

No export of `web/src/utils/` is dead; the build is smaller again; item 3 is answered by the user (a card each, or "leave").

## Verify

```bash
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```

## Outcome

Items 1 and 2, on `t813-dead-helpers-of-the-retired-pages` (from the tip of #549). Item 3 is untouched: the three questions are the user's.

**Item 1: the dead exports of `web/src/utils/` and the scan.**
- `web/src/tests/deadExports.mjs` is the scan and `deadExports.test.mjs` runs it. It reads every `.ts` / `.tsx` and every test with the TypeScript compiler (a word in a comment
  or a string is no reader; an import nothing uses is none). An export is live when an app file reads it, when a live declaration of its own file uses it (a type in a live
  signature, a constant a live function reads: so a helper only another dead helper calls is dead too), or when a test of ANOTHER helper names it (a seam, a fixture, an oracle).
  A test of the helper itself (`<helper>.test.mjs`, `<helper><More>.test.mjs`, and the batteries of eight helpers that have another name, listed in the test with their reasons) pins nothing.
  The allow-list is empty. The test holds on the real sources, and 16 tests prove it can fail: a small tree with every way an export is read or not, and 8 mutants of the scan.
- 86 exports removed (37 constants, 39 functions, 5 types, 5 re-exported names), in 34 files of `utils/`: the card's list at `b10457aa` was a starting point, and the scan found the rest
  (for example `optInLeftOut`, `hasAnnotateStatesToSay`, `bgcLevelStates`, `structureSubtitle`, `isViewOffered`, `rectsClear`, `countMissing`, `where`, `takeTop`).
  The imports and locals the deletions orphaned were removed too (`tsc --noUnusedLocals` reports nothing new).
- The names of the card that stay, because something live reads them: `structureToolState` (read through `bgcToolStates(bgc, 'chemical_structure')` by the Chemical Structure view),
  `captainCount`, `FINAL_DIR`, `FINAL_NOT_SERVED`, `splitWords`, `TextBox`, `GalleryEntry`, `SequenceGeneRow`, `SequenceGenesView` (each used by a live declaration of its file),
  `starfishRunStateText`, `structureCount` and `galleryEntry` (read by the app). Seven exports that no app file reads stay because a test of another helper names them:
  `setRenderedRoute` (the seam of 11 render tests), `ANALYSIS_STEPS`, `renderedTextPx`, `PANEL_INNER_PX_AT_1280`, `crossTally`, `groupDeepPkEndpoints`, and `COMPOUNDS_STICKY_QUERY`
  (`frontendGuidelines.test.mjs` now reads the constant itself to compare it with `index.css`, instead of a pattern over its source).
- 90 tests removed (`npm --prefix web test`: 4,857 tests, 4,839 pass, 0 fail, 18 skipped before; 4,783 tests, 4,765 pass, 0 fail, 18 skipped after, with the 16 tests of the scan
  included), in 33 test files, with the mutants and checks of the deleted code; `rectsClear` moved into `labelPlacement.test.mjs` as the oracle of its scenes, and
  `RECORDED_STATUSES` as a literal in the producer-equality check of `knownCluster.test.mjs`.
- The fields of `sequenceGenesView` that only the retired track read (`bands`, `heading`, `counts`, `noBgcDetected`, `sequenceId`, `length`, `corefinderHeading`, `corefinder`,
  `captainWords`) and the type `SequenceBand` are gone: the view is now `rows` (what `starshipGenes.ts` reads). `splitWords` stays: `geneCountView` uses it.
- The bundle: `index-*.js` 1,408.67 kB to 1,407.88 kB (gzip 392.41 to 392.19 kB), the source map 4,935 to 4,899 kB, the stylesheet unchanged. Vite had already left the dead
  exports out of the bundle, so the build is smaller by under a kilobyte: the gain is in the source and the tests.
- Docs: the sentences of `CLAUDE.md`, `docs/web_app.md` and `docs/bgc_annotate.md` that named a deleted helper were changed, and `CLAUDE.md` says what the scan keeps.

**Item 2: `GcfNetworkGraph.tsx`.** T808 had already removed the empty states and `noFamiliesText`; `bigscapeWhy`, `bigscapeLabel` and `cutoff` are still read by the JSX (the caption, the
export's subtitle, the no-edge notes), so they stay. What no JSX read was five icon imports (`Filter`, `Info`, `Layers`, `Eye`, `Check`): removed (`tsc --noUnusedLocals` reports none for the file).

**Item 3, as the user answered it on 2026-11-20 ("leave 1 and 3, do the item 2 tooltip").** Sub-item 1 (a count of the reference families of a single genome) and sub-item 3 (per-tool failure reasons for a report that
predates the step status) are left: no card. Sub-item 2 is built on `t813-host-context-tooltip`:
- **What it draws:** the host context the run declared is a fact of the head of both dashboards, beside the day of the run (`Host context <words>`: `Plant host`, `Both plant and animal hosts`, `Not declared (default)`),
  drawn whenever the dataset records the virulence run (`metadata.reconciliation.virulence`), the undeclared default included, and nothing for a dataset that records none (never "not declared"). This narrows default 9 of
  `docs/redesign/proposal.md` ("`not declared` is not printed"): the tooltip is where the reasons are, and under an undeclared host they are exactly why EffectorP and FunVFPred were not requested, so the fact has to be
  drawn for it. The virulence panel's unit line no longer says it (it said `host context <words>` beside its counts): the user, 2026-11-20, "ok. remove it"; `virulencePanel`'s unit is
  `genes; only the supported genes are charted by family`, and two test lines and the About sentence follow.
- **The tooltip** is a `title` with the same words in an `sr-only` description (`aria-describedby`), the pattern of the retired `VirulenceRunLine` and `ResistanceRunLine`: a line for each annotator the run did not request
  (`virulence_families: Not requested — <the report's reason>`), a line for each part an annotator that ran left out (`DIAMOND (PHI-base animal-host partition): Not requested — host context is plant; ...`,
  `funsuite (animal track): ...`, read from `annotators.<id>.not_done` with the status `not_requested`; a failed part is the failure line of the tab's, a part with no reason is given none), the virulence axis's release gate
  with the report's own note while it is not open, the resistance track's gate while it is not open (`Resistance track: release gate closed (awaiting approval of the error rate of measurement 1)`, from the record's
  `awaiting` and `missing_measurements`; an open gate and a gate the report does not record say nothing) and the statement of the two host tracks, last. Every word is `utils/annotationRecord.ts`'s (`hostContextLine`, over
  `virulenceRun` and `resistanceGate`; `virulenceRun` gained the left-out parts); the component (`components/dashboard/HostContextFact.tsx`) spells no sentence and reads no record; `starshipDashboard.ts` `headView`
  carries it (`HeadView.hostContext`, `null` for a run that is not recorded) and both heads draw it.
- **Docs:** `CLAUDE.md`, `docs/web_app.md`, `docs/features_and_rules.md` (WB-16, WB-18), `docs/bgc_annotate.md` §32.11 and the About page's sentence on the host tracks.
- **Tests:** `annotationRecord.test.mjs` (3 tests of the helper and 10 mutants, over the real Gene Prediction run SSB000003.1 of `virulence.records.json`, with the undeclared host, the partition left out and the resistance gate
  DERIVED by editing the field the case is about, the gate record copied from the real genome), `genomeDashboardRender.test.mjs` (4 tests over the real genome: the declared host with its tooltip, an undeclared host
  DERIVED from it, no run, the fact is text) and `starshipDashboardRender.test.mjs` (3 tests: the two real Starship records hold no virulence run, so none is drawn; the real run of SSB000003.1 put on SSB002279.1's metadata, and
  the undeclared host derived), and a block of `frontendGuidelines.test.mjs` (the component, the two heads, the head view, the helper and the About sentence, with 22 mutated sources and two cross-file checks).
- **Verified:** `npm --prefix web test` 4,805 tests, 4,787 pass, 0 fail, 18 skipped (4,783 / 4,765 before: 22 new); `npm --prefix web run build` (tsc and vite) passes; `tests/test_features_and_rules.py`, `test_step_words.py`,
  `test_docs_layout.py` and `test_server_rules_document.py` pass (341). Rendered in headless Chrome 157 against the built app served by a scratch server over the fixtures' real records (not a `funsuite view` tree: the
  scratch server is the fixture, so what is shown is the app's code over real cut-down datasets): genome (plant, undeclared derived, no run) and Starship (no run, the real run put on it) at 1280 and 390 px, light and dark:
  the fact is where expected, 13.33 px, 17.06:1 light and 18.2:1 dark, no sideways scroll (1274/1274 and 390/390), the description is `sr-only` and equals the title, nothing is drawn for a dataset with no run.
- **Not verified:** the native tooltip itself (headless Chrome draws none; the title and its description were read from the DOM), a real Starship or genome result that records the run (no kept tree on this Mac holds one of the
  version of T801: the Starship fixtures hold none), and the tooltip under a screen reader.
