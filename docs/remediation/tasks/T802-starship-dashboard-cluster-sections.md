# T802 · Web: the Starship dashboard: BGC Annotation, Chemical Structures, Chemical Classification, Bioactivities

**Status:** done (t802-starship-dashboard-cluster-sections; sections 4 to 7 of the Starship dashboard; `npm --prefix web test` 4,439 pass, 0 fail, 18 skipped as at the base; `tsc` and `npm run build` clean; `python scripts/local_ci.py --ref t802-starship-dashboard-cluster-sections --jobs web` and the Python tests that read docs or web sources pass (525), `ruff check src workflow tests` clean; the page was run in headless Chrome on the real results `SSB002279.1` and `SSB000683.1` at 1280, 1440, 1920, 1100, 768, 390 and 320 px in both themes, with a Tab sweep of the focus rings; not run: a Starship with a predicted structure, A domains or the virulence and resistance tracks in a browser (no such result exists: those panels are tested on derived blocks), the longest Starship of the batch)

**Feature:** Web app · the Starship half of stage 3

TypeScript · effort L · depends on: T801, T791 and T810 · spec: `docs/redesign/proposal.md` §6.15 and §6.18; mock-up `f2`; the functions `bgc_annotation`, `enzyme_items`, `chemical_structures`, `chemical_classification`, `bioactivities` and `strip` of `docs/redesign/tools/build_sections.py`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

The four sections about a detected cluster. They are drawn only for a Starship on which a detector called a cluster (24 of the 368 of
the batch).

## What to do

