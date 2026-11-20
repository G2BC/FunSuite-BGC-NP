# T805 · Web: the genome dashboard: Chemical Structures, Chemical Classification, Bioactivities, for many compounds

**Status:** done (t805-genome-dashboard-chemistry-sections; sections 5 to 7 of the genome dashboard; `npm --prefix web test` 4,762 pass, 0 fail, 18 skipped as at the base; `tsc` and `npm run build` clean; `python scripts/local_ci.py --ref t805-genome-dashboard-chemistry-sections --jobs web` and the Python tests that read docs or web sources pass, `ruff check src workflow tests` clean; the page was run in headless Chrome on the real genome `GCA_012959155.1` (the kept tree with BGC Annotate replayed and its curated join made again) and on the real Starships `SSB002279.1` and `SSB000683.1` at 1280, 1440, 1920, 1100, 768, 390 and 320 px in both themes, with a Tab sweep (386 stops, every one with an indicator), a rendered-contrast sweep (no text under 4.5:1) and the clicks of a card, a CHAMOIS column, a class link and a chip; not run: a genome with no structure at all in a browser (it is rendered from the real record with the blocks taken out)).

**Feature:** Web app · the genome half of stage 3

TypeScript · effort M to L · depends on: T804 · spec: `docs/redesign/proposal.md` §6.17 and §6.18; mock-ups `f1` and `f5`; the functions `chemical_structures`, `chemical_classification`, `bioactivities`, `property_matrix` and `fingerprint` of `docs/redesign/tools/build_sections.py`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

The three chemistry sections of a genome hold many structures of two kinds: the curated compounds of a matched cluster, and the
predicted core scaffold of a cluster with no curated match. T802 built these sections for the few compounds of a Starship; a genome needs
the forms that hold many.

## What to do

1. **Section 5, Chemical Structures.** Heading figures: clusters with a structure of record; curated compounds; predicted scaffolds; core
   enzymes; antiSMASH core structures. A predicted structure has no name: it is labelled as the core scaffold of its cluster. Panels: the
   gallery of the structures of record; `Structure route`; `A-domain substrates` (above 14 domains: by the number of predictors, then the
   10 most frequent substrates of the first call); `BGC-MAP match score`; `Closest characterized clusters` (the 4 highest of each source);
   `Domain architecture of the cores` (the 12 longest); `antiSMASH's core structures` (the 10 most shared).
2. **Section 6, Chemical Classification.** The two hierarchies, substituents, alternative parents, `Rule-based class`, the consensus class
   against the rule-based class, and the CHAMOIS classes of every cluster as one banded table.
3. **Section 7, Bioactivities**, for more than four compounds: `Physicochemical properties` (a matrix, one row for each compound, with the
   limits of the rule of five); `Against the approved drugs` (a table of percentiles); `ADMET-AI: percentile among approved drugs`;
   `Deep-PK: the calls`; `Toxicity calls` (full width, in columns); `Deep-PK: the measured values` (full width, two columns of strips,
   one column where two would be narrower than a row needs).
4. Every table of these sections names a compound by its mark and its name; the legend says what the colour means.

## Files

The shared section files of T802, new `components/dashboard/charts/PropertyMatrix.tsx` and `EndpointTable.tsx`, `utils/compoundMarks.ts`,
`utils/curatedProfile.ts`, `utils/deeppk.ts`, `utils/chamois.ts` (read), `pages/GenomeDashboardPage.tsx`.

## Tests

Render tests over the cut-down *Fusarium* records (6 curated compounds and 6 predicted scaffolds, 11 profiled) and over a genome with no
structure (the three sections say so in one line each). The table widths at 1280 px: no table scrolls sideways.

## Done when

On `GCA_012959155.1`: 12 structures of record, 6 and 6; 98 core enzymes; 25 core structures; 11 structures classified in 4 pathways; 70
clusters with a CHAMOIS answer; 11 structures profiled over 73 and 41 endpoints; 24 strips with 11 marks each. No page or table scrolls
sideways from 320 to 1920 px, including 768 and 1100 px.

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

**What was built.** The three chemistry sections of the genome dashboard, after BGC Annotation and in the order of the approved page `f1` (and `f5`, dark): Chemical Structures, Chemical Classification, Bioactivities, Pharmacokinetics and ADMET. They reuse the Starship's view models and components (T802: `components/dashboard/sections/`, `utils/{chemicalStructures,chemicalClassification,bioactivities}Dashboard.ts`; nothing forked) and add only what many compounds need. A genome with at least one cluster always has the three sections and the chips of the navigation; one with no structure, class or profile says so in one line each, in the words of the approved page (`CHEMICAL_STRUCTURES_EMPTY`, `CHEMICAL_CLASSIFICATION_EMPTY`, `BIOACTIVITIES_EMPTY`); a Starship with none still draws none (T802).

