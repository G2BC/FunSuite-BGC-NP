# T800 · Web: the dashboard's frame, its chart parts and its tallies

**Status:** in progress (branch t800-dashboard-foundation; the parts, tokens, pure helpers and their pure tests are written, the render tests and the guideline blocks are next)

**Feature:** Web app · foundation of stage 3

TypeScript · effort M to L · depends on: T795 · spec: `docs/redesign/proposal.md` §6.14 (the seven sections), §6.8 (contrast and colour) and stage 3 of §9; mock-ups `f1` and `f2`; `docs/redesign/mockups/mockup.css` and `docs/redesign/tools/build_sections.py`, `build_visual.py`

Part of the web redesign: the order, the lanes and the decisions are in [`web_redesign_plan_2026-11-18.md`](../web_redesign_plan_2026-11-18.md).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under
**Files**. The approved mock-ups are static pages: open them in a browser, and read `docs/redesign/tools/build_sections.py` where a card
names one of its functions, because that function is the worked example of the tally or the chart.

## Why this card exists

Both dashboards are built from the same parts: seven numbered sections, each with its colour and its heading figures, a grid of panels,
and about a dozen kinds of chart. The project has no chart library and will not get one: every chart is hand-written HTML or SVG. Building
the parts once, with their tests, keeps the two dashboards equal and each dashboard card small.

## What to do

1. `components/dashboard/DashboardSection.tsx`: the number, the title, the section colour, the heading figures (a figure with no value is
   not drawn), the panel grid; `SectionNav` with one chip for each section drawn.
2. `components/dashboard/Panel.tsx`: the title, a `RuleLink` where the panel rests on a rule, a unit line, the body. A panel with no body
   is not drawn. `utils/panelFlow.ts`, pure: panels in rows of twelve columns, a row that does not fill stretched, one small panel left
   alone paired with the row before it (the function `flow` of `build_sections.py`).
3. The chart parts, each a small component with a text alternative and no colour as the only cue: horizontal bars (a ranked table),
   stacked bars, a donut, concentric rings, columns, a scatter, a heat table, a table of counts by two readings with totals, family rows
   (the id in a chip, the description, a bar), one whole bar split into parts, spans on a sequence, an icicle. Sizes and type from the
   project's tokens; no text under 12.33 px; a bar, a mark and a cell hold 3:1 against the card in both themes.
4. The seven section colours and the evidence-level scale as tokens (each a tone on which white text holds 4.5:1), with their dark pairs.
5. `components/common/CompoundMark.tsx` and pure `utils/compoundMarks.ts`: up to six compounds each has its own colour and one of three
   shapes; more than six, the colour says the kind (curated compound, predicted core scaffold) and the shape which compound of that kind,
   eight shapes to a kind; with more than eight of a kind that kind keeps one mark.
6. `utils/dashboardTallies.ts`, pure: the counting helpers the sections share (genes by a field, by two fields, the genes of a role, the
   bases under a gene counted once). Where the final output already holds a count (`genome_summary.tsv`), a test compares.
7. A render harness for the tests: a section and a panel rendered with Vite's server-side renderer over real records, and the scan that
   fails an empty component.

No page uses these parts yet. This card ships them with their tests and nothing else.

## Files

New `web/src/components/dashboard/DashboardSection.tsx`, `Panel.tsx`, a folder `components/dashboard/charts/`, `components/common/CompoundMark.tsx`,
`utils/panelFlow.ts`, `utils/compoundMarks.ts`, `utils/dashboardTallies.ts`, `web/tailwind.config.js`, `index.css`, new tests.

## Tests

Pure tests: `panelFlow` (the row cases, with mutants), `compoundMarks` (1, 3, 6, 7, 11 and 20 compounds), the tallies over cut-down real
records. Render tests of each chart part over a few values, with its text alternative. The scans of `frontendGuidelines.test.mjs` computed
over the new tokens: contrast of each section colour and of each chart tone, the type floor, the `dark:` pairs.

## Done when

Every part renders alone in both themes with no finding of the guideline scans, and a storybook-like test page is **not** added to the
app (mock data never ships). The parts are ready for T801.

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