1. **Section 4, BGC Annotation**, the panels in the user's order, each drawn when the Starship has records for it:
   `Roles: the cluster against the rest of the element`; `Core enzymes`; `Catalytic checks of the cores` (only when a core was checked);
   `Catalytic integrity` (only when a residue check read a gene); `Domain architecture of the cores`; `Precursor and tailoring enzymes`;
   `CAZymes` (by CAZy class, with the catalytic families and the CBM modules of each gene, both shown: the user's decision of 2026-11-18, card T810); `P450` (by PANTHER family); `MEROPS` (by catalytic type, with the families);
   `Regulator families`; `Transporter families`; `Curated reference match`; `Virulence axis`; `Self resistance`. A bar of a gene-family
   panel is split into the cluster and the rest of the element. Every family id is shown with its description (T791's reader).
2. **Section 5, Chemical Structures**, the panels of the genome page: the structures of record (the pipeline's own drawings, shown as
   images); `Structure route` for more than one cluster; `A-domain substrates`; `BGC-MAP match score`; `Closest characterized clusters`
   by source (two numbers that are not comparable); `antiSMASH's core structures`.
3. **Section 6, Chemical Classification**: the NP-Classifier and ClassyFire hierarchies, substituents, alternative parents, the CHAMOIS
   classes of the cluster, the classes of the cluster.
4. **Section 7, Bioactivities, Pharmacokinetics and ADMET**, for up to four compounds: `Against the approved drugs` (a radar),
   `Physicochemical properties` (bullets with the limits of the rule of five), `Toxicity calls`, `ADMET-AI: percentile among approved drugs`,
   `Deep-PK: the calls`, `Deep-PK: the measured values`.
5. **The measured values**: one strip for each endpoint, one mark for each compound, each compound its own mark (T800). Marks that would
   cover each other take a lane each. With five compounds or more, a value more than ten median absolute deviations from the median is
   drawn past a dashed break at its end of the strip, with its number in its title, and the strip is scaled to the others; below five
   compounds a strip whose values span more than a thousand times its middle value is logarithmic and says so. The rule is a pure
   function with its own tests.
6. The virulence axis charts only the genes the run grades `supported` and counts the others in one line (rule VX-5). The self-resistance
   panel follows T793. No Starship result that exists today records either track, so the tests use the genome's records for the parts
   and assert that a Starship without the blocks draws neither panel.

## Files

New files under `web/src/components/dashboard/sections/` (one for each of the four sections, shared with the genome dashboard),
`components/dashboard/charts/DeepPkStrips.tsx`, pure `utils/stripScale.ts`, `utils/familyNames.ts`, `utils/annotationRecord.ts` (read),
`utils/curatedChemistry.ts`, `utils/curatedProfile.ts`, `utils/curatedClassification.ts`, `utils/structureRoute.ts` (read),
`pages/StarshipDashboardPage.tsx`.

## Tests

Pure tests: the strip scale (the break, the lanes, the logarithmic case, one compound, equal values), the gene-family tallies. Render
tests over `SSB002279.1` and over a cut-down Starship with no curated compound. The scan that no component of the dashboard reads a record
field itself (the readers do).

## Done when

The page of `SSB002279.1` shows section 4 with eight panels (roles, core enzymes, catalytic integrity, precursor and tailoring enzymes,
CAZymes, P450, regulator families, curated reference match S1 at 99.4 % and 99.7 %), section 5 with 3 curated compounds and the two named
similar clusters, section 6 with 3 structures classified, section 7 with 3 structures profiled over 73 Deep-PK and 41 ADMET-AI endpoints,
as on mock-up `f2`.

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

**What was built.** The four sections of a Starship on which a detector called a cluster, after BGC Prediction and in the order of the approved page `f2`: BGC Annotation, Chemical Structures, Chemical Classification, Bioactivities, Pharmacokinetics and ADMET. Each is a pure view model over the readers the app already has plus a component under `web/src/components/dashboard/sections/` (shared with the genome dashboard, T804 and T805), and a section or a panel with no records is not drawn.

- `utils/bgcAnnotationDashboard.ts` (section 4 and `elementPanels`, the integrity and gene-family panels that a Starship with no cluster draws in Gene Annotation: `StarshipDashboardView.geneFamilies`), `chemicalStructuresDashboard.ts` (5), `chemicalClassificationDashboard.ts` (6), `bioactivitiesDashboard.ts` (7), `predictedStructure.ts` (RAIChU's scaffold, only where it is the structure of record), `stripScale.ts` (the strip rule, pure) and `radarGeometry.ts`.
- Readers extended (append only): `dashboardGenes.ts` (`integrity`, `cazy`, `secretionClass`, `virulenceAxis`, `selfResistance`), `structureRoute.ts` (`CoreView.architecture`, `AnalogHitView.similarityValue` / `sourceKey`), `annotationRecord.ts` (`CuratedSourceView` numbers), `structureOfRecord.ts` (`mass`), `curatedClassification.ts` and `classyfireMatch.ts` (the ClassyFire tree, substituents, alternative parents, the NP-Classifier pathway), `chamois.ts` (`chamoisProbabilityRows`), `curatedProfile.ts` (`compoundMeasures`: the numbers, ADMET-AI's endpoints and percentiles, Deep-PK's answer; ADMET-AI had no web reader).
- Components: `BgcAnnotationSection`, `ChemicalStructuresSection`, `ChemicalClassificationSection`, `BioactivitiesSection`, `PanelRule`, `SectionParts`; charts `Radar`, `Bullets`, `PropertyMatrix`, `Fingerprint`, `DeepPkStrips`, `Lollipop`, `CompoundLegend` over T800's parts. `StarshipDashboard` draws the four sections and lists them in the navigation.

**The numbers.** `SSB002279.1`: section 4 has the eight panels of `f2` (roles 19 cluster genes against 27, one terpene synthase, integrity 2 / 8 / 36, cytochrome P450 and glycosyltransferase, the CAZyme GT, the P450 PTHR24287, the four regulator families with `IPR007087` marked deleted, the curated match S1 at 99.4 % and 99.7 %); section 5 has the 3 curated compounds with PIKAChU's drawings and the two named similar clusters; section 6 the 3 structures classified (Terpenoids), ClassyFire's tree, substituents, alternative parents, CHAMOIS and the classes of the cluster; section 7 the 3 structures profiled over 73 Deep-PK and 41 ADMET-AI endpoints, QED 0.23 to 0.45, 28 toxicity endpoints, 24 strips. `SSB000683.1` draws none of the four sections and no chip for them. Each number is asserted in `starshipClusterSections.test.mjs` and, where the mock-up's own snapshot holds the same tally, compared with it.

**Decided by the plan and applied.** The virulence axis charts only the genes the run grades `supported` and counts the rest in one line (VX-5). The self-resistance summary follows the closed release gate, option A of W1 (T793): it exists only while `resistanceGate(metadata).surfaced`, so on every result that exists today it is absent; it is counts and charts, never a gene. A CAZyme is counted under every class it carries and shows its catalytic families and its binding modules (the user's decision of 2026-11-18, T810); a result written before `cazy_families` falls back to the gene's `subclass`.

**Where the page differs from the mock-up, and why.** With two clusters or more the panels of a cluster are drawn for each (the cluster's id in the title) and the element-wide ones once, split into "in a cluster" and "elsewhere"; the mock-up tool repeated them. The A-domain table reads the A domains attached to the cores, the mock-up the whole `a_domains` list. A predicted scaffold's card counts its ranked alternatives (`predictedStructure.ts`; the old scan that no file reads `structure_alternatives` lets that one file through: a count is no alternative drawn as the structure). Both icicles take the section's own tone (`var(--dv-bar)`), because the mock-up's pink and purple gave the dark theme 3.2:1 for the first level's text, and sit in a labelled scroll region so a narrow screen scrolls them instead of breaking a name in two. The Deep-PK calls table has 66 columns: it scrolls inside its own region below about 1500 px. The radar's labels are HTML around a drawing with no text. Chart colours that a view model names as hex (the integrity states, the domain chips, the label chips) are outlined with the chart edge and always have their words beside them.

**Left for the next cards.** The genome dashboard (T804, T805) reuses `components/dashboard/sections/` and `elementPanels(metadata, genes, null)`; its by-class charts (`byClass` of the resistance panel, the heat table of roles by class, the role composition of every cluster) are not built here. `docs/web_app.md`, the `WB-` rules and the help pages are T809's; `CLAUDE.md` has the paragraph.

**Live check.** A scratch results root with copies of `SSB002279.1` and `SSB000683.1` whose join of Chemical Structure and BGC Annotate was made again on the copy (`run_curated_join`, so the join is not stale and the served dataset carries the curated structures), the gene summaries as the batch wrote them (the mock-up's numbers); a second copy with BGC Annotate's reconciliation replayed (current `cazy_families`) opened in the same server. Per width and theme the document had no sideways scroll, nothing wider than its box, no text under 12.33 px, every text at 4.5:1 or more by its rendered colours, every image named, no console error; 159 tab stops, each with a visible ring and a 24 px target. A genome still opens BGC Mining's page.

**The command to see it.**

```bash
npm --prefix web ci && npm --prefix web run build
funsuite view --upload-dir /tmp/funsuite-uploads --host 127.0.0.1 --port 8802 --no-browser
# then open a folder of Starship results from the Home page (Open a results folder), or
#   http://127.0.0.1:8802/#/s/<folder id>%2FSSB002279.1/all/dashboard
```
