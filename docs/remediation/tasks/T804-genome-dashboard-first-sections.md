# T804 · Web: the genome dashboard: head, Gene Annotation, BGC Prediction, BGC Annotation

**Status:** todo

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
