# T795 · Web: one address for the sample, the scope and the view, and one module that says the kind of input

**Status:** done (t795-one-address-for-sample-scope-and-view, one wip commit and one final commit on top of t794; `npm --prefix web test` 3,772 tests pass and 18 are skipped as at the base (3,641 passed before), `tsc` and `npm --prefix web run build` pass; the app was built and run on port 8795 and every address, redirect, landing rule and the focus and live-line rules were exercised in a real browser on `GCA_012959155.1` and the Starships `SSB002279.1` and `SSB000683.1`; 1440 and 1920 px were checked for sideways scroll only, the Progress page's other three links and a real job were not run)

**Feature:** Web app · stage 2 of the redesign

TypeScript · effort L · depends on: T794 · spec: `docs/redesign/proposal.md` §6.1, §6.6 (the address, the encoding rule, the table of old addresses) and stage 2 of §9

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Today the address names a page or a cluster, the sample lives in session storage, and a click on a tab leaves the address alone. A reload
can open another cluster than the one shown, a link cannot name a sample, and nothing in the address says whether the page is about a
genome or a Starship.

The approved design has one address for everything, `#/s/<sample>/<cluster or all>/<view>?<query>`, and two kinds of input that open on
different dashboards. Every mock-up prints its address under its title. This card reverses an earlier rule on purpose: a click on a view
now changes the address.

## Read first

**Taken as approved with the mock-ups (decision 1 of the proposal):** a click on a view changes the address. If the user says otherwise,
stop: the rest of the redesign depends on it.

## What to do

1. A new module `utils/viewRoute.ts`, pure: it builds and reads `#/s/<sample>/<cluster or all>/<view>?<query>`, with the encoding rule of
   §6.6 (a sample key of an opened folder holds a slash), and it is the only place that spells that shape.
2. A new module `utils/sampleKind.ts`: the one reader of the kind of a sample (`genome` or `starship`, from `metadata.input_from_step`).
   `utils/genePrediction.ts` and `utils/captainOrientation.ts` ask it; a scan fails any other read.
3. The sample is read from the address. Session storage stays only as the place the app remembers the last sample for the Home page.
4. Every old address redirects, by kind, to its new one: the table of §6.6 (`#/bgcs/<id>`, `#/bgcs/<id>?tab=<tab>`, the step pages,
   `#/dashboard`, `#/explorer`, `#/network`, `#/gene-prediction`). `utils/bgcRoute.ts` is kept only to read the old shapes.
5. An address with no sample, or with a sample the server does not hold, shows the page of §6.9 ("no sample"), never the launcher by
   accident. `#/rules`, `#/pipeline`, the Home page and the Progress page keep their addresses.
6. The page title, the top heading and one polite live line announce a change of place.
7. A reload, Back and Forward restore the place; the landing rules of `utils/openBgc.ts` are restated for the new shape and kept.
8. Until T797 builds the view menu, the header strip and the cluster's tab strip keep working: they write the new addresses.

## Files

New `web/src/utils/viewRoute.ts` and `utils/sampleKind.ts`, `App.tsx`, `context/BgcDataContext.tsx`, `utils/bgcRoute.ts`, `utils/openBgc.ts`,
`utils/steps.ts`, `utils/resultsFolders.ts` (the sample key), `pages/HomePage.tsx`, `pages/ProgressPage.tsx`, `components/common/RunRow.tsx`,
`web/index.html`.

## Tests

New route tests: every name of §6.6 built and read back, a sample key with a slash, a cluster id with dots, an unknown view, each old
address for both kinds. `bgcRoute.test.mjs`, `openBgc.test.mjs`, `steps.test.mjs`. The block that pins the session-storage contract. The
`resultsFolders` tests. A scan that no other file reads the kind or spells the address.

## Done when

Every page of today's app is reached at a new address and at its old one. A reload of any address shows the same sample, cluster and
view. A link copied from one browser opens the same place in another. The words "captain" and "candidate captain" still follow the kind.

## Verify

```bash
npm --prefix web test
npm --prefix web run build
python scripts/local_ci.py --ref <branch>
```

Then build and run the app (`funsuite view --host 127.0.0.1 --port <a free port, never 8080> --no-browser`) and check the changed pages in a
real browser at 1280, 1440 and 1920 px and at 390 and 320 px, light and dark, on the genome `GCA_012959155.1` and on the Starships
`SSB002279.1` (one cluster) and `SSB000683.1` (no cluster) of the opened batch folder: no sideways page scroll, nothing wider than its box,
every text at 12.33 px or more, a visible focus ring on every control. If a page was not run in a browser, say so in the Outcome.

## Outcome

**What was built.** One address for everything in the results, `#/s/<sample>/<cluster or all>/<view>?<query>` (`utils/viewRoute.ts`, the only file that spells it; the encoding rule of §6.6 with the key of a folder sample as one part), one reader of the kind of a sample (`utils/sampleKind.ts`; `genePrediction.ts` and `captainOrientation.ts` ask it, and a scan fails any other file that names `input_from_step`), and the decisions about an address in one pure module (`utils/sampleViews.ts`: the facts of a sample, show-or-redirect with one line, every old address by kind (the table of §6.6, tested for both kinds, and every redirect lands on a place that is itself shown), the page that draws a view, title, heading and live line). `utils/useResultsPlace.ts` joins them to the loader, the browser's history (`replaceState`, so Back never returns to a replaced address) and the tab's session storage (`utils/lastPlace.ts`). `App.tsx` draws the page the address names, the loading frame, the page of an address that names no sample (`NoSamplePage`, the server's words, the samples as links) or the dashboard with one line (`RouteNotice`); a results page has one visually hidden top heading, a polite status line says the place, and the focus moves to the heading only when the page that held it has gone. The strip, the cluster's views (now `<nav>` links with `aria-current`, no tab state, the shown view brought into its strip), Prev and Next (they keep the view), the run rows of Home, the empty-state sample lists and the four ways to a job's results are links to the new addresses. `utils/openBgc.ts` is restated for the new shape and still the only caller of the cluster builder and of `window.scrollTo`; the links a page builds are built for the sample it shows (`setLinkedSample`, told by `App.tsx`). `BgcDataContext.loadSampleById` now lets the latest request win. `withServedSample` keeps the folder fields of a folder sample (a bug found by this card: opening a folder sample moved it to the server's own runs).

**Decisions taken, to read before T796 to T798.** (1) In this card every view whose page exists is valid for both kinds: the rule "a view is offered when" is T797's. A Starship keeps `clusters` and `genes` renders BGC Annotate's page (T803 builds the real one); the whole-sequence BGC of a Starship opens at its new address as a cluster page (the old `#/bgcs/<id>` of it goes to the dashboard with a line, as §6.6 says), so the cluster pages keep their Starship Machinery view for a Starship's cluster until T796/T798 remove it. (2) The whole-sample step pages keep their own views named by their step id (`all/bgc-annotate`, `all/chemical-structure`, `all/chemical-classification`, `all/bioactivity-properties`), because the strip must keep reaching today's pages; the old addresses go to the §6.6 targets (`clusters?columns=annotation|chemistry`, `compounds`, `genes`), which for now are drawn by the nearest of today's pages (`pageOfWholeSampleView`); T808 removes the interim names. (3) The provider no longer restores a remembered sample when the address names its own; an old address in a tab that remembers nothing but `funsuite_active_sample` goes to that sample. (4) The address is not decoded by the old reader (`bgcRoute.ts`) but the redirect decodes the id once. (5) `web/index.html` is unchanged: the page title is set by the app from the place.

**Browser checks** (headless Chromium through the Playwright tool; the app built from this branch and served by `funsuite view` from a worktree with a scratch results root holding a copy of `GCA_012959155.1` and the batch folder opened by `POST /api/results/folders`): reload on a cluster view restores sample, cluster and view; a click on a view, Back, Forward; Prev and Next keep the view; 14 old addresses redirect as the table says and the history grows by one entry for each (the replaced entry is not kept); unknown cluster, view, extra segment and sample; the Starship dashboards and their folder keys; Home run rows; the Progress page's results link from a stale job; real clicks for the landing rules (a cluster link from a table lands at the top and the heading takes the focus, a view link lands at the top and keeps the focus on itself, Prev and Next keep the offset and the focus, the shown view keeps the offset, a strip tab lands at the top); 90 renders (9 places, 5 widths, 2 themes): no sideways scroll, no text under 12 px in the new components; the focus ring of every view link and of Prev and Next at 390 px; no console message of any level.

**Not verified.** The Progress page's other three links and a real running job; 1440 and 1920 px were checked for sideways scroll and text size, not by eye; the contrast of the notice and of the no-sample page was read from computed colours (slate-800 on slate-100, slate-200 on the dark card) and not measured from pixels; a Safari or Firefox run; Space on a link does not follow it (accepted in T794).

**Follow-ups.** T796 to T798 rewrite the strip, the bars and the cluster page and then retire `viewLinkProps('clusters')`, the interim step views and `pageOfWholeSampleView`; T797 owns the rule "a view is offered when" and should reuse `sampleFacts`; the sample picker of T796 builds addresses with `wholeSampleRoute(sample, 'dashboard')`.
