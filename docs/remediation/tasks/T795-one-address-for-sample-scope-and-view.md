# T795 · Web: one address for the sample, the scope and the view, and one module that says the kind of input

**Status:** in progress (wip checkpoint: the address module, the kind module, the resolution and the redirects, App, the strip and the cluster's view links are built and `npm --prefix web test` is green; the browser check, the live-data checks, the scan block in frontendGuidelines and the docs are still to do)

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
