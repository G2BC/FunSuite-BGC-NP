# T405 · Web: the CHAMOIS and Deep-PK launcher checkboxes squeeze to 13 px at 390 and 320 px

**Status:** todo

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
