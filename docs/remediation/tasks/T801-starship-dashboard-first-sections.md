# T801 · Web: the Starship dashboard: head, element map, Gene Prediction, Gene Annotation, BGC Prediction

**Status:** done (t801-starship-dashboard-first-sections; `npm --prefix web test` passes (a new block of `frontendGuidelines.test.mjs` and three new test files: `elementMap`, `starshipDashboard`, `starshipDashboardRender`), `npm run build`, `python scripts/local_ci.py --ref t801-starship-dashboard-first-sections --jobs web` passed, the Python tests that read docs or web sources pass (`test_step_words`, `test_docs_layout`, `test_starship_cargo`, the virulence and resistance foundations, `test_features_and_rules`, `test_local_ci`: 695 passed on the base plus the one fixed here), `ruff check src workflow tests` clean; the page was run in headless Chrome on the real results `SSB002279.1` and `SSB000683.1` at 1280, 1440, 1920, 1100, 768, 390 and 320 px in both themes; not run: the longest Starship of the batch, and the genome pages beyond checking that a genome still opens BGC Mining's page)

**Feature:** Web app · the Starship half of stage 3

TypeScript · effort L · depends on: T797, T800, T790 and T792 · spec: `docs/redesign/proposal.md` §6.4, §6.15 and §6.18; mock-ups `f2` (one cluster), `f3` (no cluster), `f4` (dark); the functions `starship_page`, `gene_prediction`, `gene_annotation` and `bgc_prediction` of `docs/redesign/tools/build_sections.py`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

A Starship opens today on pages made for a genome: most are empty, and what a Starship is (its captain, its components, its genes) is
spread over three of them. The approved dashboard puts the element first. Only the records of the Starship shown are drawn: nothing of
the other samples of its folder.

## What to do

1. New `pages/StarshipDashboardPage.tsx` at `…/all/dashboard`, the page a Starship opens on.
2. **Head.** The id; family, navis and haplotype where Starbase records them; organism, strain, taxon and lineage; the day of the run; the
   Files menu (from today's Final output card). A step that failed or is degraded is one line each; a step that completed says nothing.
3. **Element map.** The sequence with its genes by role, its captain and components with their state, the detected cluster: grown from
   `SequenceTrack.tsx` and `utils/sequenceTrack.ts`. The label layout is a pure function (`utils/flagLayout.ts`); no two labels meet at
   1280 px and more.
4. **Section 1, Gene Prediction.** Heading figures: genes kept; share of the element under a gene (a base under two genes counted
   once); genes with an intact protein alignment; weak gene models; `n of m Starship machinery components intact`. Panels:
   `Models proposed and genes kept` (each predictor: proposed, kept; the consensus, the projection, the host models; after a divider the
   evidence models of MetaEuk and miniprot, with the genes miniprot supports); `Starship machinery` (the six families by state, rule
   GP-12); `How the kept gene models are supported` (three figures: weak, not weak, not assessed; one column for each gene, the weakest
   at the left, with its predictors, alignments, host model, curation and flags; the grid of predictors agreeing against intact
   alignments; rule GP-18). The last two read T790's `gene_support` and `evidence_models`.
5. **Section 2, Gene Annotation.** Heading figures: genes; with an assigned role; at level E1 or E2; with a product name; with an EC
   number; transporters; regulation genes. Panels in this order: `Role`, `Evidence level by role`, `Protein class` (the 12 most frequent),
   `Localization`, `Where a product name comes from`, `Review flags`, `GO terms` (the genes by term of the GO slim, in the cluster and
   outside it, with the result of the test in the unit line; T792), `Annotator coverage`. A Starship with no detected cluster has no
   section 4, so its catalytic integrity and gene-family panels (T802) are drawn here.
6. **Section 3, BGC Prediction.** For each detected cluster: `What each detector called` (spans on the element) and `The cluster` (class,
   tier, genes, core genes, captain). With no cluster: one line, the detectors that ran.
7. **Element record**: the Starbase fields the final output holds (default 10 of the proposal).
8. A panel is drawn only when the Starship has records for it. A figure of the heading with no value is not drawn. Null is never zero.

## Files

New `web/src/pages/StarshipDashboardPage.tsx`, `components/dashboard/ElementMap.tsx`, `components/dashboard/FilesMenu.tsx`,
`components/dashboard/starship/` (one file for each section), `utils/flagLayout.ts`, `utils/genePrediction.ts`, `utils/goTerms.ts`,
`utils/starshipComponents.ts` and `utils/starshipElement.ts` (read), `App.tsx`, `utils/viewMenu.ts`.

## Tests

Pure tests of the tallies and of the label layout over the real records of the two Starships (cut down from
`docs/redesign/mockups/data/`), with the numbers the approved mock-ups print as oracles. Render tests of the page over both Starships and
over a Starship result with no Gene Prediction support block (an older dataset). The scans for typography, contrast, links and "no empty
component".

## Done when

The page of `SSB002279.1` shows the heading figures of mock-up `f2`: 46 genes kept, 54 %, 35, 8 weak, 2 of 3; Gene Annotation 46, 11, 8,
18, 2 and 5 regulation genes; one cluster, Terpene. `SSB000683.1` shows those of `f3`: 58, 61 %, 34, 12, 5 of 7; 58, 11, 5, 19, 0 with an EC number
and 4 regulation genes; no cluster, with its one line. Panel for panel the page has the titles, the order and the numbers of the mock-up.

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

**What was built.** A Starship's view `dashboard` (`#/s/<sample>/all/dashboard`) draws `pages/StarshipDashboardPage.tsx` (`App.tsx`: `isStarship` decides; a genome keeps BGC Mining's page until T804). Everything the page shows comes from one view model, `utils/starshipDashboard.ts` `starshipDashboardView(report, element)`, which joins the readers the app already has (none of them was duplicated and the one-reader scans pass):

- `utils/genePrediction.ts` gained `toolBars` (the bars of every tool, MetaEuk's and miniprot's evidence models behind a rule, T790's `evidence_models`), `miniprotSupportedGenes` and `hostModelsUsed`; `utils/goTerms.ts` gained `goSlimView` (T792's slim, the unit line with the test's result); `utils/starshipComponents.ts` rows gained the numeric span and strand of the locus; `utils/starshipElement.ts` gained `ElementRecord` (the head's family, navis and haplotype and the eight rows of the element record; `elementRows` and its tests are unchanged).
- New pure modules: `dashboardGenes.ts` (the flat `DashboardGene` row read through `geneAnnotation` / `geneProduct` and the tallies of Gene Annotation), `supportFigure.ts` (which rows the support figure has), `elementMap.ts` and `flagLayout.ts` (the map's geometry and the lanes of its labels, a port of the mock-up tool's `element_map` and `place_flags`).
- Components: `components/dashboard/ElementMap.tsx`, `FilesMenu.tsx`, and `components/dashboard/starship/` (`StarshipDashboard`, `StarshipHead`, `GenePredictionSection`, `GeneAnnotationSection`, `BgcPredictionSection`, `ElementRecord`, `ToolBars`, `MachineryTable`, `SupportFigure`, `StateMark`, `RoleSwatch`) over T800's frame and chart parts. `StarshipDashboard` has an `after` slot for T802's sections 4 to 7 and `extraAnnotationPanels` for the catalytic integrity and gene-family panels of a Starship with no detected cluster.
- `index.css` / `tailwind.config.js`: the three alignment shades (`alignment` tokens with a dark pair), the two hatchings and the flag stem.

**The numbers.** `SSB002279.1`: 46 genes kept, 54 %, 35, 8 weak, 2 of 3; Gene Annotation 46, 11, 8, 18, 2 and 5 regulation genes; one cluster, Terpene. `SSB000683.1`: 58, 61 %, 34, 12, 5 of 7; 58, 11, 5, 19, 0 and 4; no cluster, with its one line. The panels have the titles and the order of `f2` and `f3`; the support grid, the tool bars, the GO rows and the annotator coverage equal the approved pages cell for cell (asserted in `starshipDashboard.test.mjs`). The map's rows, ticks, gene outlines (365 genes of the longest element included), flags with their lane and side, and brackets equal what `docs/redesign/tools/build_dashboards.py` `element_map` drew (`elementMap.oracle.json`, made by `tests/fixtures/web/starship_dashboard/make_map_oracle.py`).

**Where the page differs from the mock-ups, and why.** The genome-independent readers say: starfish's families are listed in the app's order (the Myb row before NLR); a gene named by no rung is "No name found" (the app never spells the producer's placeholder); a gene's class is "Starship captain (tyrosine recombinase)" on a Starship (T634), not "candidate"; the legend of the curation marks uses the app's `CURATION_WORDS`; the detectors that ran are listed in the order of `MINING_PRODUCERS`; the ruler of the cluster's spans has fewer ticks (T800's `Spans`); the id in the head is text, not a heading (the app owns the one `h1`); `Files` lists the server's own listing, in the order of the Final output card. The element map was not grown from `SequenceTrack.tsx`: that track is a zoomable strip in pixels, this one is drawn in percentages of its row (as the mock-up is) and keeps its own geometry; `SequenceTrack` is unchanged.

**What the page does with a result that lacks a block.** No support list: no support panel, no weak figure (null is never zero), miniprot's own count for the genes with an intact alignment. No evidence-model count: no MetaEuk bar. No GO block: no GO panel. No gene summary: no Gene Annotation section and the map draws outlines. No genes outside the BGCs recorded: no map. No Gene Prediction record: no section 1 and no map. Each is a test (`starshipDashboard.test.mjs`, `starshipDashboardRender.test.mjs`).

**Left for the next cards.** A column of the support figure does not open its gene (a row of 365 tab stops is worse than none: the flags of the map do link to the Genes view with `gene=<locus tag>`, which T803 reads). The page's sections 4 to 7 and the Starship's catalytic-integrity and gene-family panels are T802's. `docs/web_app.md`, the `WB-` rules and the two help pages are T809's; `CLAUDE.md` has the paragraph for this page.

**Live check.** A scratch results root with copies of `SSB002279.1` and `SSB000683.1` (the batch folder was only read); their `bgc_annotate.json` carried no `go_terms` or `family_names`, so the replay of `tests/fixtures/annotation/go_terms/make_go_terms_fixture.py` (`replay`) wrote both into the copies. The server of this branch ran on port 8801; per width and theme the document had no sideways scroll, nothing wider than its box, no text under 12.33 px, every text at 4.5:1 or more by its rendered colours, no two flags meeting, a visible ring on all 19 tab stops of the page, and the Files menu answered Down, Escape and Tab as the view menu's `More` does.

**The command to see it.**

```bash
npm --prefix web ci && npm --prefix web run build
funsuite view --upload-dir /tmp/funsuite-uploads --host 127.0.0.1 --port 8801 --no-browser
# then open the folder of Starship results from the Home page (Open a results folder), or
#   http://127.0.0.1:8801/#/s/<folder id>%2FSSB002279.1/all/dashboard
```
