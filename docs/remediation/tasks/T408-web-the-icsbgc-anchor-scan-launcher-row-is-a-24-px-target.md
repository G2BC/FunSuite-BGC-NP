# T408 · Web: the icsBGC anchor-scan checkbox's label row is 20 px high at 1280 px, the other launcher options' are 24 px

**Status:** done (t408-icsbgc-row-is-a-24px-target, <this commit>; the icsBGC row measured 24 px at 1280 px and 104 / 144 px at 390 / 320 px, light and dark, on the branch build against the base build in headless Chrome 155, `npm --prefix web test` 1156 tests / 0 failures, build clean; the keyboard-focus ring of the row beyond one screenshot pair, a screen reader and Firefox / Safari were not checked)

**Feature:** Web launcher (follow-up of T405)

Web · effort S · depends on: T405 (its box keeps 16 px; the same launcher file) · decision-free (the four other option rows already carry the fix)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/frontend.md` and
`web/src/pages/HomePage.tsx`.

## Why this card exists

Measured in T405 (headless Chrome 155, the launcher with a genome staged, real server, base and branch alike): the label row
of the icsBGC "Anchor scan only (no cassis.pl)" checkbox (`<label htmlFor="icsbgc-anchor-scan-only" className="flex items-start gap-2 text-xs ...">`,
inside the `isSelected('icsbgc')` section) is **20 px high at 1280 px** (it is one line there); at 390 px and 320 px the text wraps
and the row is 100 and 140 px high. The label is the click target of the box (the native box is 16 x 16 px), so at 1280 px the
target is 1114 x 20 px, under the 24 px floor that `AGENTS.md` (Frontend Accessibility, rule 3) and `.claude/rules/frontend.md`
enforce. The CUPP, PARAS, CHAMOIS and Deep-PK rows carry `min-h-6 py-0.5` and measure 24 px (`frontendGuidelines.test.mjs` pins
that class pair for each of the four, and nothing pins it for the icsBGC row). The tool cards are whole-card labels (91 px or
taller), so they are not affected. WCAG 2.5.8's spacing exception probably covers the row (no other target within 24 px of it), but
the project's rule is the 24 px floor, not the exception. T405 left the row as it was on purpose: its scope was the 16 px box.

## Task

1. `web/src/pages/HomePage.tsx`: the icsBGC anchor-scan label gets `min-h-6 py-0.5` after `items-start gap-2`, as the other four
   option labels write it, nothing else (the section's own spacing is `space-y-2`; the row grows by 4 px at 1280 px and not at
   390 / 320 px, where it is already taller than 24 px).
2. `web/src/tests/frontendGuidelines.test.mjs`: the icsBGC test ("offers the toggle as a labelled, focusable checkbox", which only
   matches `<label htmlFor="icsbgc-anchor-scan-only"`) asserts the 24 px pair, with a mutant, as the four other blocks do.
3. Measure the launcher at 1280 / 390 / 320 px, light and dark, base against branch (recipe: memory `headless-chrome-app-check.md`,
   T405's scratch scripts are not kept; any CDP script that stages `.tests/integration/data/genomes/test_sample/test_sample.gbk`
   works): the row is 24 px at 1280 px, the elements below it move down by exactly 4 px at 1280 px and nothing moves at 390 / 320 px,
   no sideways scroll.
4. `npm --prefix web test` and `npm --prefix web run build`.

Commit: `fix(web): the icsBGC anchor-scan launcher row is a 24 px click target`

## Outcome

Branch `t408-icsbgc-row-is-a-24px-target`, off `origin/t405-launcher-checkboxes-keep-16px` (1621ed8f, T405).

- `web/src/pages/HomePage.tsx`: the icsBGC anchor-scan label is `flex items-start gap-2 min-h-6 py-0.5 text-xs ...`, as the CUPP, PARAS,
  CHAMOIS and Deep-PK labels write it. Nothing else.
- `web/src/tests/frontendGuidelines.test.mjs`: T405's `launcherCheckboxProblems` now also reads the label row of every checkbox
  (`launcherCheckboxLabel`: the `<label>` that wraps it, else the one whose `htmlFor` names it; `launcherRowProblems`): an option row must
  spell `min-h-6` and `py-0.5` as tokens of a plain `className="..."` string, a tool card's whole-card label `p-3.5` (a template literal is
  read for the card only), and a checkbox with no label row is a finding. So a checkbox added later is held to it without a list to
  update. The icsBGC test asserts the pair and has its mutant; a new block of 4 tests holds the real source, removes each required class
  from each of the six rows (11 mutants), swaps the minimum for `sm:` / `md:` / `min-h-60` / `max-h-6` / `h-6` on each of the five option
  rows (25), turns each class string into a template literal (5), moves each box out of its label (5) and adds a checkbox row without the
  pair (1). Against the base `HomePage.tsx` the suite fails 11 tests (the icsBGC assert and mutant, the T405 tests that now also see the
  row, and the four new ones); on the branch it passes: 1156 tests, 1138 pass, 18 skipped, 0 fail (the base 1151 / 1133 / 18, so the 5 new
  tests are the whole difference); `npm --prefix web run build` clean.
- `CLAUDE.md` and `.claude/rules/frontend.md`: the T405 bullet now says all five option rows hold 24 px and names the scan.
- **Live check** (headless Chrome 155 on port 9408, the real server on 8408 from the base tree and from the branch tree, each with the stored
  variables of `funsuite-bgc-np` and a `third_party` link; the launcher with `test_sample.gbk` staged through `DOM.setFileInputFiles`;
  2 themes x 3 widths, desktop and `mobile: true` emulation; `web/dist` built from each tree, both `1621ed8fc6a4-dirty` in the footer):
  - the icsBGC row: 20 -> 24 px at 1280 px; 100 -> 104 px at 390 px and 140 -> 144 px at 320 px (the card expected no change there:
    `py-0.5` is padding, so a row whose text wraps grows by the same 4 px as every other row that carries it); the CUPP, PARAS, CHAMOIS and
    Deep-PK rows and every checkbox box (16 x 16 px) are unchanged in all 6 states;
  - `documentElement.scrollWidth <= clientWidth` in all 12 measurements per build (1274 / 384 / 314 with the scrollbar, 1280 / 390 / 320 with
    `mobile: true`, where `innerWidth` stays the device width);
  - A/B of 194 elements of `<main>` per state: 130 identical and 64 differing in all six states, the same 64 in each: 7 whose height grows by
    4 px (the label, the icsBGC section and the five ancestors that contain it, up to the page's first container; their top edge does not
    move), 3 that move down by 2 px inside the label (the box, the text span and the nested `boundary_method` code span: the row's top
    padding) and 54 that sit below the row and move down by exactly 4 px (x, width and height unchanged). No element that ends above the
    row differs. Nothing re-wrapped (the label's width and the text spans' widths are unchanged);
  - screenshots of the icsBGC section with its box focused by a real Tab (1280 px light, 320 px dark, 2x): the ring is whole around the box,
    the box sits 4 px under the row's top and the text is level with it.
- Not verified: Firefox and Safari (Chrome only), a screen reader, forced-colours mode.
