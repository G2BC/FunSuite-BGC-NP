# T804 · Web: the genome dashboard: head, Gene Annotation, BGC Prediction, BGC Annotation

**Status:** done (t804-genome-dashboard-first-sections; the head and sections 2 to 4 of the genome dashboard; `npm --prefix web test` 4,662 pass, 0 fail, 18 skipped as at the base; `tsc` and `npm run build` clean; `python scripts/local_ci.py --ref t804-genome-dashboard-first-sections --jobs web` passes; the Python tests that read docs or web sources pass (866) and `ruff check src workflow tests` is clean; the page was run in headless Chrome on the real genome `GCA_012959155.1` (the kept tree with BGC Annotate's reconciliation replayed, and the tree as it is) at 1280, 1440, 1920, 1100, 768, 390 and 320 px in both themes, with a Tab sweep of the focus rings (262 stops, every one with an indicator), a rendered-contrast sweep (no text under 4.5:1) and the clicks of the chips, the Files menu, a class link and a cluster column; the Starships `SSB002279.1` and `SSB000683.1` were run at the same widths to check that the shared parts did not move; not run: the gene map of every cluster on a served genome of 40 clusters or fewer (no such result exists: it is rendered from a cut of the real one and drawn in a browser from the static HTML of the render, light and dark, at 1280 px), the self-resistance panel on a served result (the gate of every result that exists is closed: the open case is tested on the record changed in the test))

**Feature:** Web app · the genome half of stage 3

TypeScript · effort L · depends on: T802, T791, T792, T793 and T810 · spec: `docs/redesign/proposal.md` §6.3, §6.17 and §6.18; mock-ups `f1` and `f5` (dark); the functions `genome_page`, `gene_annotation`, `bgc_prediction`, `bgc_annotation`, `topology_item`, `virulence_item`, `resistance_item` and `go_item` of `docs/redesign/tools/build_sections.py`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

A genome opens today on the BGC Mining page; what the run found is spread over five step pages, each with its own table of the same
clusters. The approved dashboard has six sections on one page.

## What to do

1. New `pages/GenomeDashboardPage.tsx` at `…/all/dashboard`, the page a genome opens on. The head: organism and strain, the sample id,
   taxon and lineage, the day of the run, the Files menu, one line for each step that failed or is degraded.
2. **Section 2, Gene Annotation.** Heading figures: genes; with an assigned role; at level E1 or E2; with a product name; with an EC
   number; transporters; regulation genes. Panels in this order: `Role`, `Evidence level by role`, `Where a product name comes from`,
   `Review flags`, `Localization`, `Transmembrane and secreted proteins` (one table of the genes by secretion class and number of membrane
   helices, with the totals and the count of GPI anchors by the proxy; rule BA-25), `GO term enrichment by cluster class` (T792: the four
   most significant lead terms of each class, a circle whose size is the number of genes and whose shade is the adjusted p-value, the
   number printed beside it), `Annotator coverage`.
3. **Section 3, BGC Prediction.** Heading figures in this order: clusters; with two or more detector types; at a contig edge; megabases in
   clusters; with a captain within the recorded distance. Panels: `Clusters by class`, `Detector agreement`, `Cluster size`,
   `Evidence tier by class`, `Every cluster, column by column`, `Candidate captains`. The gene map of every cluster is drawn only for a
   genome of 40 clusters or fewer.
4. **Section 4, BGC Annotation.** Heading figures: curated matches (S1, S2); related (S3); weak (S4); scaffold biosynthesis genes;
   tailoring enzymes; regulator families; transporter families. Panels in the user's order: `Role composition of every cluster`;
   `Curated label`; `How close to a curated cluster`; `Protein class` (the 12 most frequent); `Gene roles by class`; `Core enzymes`;
   `Catalytic checks of the cores`; `Catalytic integrity`; `Precursor and tailoring enzymes` (a class with a precursor enzyme is always a
   row); `CAZymes` (the catalytic families and the CBM modules, both shown; card T810); `P450`; `MEROPS`; `Regulator families`; `Transporter families`; `Virulence axis` (three bars that narrow from the genes
   with a claim to the supported genes, then the supported genes by family, split by classical secretion; the candidates and the tested
   negatives counted in one line); `Self resistance` (four figures; the clusters with a candidate by class; the candidate genes by role;
   by the copies of their marker outside every cluster; **no gene is named and there is no table**: the user's rule of 2026-11-18 is
   that a dashboard shows a chart with a summary and the detail stays in each cluster). **The panel is drawn only while the release gate
   of the resistance track is open (`resistanceGate(metadata).surfaced`; the user's answer to W1 on 2026-11-18, option A, card T793)**: on
   every result that exists today the gate is closed and the panel is absent. A render test proves both cases (a closed gate: no panel;
   an open gate, made by changing the record in the test: the panel of the mock-up).
5. Long lists are cut and say of how many in the unit line. Every chart links to the list or the cluster it summarises where one exists.

## Files

New `web/src/pages/GenomeDashboardPage.tsx`, `components/dashboard/genome/` (one file for each section), `components/dashboard/ClusterAtlas.tsx`,
the shared section files of T802, `utils/dashboardTallies.ts`, `utils/goTerms.ts`, `utils/familyNames.ts`, `utils/annotationRecord.ts`,
`utils/evidenceTier.ts`, `utils/knownCluster.ts`, `utils/captainOrientation.ts` (read), `App.tsx`, `utils/viewMenu.ts`.

## Tests

Pure tests of the tallies over cut-down records of the *Fusarium avenaceum* dataset, with the numbers of the approved mock-up as
oracles. Render tests over the six real datasets of `resultStates.test.mjs` (a genome with no structure, a genome with no annotator, a
zero-cluster report) and over the cut-down *Fusarium* records. The scans, and the scan that the page contains no table of self-resistance
genes.

## Done when

On `GCA_012959155.1` the page shows the figures of mock-up `f1`: Gene Annotation 1,685 genes, 669, 190, 1,139, 161, 110 transporters,
78 regulation genes; BGC Prediction 81, 68, 5, 4.47 Mb, 1; BGC Annotation 7, 24, 12, 96, 278, 17, 21. The table of secretion against
helices reads 144, 1, 3 in its first row and 1,685 in its corner. The virulence panel reads 867, 448 and 12. The self-resistance panel
is absent, because the gate is closed (with the gate opened in a test it reads 24 genes in 17 of 81 clusters). A genome whose run has no GO block, no virulence block and no family
names draws the page without those panels and without an error.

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

**What was built.** The page a whole genome opens on, `#/s/<sample>/all/dashboard`: the head and sections 2 to 4 of the approved page `f1` (and `f5`, dark), after the chips of the sections. Each section is a pure view model over the readers the app already has plus a component under `web/src/components/dashboard/genome/`; a section or a panel the result has no records for is not drawn.

- `utils/genomeDashboard.ts` joins everything into `genomeDashboardView(report)` (the head and its degraded-step lines through `headView` of the Starship page, the genes, the topology table, the GO terms, the annotator coverage, the three sections). `utils/dashboardGenes.ts` gains `readGenomeGenes` (every annotated gene of a genome is a gene of a cluster, listed once with its cluster ids), `topologyTable` (secretion class against membrane helices; a gene whose helix count was not assessed is in a column of its own) and `tmCount` and `gpiProxy` on the gene row. `utils/goTerms.ts` gains `goEnrichmentView` (the four lead terms of each class, the circle's size and p-value step). `utils/genomeBgcPrediction.ts` (figures, class donut, the UpSet of detector combinations, cluster size, tier by class, the barcode, the captains table), `utils/clusterAtlas.ts` (the gene map of every cluster, one scale, 40 clusters or fewer) and `utils/genomeBgcAnnotation.ts` (the panels in the user's order, reusing the Starship's panel builders of `bgcAnnotationDashboard.ts`, now exported, with one part and no split; `coreCountPanels` was cut out of `corePanels` so a genome counts the cores of every cluster at once).
- Components: `GenomeDashboard`, `GenomeHead`, `GenomeGeneAnnotationSection`, `GenomeBgcPredictionSection`, `GenomeBgcAnnotationSection`, `CaptainsTable`, `ClassLink`; `ClusterAtlas`, `StepAlerts`; charts `Upset`, `Barcode`, `GoEnrichment`. `GeneAnnotationSection.tsx` of the Starship page now exports its panels (`rolePanel`, `levelPanel`, `namingPanel`, `flagsPanel`, `localizationPanel`, `coveragePanel`) and the genome shares them. `App.tsx` draws `GenomeDashboardPage` for the dashboard view of a genome.
- Two small additions to existing readers: `evidenceTier.ts` (`EVIDENCE_TIER_CODES`, `hasTwoDetectorTypes`, `MARKED_TIER_CODES`, `tierMarkOf`: the one place a tier word is spelled) and `starshipMachinery.ts` (`hasNearestCaptain`); `CuratedSourceView.coverage` in `annotationRecord.ts`. Tokens `pvalue` (`--dv-p-1` to `--dv-p-4`) in `tailwind.config.js` and `index.css`.

**The numbers.** On `GCA_012959155.1` the page shows the figures of `f1`: Gene Annotation 1,685 genes, 669, 190, 1,139, 161, 110 transporters, 78 regulation genes; BGC Prediction 81, 68, 5, 4.47 Mb, 1; BGC Annotation 7, 24, 12, 96, 278, 17, 21. The table of secretion against helices reads 144, 1, 3 in its first row and 1,685 in its corner (11 genes anchored by the GPI proxy); the virulence axis reads 867, 448 and 12 (855 candidates not charted, 88 tested without a phenotype); the self-resistance panel is absent because the gate is closed, and with the gate opened in a test it reads 24 genes in 17 of 81 clusters. The GO panel has 6 classes and 20 lead terms; detector agreement 33, 30, 10, 3, 2, 2, 1; four captains, one within 1,000 bp; 98 core enzymes (12 failed, 12 passed checks); 38 clusters with no curated label. Every count is also compared with the mock-up's own Python tally of the same genes (`docs/redesign/mockups/data/viz_genome_fusarium.json`, `dash_genome_fusarium.json`, `go_genome_fusarium.json`).

**Where the page differs from the mock-up, and why.** The name panel adds "Signature identifier" (46 genes) because the web's ladder has the rung; the CAZymes show both the catalytic families and the CBM modules (T810), so GH is 23 and CBM 4 where the mock-up, made before, drew GH 20; the GO tooltip prints the two counts the record holds and no fold change (the web computes no statistic); "overlaps captain" is printed for a cluster that overlaps its captain (the mock-up printed nothing); the three-panel row of regulator, transporter and virulence panels keeps span 4 each when the self-resistance panel is absent (the flow stretches a row only when it does not fill). `Donut` and `Rings` keep 190 px for their list beside the picture (they kept 150): in a narrow panel the list goes under the picture instead of breaking a word ("Cytoplas m" at 1100 px); the Starship pages draw the same, so they were run again.

**Left for the next cards.** The three chemistry sections of the page (Chemical Structures, Chemical Classification, Bioactivities) are T805 (`GenomeDashboard`'s `after` slot and the chips are ready; the fixture `genomeDashboard.records.json.gz` keeps only the structure route and the cores of each cluster and is widened there). `StarshipHead.tsx` still carries its own copy of the degraded-step lines that `StepAlerts.tsx` now draws for the genome (its guideline pin reads the markup in that file; T808 can fold them). `pages/DashboardPage.tsx` is reached by no address any more and goes with T808. `docs/web_app.md`, the `WB-` rules and the help pages are T809's; `CLAUDE.md` has the paragraph.

**Live check.** A scratch copy of the kept tree of `GCA_012959155.1` (the rule environments and the tool outputs left out) with BGC Annotate's reconciliation replayed on its kept evidence tables (`runner._reconcile` through `tests/fixtures/annotation/family_names/make_family_names_fixture.replay`; the report's genes, summaries and `metadata.reconciliation` written back, so the served dataset carries the GO terms, the family names and the CAZy families), served by `funsuite view` on port 8804 from the branch's code; a second copy with the report as the kept run wrote it (no GO block and no family names: the page draws the rest, with the families by their ids and no GO panel) opened as a results folder. Per width and theme: no sideways scroll, nothing wider than its box outside a labelled scroller, no text under 12.33 px, every text at 4.5:1 or more by its rendered colours; a Tab sweep of 262 stops; the chip scrolls to its section and focuses the heading without changing the address, a class link opens the Clusters view filtered to that class (24 of 81 for NRPS), a cluster column opens that cluster's BGC Annotate view.

**The command to see it.**

```bash
npm --prefix web ci && npm --prefix web run build
funsuite view --upload-dir /tmp/funsuite-uploads --host 127.0.0.1 --port 8804 --no-browser
# then open a folder of genome results from the Home page (Open a results folder), or
#   http://127.0.0.1:8804/#/s/<sample>/all/dashboard
# the test fixture is rebuilt with:
#   python3 tests/fixtures/web/genome_dashboard/make_genome_records.py http://127.0.0.1:8804 web/src/tests/genomeDashboard.records.json.gz fusarium=<sample key>
```
