# T813 · Web: the helpers that only the retired step pages read, and what T808 could not place

**Status:** todo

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
3. Three rows of §6.5 have a home that is smaller than the page they replace; the user decides whether each is worth a card:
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
