# T805 · Web: the genome dashboard: Chemical Structures, Chemical Classification, Bioactivities, for many compounds

**Status:** todo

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