- **Section 5.** `chemicalStructuresView({ clusters, kind: 'genome' })` adds `Domain architecture of the cores` (the 12 core enzymes with the most domains over every cluster; `coreDomainsPanel`, cut out of the per-cluster builder the Starship uses in section 4). Twelve cards lie six to a row, each named by its mark (the colour says the kind, curated or predicted; the shape says which compound) with the legend of the kinds. **The A-domain panel now reads every A domain of the record** (`structureRoute.ts` `aDomainsOfRecord`): 45 domains of 19 clusters, as the mock-up counts them, where the cores' own domains were 42 of 18 (a domain on a gene no routing tool named, and one no predictor called, are still domains of the cluster).
- **Section 6.** `utils/genomeChemicalClassification.ts` keeps the four panels of the compounds (`compoundClassPanels`, cut out of the Starship builder) and adds the clusters by rule-based class (`ruleBasedClass` of `curatedClassification.ts`, the one reader: "not assigned" for a cluster the step recorded and the rules gave no class, nothing for one it has no record for), the consensus class against it (`HeatTable` with a new `stretch`), and **the CHAMOIS classes of every cluster as one table** (`charts/ClusterMatrix.tsx`: 70 columns in the order of the classes of all clusters, 14 rows, a filled cell is a class at the floor 0.9 shaded from the floor to 1 by `shadeAbove`, holding its number for a screen reader; above 50 columns a column is a band of its class's colour and a link named by its cluster). The figure "clusters with a CHAMOIS answer" now counts the clusters whose CHAMOIS state is `available` (it ran), not the ones with a class: 70 of 81 on *Fusarium* (67 have a class); the Starship's figure follows it.
- **Section 7.** With more than four compounds the matrix of properties leads and the toxicity calls take the full width in three columns of bars (`StackedBars` `columns`), after ADMET-AI's table and Deep-PK's calls, as on `f1`; with up to four the page is the Starship's. The strips (two columns, one where two would be narrower than a row, T802) hold 11 marks each.
- **A fault found on the real result.** RAIChU's own drawing begins with an XML declaration and a doctype, and `predictedStructure.ts` asked for `<svg` first: no predicted scaffold had a drawing on any real result (T802's tests used derived markup). `SVG_DOCUMENT` accepts the prolog; the twelve cards now all have a drawing.
- **Small repairs on shared parts.** `PropertyMatrix` draws no bar for a value of 0 (a bar of no size); `Fingerprint`'s cells are 20 and 16 px (they were 22 and 18) and its width, like the CHAMOIS table's, is one number of `utils/tableWidths.ts`, so the Deep-PK calls (1,211 px) and the CHAMOIS table (1,240 px) no longer scroll in a panel of 1,184 px at 1280 px.

**The numbers (all asserted in `genomeChemistry.test.mjs`, each also against the mock-up's own Python counts of the same records).** On `GCA_012959155.1`: 12 structures of record, 6 curated compounds and 6 predicted scaffolds, 98 core enzymes, 25 core structures; the structure route donut 6, 14, 23, 24, 11, 3; 45 A domains (2, 8, 34 by the number of predictors; Leu 8, Ala 6, Pro 4 ...); 5 BGC-MAP scores; the four highest closest clusters of each source; 54 cores with two domains or more, the 12 longest drawn; 11 structures classified in 4 pathways (10 NP-Classifier, 9 ClassyFire paths); the rule-based classes 24, 22, 14, 11, 7, 3; 70 clusters with a CHAMOIS answer in 14 rows (67, 67, 67, 38, 37, 28, 19, 19, 18, 10, 8, 7, 6, 6); 11 structures profiled (6 curated, 5 predicted: one scaffold has no physicochemical profile) over 73 Deep-PK and 41 ADMET-AI endpoints, QED 0.04 to 0.87, 24 strips with 11 marks each, 28 toxicity endpoints (68 toxic, 240 safe).

**Where the page differs from the mock-up, and why.** The legend of the CHAMOIS bands follows the columns (Isocyanide before Alkaloid), where the mock-up's legend and columns disagreed; the shade is the page's heat scale (strong is dark in the light theme and light in the dark one, so the unit line says "the stronger the shade"); the Deep-PK strips balance their two columns by height (Toxicity falls in the right one); the drugs table repeats the legend of the kinds under the matrix's.

**Left for the next cards.** The `Compounds` view (T807) is the table of the same compounds. `docs/web_app.md`, the `WB-` rules and the help pages are T809's; `CLAUDE.md` has the paragraph. At 1100 px ADMET-AI's table and Deep-PK's calls scroll inside their own labelled region (they hold 41 and 49 endpoints); the page never scrolls sideways.

**Live check.** A scratch copy of T804's replayed tree of the genome with its curated join made again on the copy (`funsuite curated-join`: the replay makes the kept `structure_of_record.json` stale, which the server will not merge), served by `funsuite view` from the branch's code; the Starships are T804's copies opened as a results folder. The fixture `genomeDashboard.records.json.gz` is rebuilt from that served answer (`make_genome_records.py`; 995 KB gzipped) and a test reads the three sections from it. Per width and theme: no sideways page scroll, no element wider than its panel outside a labelled scroller, no text under 12.33 px, every text at 4.5:1 or more by its rendered colours; at 1280, 1440 and 1920 px no table of the three sections scrolls.

**The command to see it.**

```bash
npm --prefix web ci && npm --prefix web run build
funsuite view --upload-dir /tmp/funsuite-uploads --host 127.0.0.1 --port 8805 --no-browser
# then open a folder of genome results from the Home page (Open a results folder), or
#   http://127.0.0.1:8805/#/s/<sample>/all/dashboard
# the test fixture is rebuilt with:
#   python3 tests/fixtures/web/genome_dashboard/make_genome_records.py http://127.0.0.1:8805 web/src/tests/genomeDashboard.records.json.gz fusarium=<sample key>
```
