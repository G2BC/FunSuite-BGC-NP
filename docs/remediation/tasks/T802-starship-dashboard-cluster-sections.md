# T802 · Web: the Starship dashboard: BGC Annotation, Chemical Structures, Chemical Classification, Bioactivities

**Status:** todo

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
