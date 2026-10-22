# T405 · Web: the CHAMOIS and Deep-PK launcher checkboxes squeeze to 13 px at 390 and 320 px

**Status:** done (t405-launcher-checkboxes-keep-16px, <this commit>; every launcher checkbox measured 16 x 16 px at 1280 / 390 / 320 px, light and dark, on the branch build against the base build in headless Chrome 155, `npm --prefix web test` 1151 tests / 0 failures, build clean; the keyboard-focus ring, a screen reader and Firefox / Safari were not checked)

**Feature:** Web launcher (follow-up of T394)

Web · effort S · depends on: none · decision-free (the PARAS box of T243 and the CUPP box of T394 already carry the fix)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/frontend.md` and
`web/src/pages/HomePage.tsx`.

## Why this card exists

Measured in T394 (headless Chrome 155, the launcher with a genome staged, real server): the native checkboxes of the CHAMOIS
box (`#chamois-opt-in`) and the Deep-PK box (`#deeppk-opt-in`) are **13 x 16 px at 390 px and 320 px** and 16 x 16 px at
1280 px, because their label is a `flex` row whose long text squeezes the input (the input has no `shrink-0`). The PARAS
box (`#paras-opt-in`) and the CUPP box (`#cupp-opt-in`) carry `w-4 h-4 shrink-0` and stay 16 x 16 px at every width. A 13 px
box is under the 16 px the others show and its accent mark and ring shrink with it (the label, which is the click target, is
24 px or taller and unaffected). The parked backlog listed this as item 4 ("Write a card?").

## Task

1. `web/src/pages/HomePage.tsx`: `shrink-0` on the CHAMOIS and Deep-PK checkboxes (`w-4 h-4 shrink-0 rounded ...`, as the
   PARAS box writes it), nothing else.
2. `web/src/tests/frontendGuidelines.test.mjs`: the CHAMOIS test (about the box offered as a labelled, focusable checkbox)
   and the Deep-PK one assert `w-4 h-4 shrink-0` on their input, with a mutant each, as the PARAS and CUPP blocks do.
3. Measure the four boxes at 1280 / 390 / 320 px, light and dark: each input 16 x 16 px, no sideways scroll
   (`documentElement.scrollWidth <= clientWidth`), and compare the element boxes with the base: only the two checkboxes
   (13 to 16 px wide, and the label text next to them 3 px narrower) may change.
4. `npm --prefix web test` and `npm --prefix web run build`.

Commit: `fix(web): the CHAMOIS and Deep-PK launcher checkboxes keep their 16 px`

## Outcome

Branch `t405-launcher-checkboxes-keep-16px`, off `origin/t394-launcher-box-for-cupp` (c2d311a3, T394).

- **Found beyond the card:** the icsBGC anchor-scan checkbox (`#icsbgc-anchor-scan-only`) was squeezed to 13 x 16 px too (the card
  named CHAMOIS and Deep-PK only), for the same reason (a `flex` label row, a long span, no `shrink-0`). The six native checkboxes of
  the app are all in `HomePage.tsx`: the tool cards, icsBGC, CUPP, PARAS, CHAMOIS and Deep-PK. The tool cards were never squeezed (their
  sibling is `flex-1 min-w-0`) and keep 16 px; they got `shrink-0` as well so that the rule is one sentence for all six.
- `web/src/pages/HomePage.tsx`: `shrink-0` added to the class string of four inputs (`mt-0.5 w-4 h-4 shrink-0 rounded ...`): the
  tool-card box, icsBGC, CHAMOIS and Deep-PK. Nothing else.
- `web/src/tests/frontendGuidelines.test.mjs`: `launcherCheckboxProblems` reads every `<input type="checkbox">` of `HomePage.tsx`
  (the six expected ones must all be rendered; any checkbox added later is held to the same rule without a list to update) and
  requires `w-4`, `h-4` and `shrink-0` tokens in a plain `className="..."` string. The CHAMOIS and Deep-PK blocks assert `w-4 h-4 shrink-0`
  on their input and have a mutant each; the new block has 18 mutants (each of the three classes removed from each of the six boxes),
  `shrink` / `shrink-1` / `sm:shrink-0` spellings, an unreadable template-literal class string, a box not rendered, and a seventh
  checkbox added without it. Against the base `HomePage.tsx` the suite fails 7 tests (the CHAMOIS and Deep-PK asserts, their two mutant tests and
  3 of the 4 tests of the new block); on the branch it passes. The CUPP block's mutants named the class string alone; with the icsBGC
  box now spelling the same string, the first occurrence was the icsBGC one, so they are anchored on `aria-describedby="cupp-status"`.
- `CLAUDE.md` and `.claude/rules/frontend.md`: one bullet each (the rule and the 24 px row).
- **24 px click target (AGENTS.md rule 3):** the CUPP, PARAS, CHAMOIS and Deep-PK label rows are 24 px (`min-h-6 py-0.5`, measured 24.00
  at 1280 px and 60 to 104 px at 390 / 320 px where the text wraps); the tool cards are whole-card labels (91 px or taller). The
  icsBGC anchor-scan row is **20 px high at 1280 px** (one line; 100 / 140 px at 390 / 320 px): it is the one row under 24 px, it was
  so before this card, and this card changes no row height, as asked. Card T408 (todo) gives it `min-h-6 py-0.5`.
- **Live check** (headless Chrome 155 on port 9405, the real server on 8405 from the base tree and from the branch tree, each served
  with the stored variables of `funsuite-bgc-np`; the launcher with `test_sample.gbk` staged through `DOM.setFileInputFiles`;
  2 themes x 3 widths, desktop and `mobile: true` emulation; `web/dist` built from each tree, both `c2d311a39a8b-dirty` in the footer):
  - every checkbox's box on the branch: 72 box-states (12 checkboxes x 6 states), all 16.00 x 16.00 px; the base had 13.00 x 16.00 at 390 and
    320 px for `icsbgc-anchor-scan-only`, `chamois-opt-in` and `deeppk-opt-in` (12 box-states) and 16 x 16 everywhere else;
  - `documentElement.scrollWidth <= clientWidth` in all 12 measurements (1274 / 384 / 314 with the scrollbar, 1280 / 390 / 320 with
    `mobile: true`, where `innerWidth` stays the device width);
  - A/B of 194 elements of `<main>` per state: at 1280 px 194 of 194 identical in both themes; at 390 and 320 px 187 of 194 identical and
    the 7 that differ are the three inputs (13 to 16 px wide, same x, y, height) and the four spans that hold the texts beside them (x +3 px,
    width -3 px, same y and height: no label re-wrapped; the nested `boundary_method = not_computed` code span moves with its parent).
    Incidentally the label text now starts at the same x as the status paragraph under it (`pl-6` is 16 px + the 8 px gap), where it was 3 px
    left of it with the squeezed box (seen in the 2x screenshots of the CHAMOIS section at 320 px, dark, with the box focused by a real Tab:
    the ring is the same 2 px cyan around a 16 px box instead of a 13 px one);
- Verify: `npm --prefix web test` 1151 tests, 1133 pass, 18 skipped (the base: 1145 / 1127 / 18, so the 6 new tests are the whole
  difference), 0 fail; `npm --prefix web run build` clean (`tsc` and `vite build`).
- Not verified: Firefox and Safari (Chrome only), a screen reader, forced-colours mode.
