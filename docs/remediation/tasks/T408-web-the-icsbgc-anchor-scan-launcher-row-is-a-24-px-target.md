# T408 · Web: the icsBGC anchor-scan checkbox's label row is 20 px high at 1280 px, the other launcher options' are 24 px

**Status:** todo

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
