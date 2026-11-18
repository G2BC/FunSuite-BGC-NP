# T800 · Web: the dashboard's frame, its chart parts and its tallies

**Status:** done (branch t800-dashboard-foundation; the parts, the tokens, the pure helpers and the render harness are built and tested: `npm --prefix web test` 4,066 tests, 0 failing, 18 skipped as before; `npm --prefix web run build` clean; the Python tests that read docs and web sources pass; no page uses the parts and none was added, so the parts were drawn in a real browser on a scratch static page, not in the app: see Outcome)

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

## Outcome

**Built** (nothing outside `web/` and this file; no Python change):

- Tokens, `web/tailwind.config.js` and one appended block of `web/src/index.css` (variables `--dv-*`, one per theme, the way `--focus-ring` is made, and the `dv-` classes): `section` (the seven section colours: the fill under the white number holds 4.5:1, its dark pair is the bar and the ink on a dark card at 7:1 or more), `level` (E1 to E5, the strongest the most contrasting in each theme), `chart` (the outline of a filled part, the default bar, ink and paper, the neutral ramp, five heat shades), `mark` (six compound colours, the two kinds), `family` (the chip of an id by database).
- Pure, each with its own test and mutants: `utils/panelFlow.ts` (the function `flow`, every case checked against the Python), `utils/compoundMarks.ts` (1, 3, 6, 7, 11 and 20 compounds, the boundaries 8/9), `utils/dashboardTallies.ts` (tally, by two readings with totals, the genes of a role, the bases under the genes counted once, compared with `starship_summary.tsv` and the report's class and tier summaries), `utils/chartGeometry.ts` (shares, five heat shades, donut sectors, ring arcs, round axes, the ruler, icicle columns), `utils/dashboardSections.ts` (the seven sections, their variables, the family-id tone).
- Components: `components/dashboard/DashboardSection.tsx` (the section and `SectionNav`), `Panel.tsx`, `charts/` (RankedBars, StackedBars, Donut, Rings, Columns, Scatter, HeatTable, CrossTable, FamilyRows, WholeBar, Spans, Icicle, and the helpers ChartKeys, ChartScroller, PartsBar), `components/common/CompoundMark.tsx`.
- Tests: `panelFlow`, `compoundMarks`, `dashboardTallies`, `chartGeometry` (pure), `dashboardParts.test.mjs` with `dashboardHarness.mjs` (Vite server-side render of every part over `dashboardParts.records.json`, the real records cut down from the mock-ups' snapshots by `docs/redesign/mockups/data`; the scan `emptyDashboardParts` fails an empty component), and a block at the end of `frontendGuidelines.test.mjs` (token contrast in both themes with mutants, every variable declared, every class kept in the built stylesheet, no hex, opacity, font size, HTML sink or record in a part, every chart registered with its guard and its name).

**Decisions inside the card** (change any in T801 if a page needs it):

- **Shades are five steps, not a ramp.** The mock-up mixed the text colour in the browser; a continuous ramp has one band of luminance where neither ink nor paper holds 4.5:1. Five steps, each with its text colour, hold 4.5:1 in both themes (the test computes each).
- **Every filled part draws a 1 px outline (`--dv-edge`, 3:1 or more on a card in both themes)**, so a pale tone (E4, E5, the neutral ramp) is still an object of 3:1 without being darkened; the proposal's rule for class swatches, applied to bars, segments, sectors and cells.
- **The donut is annular paths with an outline**, not dashed circles, so the outline can be drawn; a single part is a whole ring by the even-odd rule.
- **The icicle** is drawn in columns whose weights add up to the same total, with a gap where a path stops early (the mock-up's columns did not stay level with their parents). Real case in the records: a compound with no NP-Classifier class is no block.
- **The ruler of `Spans` asks for 6 ticks**, not 12: at 12 the labels of a half-width panel touched (seen in the browser).
- **A chip of `SectionNav` is a link that scrolls and focuses the section's heading without changing the address** (the skip link's rule, T179); give it `pageHref` (the dashboard's own address) so a middle click opens the dashboard.
- **A panel takes its rule as a node** (`rule={<RuleLink id="BA-11" />}` written at the call site): `rulesDocument.test.mjs` reads the id as a string, and the parts name no rule.
- **Class names are spelled whole.** Tailwind drops a `components` class that no source spells whole: `dv-heat-${n}` and `dv-mk-${shape}` built by a template had no style in the built stylesheet (found in the browser: no shade, every mark a square). They are tables of literal names now (`HEAT_CLASS`, `SHAPE_CLASS`) and the guideline block fails a class of the block that no source writes whole or any template-built one.
- **`color-mix(in srgb, ...)`** is used for the heading band and the chips (as the mock-ups do); the project builds for current browsers.
- **Not built**, because a later card owns it: the radar, the bullets and property matrix, the fingerprint tables, the strips of measured values, the domain strip, the support figure, the tool bars (T802, T805, T801); the GO dot table.
- **One edit in the middle of `frontendGuidelines.test.mjs`**: two lines in the T431 registry (`NOT_A_RESULT`) for `DashboardSection.tsx` and `Panel.tsx`, because that test lists every top-level file of `components/dashboard`. Every other change is the appended block. T801 and later cards that add a top-level file there need the same line.
- **Docs.** The user-facing guides do not change (no page). The paragraph for `CLAUDE.md` and `docs/web_app.md`, for T809: the dashboards are built from `components/dashboard/` (`DashboardSection` with `flowPanels`, `Panel`, `charts/`) and `components/common/CompoundMark.tsx`; colours are the `section`, `level`, `chart`, `mark` and `family` tokens read through `--dv-*`; every chart returns nothing for no data and names itself; counts come from `utils/dashboardTallies.ts`, which reads no field and which a page feeds through the module that owns the field.

**Verified.** `npm --prefix web test` (4,066 tests: 4,048 pass, 18 skipped as before, 0 fail), `npm --prefix web run build`, `pytest -m "not integration"` over `test_step_words`, `test_docs_layout`, `test_features_and_rules`, `test_host_environment`, `test_local_ci`, `test_not_requested_reason`, `test_report_names` (391 pass). A scratch static page made of the real components over the real records (SSR markup and the built stylesheet, served locally, not shipped) was opened in headless Chromium at 1280 and 390 px in both themes: no sideways page scroll, every text 12.33 px or more, wide tables scroll inside their own named region, shapes, shades and the outline show in both themes.

**Not verified.** The parts are not in the app (no page uses them), so none was run in `funsuite view`, at 1440, 1920 or 320 px, or on the genome `GCA_012959155.1` and the Starships `SSB002279.1` and `SSB000683.1` of the opened folder; the keyboard ring on the chips and the scroll regions was read from the source scans, not tabbed through in a browser; no colour-vision simulation was run on the six compound colours (the shapes are the second cue; the test pins a normal-vision floor of 9 between any two).
