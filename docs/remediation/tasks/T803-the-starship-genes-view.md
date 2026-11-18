# T803 · Web: the Starship's `Genes` view, one table from the two gene tables

**Status:** todo

**Feature:** Web app · the Starship part of stage 4

TypeScript · effort M · depends on: T797 · spec: `docs/redesign/proposal.md` §6.4, §6.5 and stage 4 of §9; mock-up `a7`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

A Starship's genes are listed twice today, on the BGC Mining page (with the whole-sequence track) and on the BGC Annotate page (with
the roles), with different columns. The approved design has one view `Genes` for the element.

## What to do

1. One table of every gene Gene Prediction kept: the gene with its coordinates and strand, the product, the role and level, the protein
   class and integrity, the localization and secretion, CoreFinder's label, the cluster it belongs to, the weak-model flag.
2. The column sets and the filter are in the address (T799 when it has landed; until then the defaults).
3. A gene's evidence opens as today, from the rows the server gives for the gene.
4. The table pages on the client and is a real table in a labelled scroll region; its header sticks with the room the page's scroll padding
   needs.

## Files

`web/src/components/dashboard/SequenceGenesSection.tsx`, `components/annotation/AllGenesSection.tsx`, `GeneRoleTable.tsx`, `utils/sequenceGenes.ts`,
`utils/annotationRecord.ts` (read), a new `pages/StarshipGenesPage.tsx`.

## Tests

`sequenceGenes*.test.mjs`, `outsideGenes.test.mjs`, `annotateStates.test.mjs`, and the gene-table blocks of `frontendGuidelines.test.mjs`,
rewritten for the one table.

## Done when

The view matches mock-up `a7` at 1280 and 1920 px and lists the 46 genes of `SSB002279.1` and the 58 of `SSB000683.1`, each once.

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
