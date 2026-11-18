# T801 · Web: the Starship dashboard: head, element map, Gene Prediction, Gene Annotation, BGC Prediction

**Status:** todo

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
